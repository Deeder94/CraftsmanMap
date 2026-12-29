#!/usr/bin/env python3
"""Offline verification of production project and active SEO configuration."""
import argparse,pathlib,re,xml.etree.ElementTree as ET
from html.parser import HTMLParser
class Head(HTMLParser):
 def __init__(self):super().__init__();self.meta={};self.canonical=[]
 def handle_starttag(self,tag,attrs):
  a=dict(attrs)
  if tag=='meta' and a.get('name'):self.meta[a['name']]=a.get('content','')
  if tag=='link' and a.get('rel')=='canonical':self.canonical.append(a.get('href'))
def check(root,edition):
 root=pathlib.Path(root);errors=[]
 domain='hantverkarkartan.se' if edition=='se' else 'craftsmanmap.com'
 def need(condition,message):
  if not condition:errors.append(message)
 config=(root/'assets/config.js').read_text(encoding="utf-8");app=(root/'assets/app.js').read_text(encoding="utf-8");address=(root/'assets/address-search.js').read_text(encoding="utf-8")
 current=re.search(r"overtureRelease:\s*'([^']+)'",config)
 fallback=re.search(r"overtureFallbackReleases:\s*\['([^']+)'\]",config)
 need(bool(current and fallback and fallback[1]<current[1]),'Overture primary/fallback invalid')
 if current:
  for key,url in [('overturePlacesUrl',f'https://overturemaps-extras-us-west-2.s3.us-west-2.amazonaws.com/tiles/{current[1]}/places.pmtiles'),('overturePlacesCdnUrl',f'https://tiles.overturemaps.org/{current[1]}/places.pmtiles')]:
   need(f"{key}: '{url}'" in config,'Outdated URL: '+key)
 need("addressSearchUrl: 'https://photon.komoot.io/api'" in config,'Photon URL missing')
 need('endpoint: CONFIG.addressSearchUrl' in app and 'geoapify' not in (config+app+address).lower(),'Photon wiring or obsolete key restriction')
 need("$('#address-input').disabled = false" in app and "$('#address-submit').disabled = false" in app,'Address search not enabled on map load')
 need("const SWEDEN_ONLY = "+('true' if edition=='se' else 'false') in address,'Wrong geocoding country')
 need("set('q',value)" in address and "referrerPolicy:'no-referrer'" in address and "credentials:'omit'" in address,'Photon request/privacy wrong')
 need("const LANGUAGE = '"+('default' if edition=='se' else 'en')+"'" in address,'Unsupported Photon language')
 need('hash: false' in app and 'hash: true' not in app and 'stripLegacyMapHash(window.location, window.history)' in app,'URL privacy not enabled')
 need('trackUserLocation: false' in app,'Continuous location tracking not disabled')
 need((root/'CNAME').read_text(encoding='utf-8').strip()==domain,'CNAME must match original domain')
 need('Disallow: /' not in (root/'robots.txt').read_text(encoding="utf-8"),'Crawlers must be allowed to index the site')
 for p in root.glob('*.html'):
  t=p.read_text(encoding="utf-8");h=Head();h.feed(t)
  need(('noindex' in h.meta.get('robots','')) == (p.name=='overture-test.html'),p.name+': robots directive wrong')
  need('class="staging-notice"' not in t,p.name+': staging label leaked')
  if p.name!='overture-test.html':
   page='' if p.name=='index.html' else p.name
   need(h.canonical==[f'https://{domain}/{page}'],p.name+': canonical wrong')
  need('geoapify' not in t.lower(),p.name+': old provider')
 need('id="position"' in (root/'privacy.html').read_text(encoding="utf-8"),'GPS information missing')
 need('https://photon.komoot.io/' in (root/'index.html').read_text(encoding="utf-8"),'Photon attribution missing')
 try:
  urls=[x.text for x in ET.parse(root/'sitemap.xml').findall('.//{*}loc')]
  expected=[f'https://{domain}/'+p for p in ('','about.html','providers.html')]
  need(urls==expected,'Unexpected sitemap URLs')
 except Exception as e: errors.append('Sitemap syntax error: '+str(e))
 need('Sitemap: https://'+domain+'/sitemap.xml' in (root/'robots.txt').read_text(encoding="utf-8"),'Production robots missing sitemap')
 return errors
def main():
 p=argparse.ArgumentParser();p.add_argument('root');p.add_argument('--edition',choices=['se','en'],required=True);p.add_argument('--production',action='store_true');a=p.parse_args()
 errors=check(a.root,a.edition)
 for error in errors:print('FAIL',error)
 if errors:raise SystemExit(1)
 print('PASS: production - API wiring, privacy, CNAME, robots/canonical and sitemap.')
if __name__=='__main__':main()
