#!/usr/bin/env python3
"""Read-only PMTiles availability/metadata monitor. No auto-upgrades or POI downloads."""
import argparse, datetime as dt, gzip, io, json, pathlib, re, struct, urllib.request

CALENDARS=('https://docs.overturemaps.org/release-calendar.json',
           'https://cdn.jsdelivr.net/gh/OvertureMaps/docs@main/static/release-calendar.json')
ARCHIVES={'s3':'https://overturemaps-extras-us-west-2.s3.us-west-2.amazonaws.com/tiles/{release}/places.pmtiles',
          'cdn':'https://tiles.overturemaps.org/{release}/places.pmtiles'}
MAX_META=1024*1024

def version_key(release):
    m=re.fullmatch(r'(\d{4}-\d{2}-\d{2})\.(\d+)',str(release))
    if not m: raise ValueError('Invalid release')
    return dt.date.fromisoformat(m[1]),int(m[2])

def fetch_calendar(opener=urllib.request.urlopen):
    for url in CALENDARS:
        try:
            with opener(urllib.request.Request(url,headers={'Accept':'application/json','User-Agent':'GIS-Services-monitor/2'}), timeout=12) as r:
                data=json.loads(r.read(MAX_META+1))
            if not isinstance(data.get('releases'),list): raise ValueError('Missing releases')
            return data
        except Exception as e: err=e
    raise RuntimeError(f'Both calendars failed: {err}')

def candidates(calendar,today,current):
    result=set()
    for item in calendar['releases']:
        try:
            v=item['dataVersion']; day,_=version_key(v)
            pub=dt.date.fromisoformat(item['date'])
            if day<=today and pub<=today and (today-day).days<60 and version_key(v)>version_key(current):
                result.add(v)
        except (ValueError,TypeError,KeyError): pass
    return sorted(result,key=version_key,reverse=True)

def byte_range(url,offset,length,origin,opener=urllib.request.urlopen):
    if not 0<length<=MAX_META or offset<0: raise ValueError('Range exceeds monitor limit')
    end=offset+length-1
    req=urllib.request.Request(url,headers={'Range':f'bytes={offset}-{end}','Origin':origin,'Accept-Encoding':'identity','User-Agent':'GIS-Services-monitor/2'})
    with opener(req,timeout=15) as r:
        if r.status!=206: raise RuntimeError(f'Expected HTTP 206, got {r.status}')
        hdr={k.lower():v for k,v in r.headers.items()}
        if not re.fullmatch(rf'bytes {offset}-{end}/[0-9]+',hdr.get('content-range','')): raise RuntimeError('Invalid Content-Range')
        if hdr.get('access-control-allow-origin') not in ('*',origin): raise RuntimeError('CORS origin not allowed')
        data=r.read(length+1)
        if len(data)!=length: raise RuntimeError('Unexpected response length')
        return data

def parse_header(data):
    if len(data)<127 or data[:8]!=b'PMTiles\x03': raise RuntimeError('Not PMTiles v3')
    offset,length=struct.unpack_from('<QQ',data,24)
    compression,tile_type,min_zoom,max_zoom=data[97],data[99],data[100],data[101]
    if tile_type!=1 or not min_zoom<=14<=max_zoom: raise RuntimeError('Expected MVT with zoom 14')
    if not 0<length<=MAX_META or offset<127: raise RuntimeError('Invalid or overlarge metadata range')
    return offset,length,compression,min_zoom,max_zoom

def parse_metadata(blob,compression):
    if compression==2:
        with gzip.GzipFile(fileobj=io.BytesIO(blob)) as stream: blob=stream.read(MAX_META+1)
    elif compression!=1: raise RuntimeError('Unsupported metadata compression')
    if len(blob)>MAX_META: raise RuntimeError('Metadata exceeds limit')
    meta=json.loads(blob)
    layer=next((x for x in meta.get('vector_layers',[]) if x.get('id')=='place'),None)
    if not layer: raise RuntimeError('Metadata lacks place layer')
    if layer.get('minzoom',0)>14 or layer.get('maxzoom',30)<14: raise RuntimeError('place layer missing z14')
    fields=layer.get('fields') or {}
    return {'layer':'place','field_names':sorted(fields), 'category_field_present':bool({'taxonomy','basic_category','categories','category'} & fields.keys())}

