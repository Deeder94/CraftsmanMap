import datetime as dt, json, pathlib, struct, sys, unittest, gzip
sys.path.insert(0,str(pathlib.Path(__file__).resolve().parents[1]/'tools'))
import overture_watch as w

class MonitorTests(unittest.TestCase):
 def setUp(self):
  self.meta=gzip.compress(json.dumps({'vector_layers':[{'id':'place','minzoom':0,'maxzoom':14,'fields':{'taxonomy':'String'}}]}).encode())
  self.header=bytearray(127); self.header[:8]=b'PMTiles\x03'
  struct.pack_into('<QQ',self.header,24,200,len(self.meta))
  self.header[97]=2;self.header[99]=1;self.header[100]=0;self.header[101]=14
 def test_probe_valid_archive(self):
  status=w.probe('2026-12-16.0','https://deeder94.github.io','s3',lambda u,o,l,origin:self.header if o==0 else self.meta)
  self.assertEqual(status['layer'],'place')
  self.assertTrue(status['category_field_present'])
 def test_wrong_magic_and_zoom(self):
  for offset,value in [(0,0),(101,13),(99,2)]:
   header=self.header.copy();header[offset]=value
   with self.assertRaises(RuntimeError):w.parse_header(header)
 def test_no_place_layer(self):
  with self.assertRaises(RuntimeError):w.parse_metadata(b'{"vector_layers":[]}',1)
 def test_no_automatic_upgrade(self):
  calendar={'releases':[{'date':'2026-12-16','dataVersion':'2026-12-16.0'},{'date':'2027-01-20','dataVersion':'2027-01-20.0'},{'date':'2026-12-28','dataVersion':'2026-12-28.0'}]}
  def probe(rel,origin,transport):return {'release':rel,'origin':origin,'transport':transport,'category_field_present':True}
  report=w.evaluate('2026-12-16.0','2026-11-18.0',calendar,dt.date(2026,12,28),['https://example.test'],probe)
  self.assertEqual(report['current'],'2026-12-16.0')
  self.assertEqual(report['valid_new_candidates'],['2026-12-28.0'])
  self.assertIn('NEW_RELEASE_NEEDS_MANUAL_SCHEMA_AND_BROWSER_VALIDATION',report['issues'])
 def test_sources_down(self):
  def fail(*args):raise RuntimeError('unavailable')
  report=w.evaluate('2026-12-16.0','2026-11-18.0',{'releases':[]},dt.date(2026,12,28),['https://example.test'],fail)
  self.assertIn('NO_RELEASE_VERIFIED_FOR_ALL_ORIGINS',report['issues'])
 def test_transport_range_validation(self):
  class Response:
   status=206
   headers={'content-range':'bytes 0-126/1000','access-control-allow-origin':'*'}
   def __enter__(self):return self
   def __exit__(self,*args):pass
   def read(self,n):return bytes(127)
  self.assertEqual(len(w.byte_range('https://example.test',0,127,'https://foo.test',lambda *a,**k:Response())),127)
  r=Response();r.headers={'content-range':'bytes 0-126/1000'}
  with self.assertRaises(RuntimeError):w.byte_range('https://example.test',0,127,'https://foo.test',lambda *a,**k:r)
if __name__=='__main__':unittest.main()
