import pathlib,sys,unittest
from unittest.mock import patch
ROOT=pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/'tools'))
import static_checks
class WindowsEncodingTests(unittest.TestCase):
 def test_all_static_check_reads_explicit_utf8(self):
  original=pathlib.Path.read_text
  def windows_default(path,encoding=None,errors=None,*args,**kwargs):
   # Simulate Windows cp1252 if any caller forgets an explicit encoding.
   self.assertEqual(encoding,'utf-8',f'Missing explicit UTF-8: {path.name}')
   return original(path,encoding=encoding or 'cp1252',errors=errors,*args,**kwargs)
  with patch.object(pathlib.Path,'read_text',windows_default):
   self.assertEqual(static_checks.check(ROOT,'en'),[])
if __name__=='__main__':unittest.main()
