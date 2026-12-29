/** Photon demo geocoder: one request per explicit search, no GPS or API key. */
const SWEDEN_ONLY = false;
// The public demo supports default, de, en and fr, but not sv.
const LANGUAGE = 'en';
const SWEDEN = Object.freeze({west:10.2,south:54.4,east:25.5,north:69.8});
const ENDPOINT = 'https://photon.komoot.io/api';

export function choiceFromPhoton(feature) {
  if (feature?.type !== 'Feature' || feature.geometry?.type !== 'Point') return null;
  const coords = feature.geometry.coordinates;
  if (!Array.isArray(coords) || coords.length < 2) return null;
  const [lon,lat] = coords;
  if (![lon,lat].every(Number.isFinite) || Math.abs(lon)>180 || Math.abs(lat)>85.05112878) return null;
  const p = feature.properties || {};
  if (SWEDEN_ONLY && String(p.countrycode || '').toUpperCase() !== 'SE') return null;
  if (SWEDEN_ONLY && (lon<SWEDEN.west || lon>SWEDEN.east || lat<SWEDEN.south || lat>SWEDEN.north)) return null;
  const street=[p.street,p.housenumber].filter(Boolean).join(' ');
  const locality=[p.postcode,p.city || p.locality || p.district].filter(Boolean).join(' ');
  const items = [p.name,street,locality,p.county,p.state,p.country]
    .filter(x=>typeof x==='string' && x.trim()).map(x=>x.trim());
  const seen=new Set();
  const label=items.filter(x=>{
    const key=x.toLocaleLowerCase();
    if(seen.has(key)) return false;
    seen.add(key); return true;
  }).join(', ').slice(0,200);
  return label ? {label, coordinates:[lon,lat]} : null;
}

export function parsePhotonCandidates(data) {
  if (!Array.isArray(data?.features)) throw new Error('ADDRESS_INVALID_RESPONSE');
  const found=[]; const used=new Set();
  for (const feature of data.features.slice(0,40)) {
    const result=choiceFromPhoton(feature);
    if (!result) continue;
    const key=result.coordinates.map(x=>x.toFixed(6)).join(',');
    if (used.has(key)) continue;
    used.add(key); found.push(result);
    if (found.length===5) break;
  }
  return found;
}

export async function fetchAddressChoices(query, {endpoint=ENDPOINT, signal, timeoutMs=6500, fetchImpl=fetch}={}) {
  const value=String(query??'').trim();
  if (value.length<2 || value.length>150) throw new Error('ADDRESS_INVALID_QUERY');
  let url;
  try {url=new URL(String(endpoint));} catch {throw new Error('ADDRESS_INVALID_ENDPOINT');}
  if (url.origin!=='https://photon.komoot.io' || url.username || url.password || !['/api','/api/'].includes(url.pathname) || url.search || url.hash) {
    throw new Error('ADDRESS_INVALID_ENDPOINT');
  }
  url.searchParams.set('q',value);
  url.searchParams.set('lang',LANGUAGE);
  url.searchParams.set('limit','5');
  if (SWEDEN_ONLY) {
    url.searchParams.set('countrycode','SE');
    url.searchParams.set('bbox',[SWEDEN.west,SWEDEN.south,SWEDEN.east,SWEDEN.north].join(','));
  }
  const controller = new AbortController();
  const abort = () => controller.abort();
  if (signal?.aborted) throw new DOMException('Aborted','AbortError');
  signal?.addEventListener('abort',abort,{once:true});
  const timer=setTimeout(abort,Math.max(1000,Math.min(15000,timeoutMs)));
  try {
    const response=await fetchImpl(url.toString(),{
      headers:{Accept:'application/geo+json, application/json'}, signal:controller.signal,
      referrerPolicy:'no-referrer', credentials:'omit', redirect:'error', cache:'no-store'
    });
    if (!response.ok) throw new Error(`ADDRESS_HTTP_${response.status}`);
    return parsePhotonCandidates(await response.json());
  } finally {
    clearTimeout(timer);
    signal?.removeEventListener('abort',abort);
  }
}
