from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
OUT=ROOT/"build"
OUT.mkdir(exist_ok=True)
from base64 import b64encode
from html import escape
s=(ROOT/'web/templates/body.template').read_text(encoding='utf-8')
s=s.replace('@MODULE@',b64encode((ROOT/'tests/fixtures/body.wasm').read_bytes()).decode())
s=s.replace('@WRAP@',(ROOT/'tools/body.js').read_text(encoding='utf-8').split('if(typeof require')[0])
s=s.replace('@SOURCE@',escape((ROOT/'src/frontend/body.tw').read_text(encoding='utf-8')))
(OUT/'TurboWAT-E04.html').write_text(s, encoding='utf-8', newline='\n')