def probe(release,origin,transport,reader=byte_range):
    version_key(release)
    url=ARCHIVES[transport].format(release=release)
    h=reader(url,0,127,origin)
    offset,length,compression,min_zoom,max_zoom=parse_header(h)
    meta=parse_metadata(reader(url,offset,length,origin),compression)
    return {'transport':transport,'origin':origin,'release':release,'min_zoom':min_zoom,'max_zoom':max_zoom,**meta}

def evaluate(current,fallback,calendar,today,origins,probe_fn=probe):
    issues=[]; results={}; new=[]; pending=[]
    age=(today-version_key(current)[0]).days
    if age>=45: issues.append('PRIMARY_RELEASE_AGING' if age<60 else 'PRIMARY_RELEASE_EXPIRED')
    def check_release(rel):
        checks=[]
        for origin in origins:
            for transport in ARCHIVES:
                try: checks.append({'ok':True,**probe_fn(rel,origin,transport)})
                except Exception as e: checks.append({'ok':False,'release':rel,'transport':transport,'origin':origin,'error':str(e)})
        results[rel]=checks
        ok=all(any(c['ok'] and c['origin']==origin for c in checks) for origin in origins)
        return ok
    current_ok=check_release(current)
    fallback_ok=check_release(fallback)
    if not current_ok: issues.append('CURRENT_SOURCE_NOT_VERIFIED')
    elif any(not c['ok'] for c in results[current]): issues.append('CURRENT_TRANSPORT_DEGRADED')
    if not fallback_ok: issues.append('FALLBACK_SOURCE_NOT_VERIFIED')
    if not current_ok and not fallback_ok: issues.append('NO_RELEASE_VERIFIED_FOR_ALL_ORIGINS')
    for rel in candidates(calendar,today,current):
        if check_release(rel): new.append(rel)
        else: pending.append(rel)
    if new: issues.append('NEW_RELEASE_NEEDS_MANUAL_SCHEMA_AND_BROWSER_VALIDATION')
    if pending: issues.append('NEW_RELEASE_SCHEDULED_OR_UNVERIFIED')
    if any(c['ok'] and not c.get('category_field_present',True) for checks in results.values() for c in checks):
        issues.append('CATEGORY_FIELDS_NEED_REVIEW')
    return {'checked_at':today.isoformat(),'current':current,'fallback':fallback,'primary_age_days':age,'sources':results,'valid_new_candidates':new,'unverified_candidates':pending,'issues':issues,'note':'Archive metadata only; actual vector tiles, classifications and results must be verified separately. No auto-deploy.'}

def main():
    p=argparse.ArgumentParser();p.add_argument('--config',default='assets/config.js');p.add_argument('--output',default='monitor.json');p.add_argument('--origin',action='append',required=True);a=p.parse_args()
    today=dt.datetime.now(dt.timezone.utc).date()
    try:
        config=pathlib.Path(a.config).read_text(encoding="utf-8")
        current=re.search(r"overtureRelease:\s*'([^']+)'",config)[1]
        fallback=re.search(r"overtureFallbackReleases:\s*\['([^']+)'",config)[1]
        try: calendar=fetch_calendar();calendar_error=None
        except Exception as e: calendar={'releases':[]};calendar_error=str(e)
        report=evaluate(current,fallback,calendar,today,a.origin)
        if calendar_error: report['issues'].append('CALENDAR_UNAVAILABLE');report['calendar_error']=calendar_error
    except Exception as e: report={'checked_at':today.isoformat(),'issues':['MONITOR_FAILED'],'error':str(e)}
    pathlib.Path(a.output).write_text(json.dumps(report,indent=2)+'\n',encoding='utf-8')
    print(json.dumps(report,indent=2))
    if any(x in report['issues'] for x in ('MONITOR_FAILED','NO_RELEASE_VERIFIED_FOR_ALL_ORIGINS','CURRENT_SOURCE_NOT_VERIFIED','CALENDAR_UNAVAILABLE')): raise SystemExit(2)
if __name__=='__main__':main()
