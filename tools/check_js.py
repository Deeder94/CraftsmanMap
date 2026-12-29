from pathlib import Path
import re,subprocess,tempfile
root=Path(__file__).resolve().parents[1]
for f in sorted((root/'assets').glob('*.js')):
 subprocess.run(['node','--check',str(f)],check=True)
for f in sorted(root.glob('*.html')):
 for code in re.findall(r'<script type="module">(.*?)</script>',f.read_text(encoding='utf-8'),re.S):
  with tempfile.TemporaryDirectory() as d:
   out=Path(d)/'inline.mjs';out.write_text(code,encoding='utf-8')
   subprocess.run(['node','--check',str(out)],check=True)
print('PASS: JS module and HTML inline syntax')
