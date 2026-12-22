from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
OUT=ROOT/"build"
OUT.mkdir(exist_ok=True)
from base64 import b64encode
from html import escape
s=(ROOT/'web/templates/module.template').read_text(encoding='utf-8')
s=s.replace('@MODULE@',b64encode((ROOT/'bootstrap/module.wasm').read_bytes()).decode())
s=s.replace('@SOURCE@',escape((ROOT/'src/frontend/module.tw').read_text(encoding='utf-8')))
(OUT/'TurboWAT-E05.html').write_text(s, encoding='utf-8', newline='\n')
