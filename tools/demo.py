from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
OUT=ROOT/"build"
OUT.mkdir(exist_ok=True)
from base64 import b64encode
from html import escape

page = (ROOT/'web/templates/demo.template').read_text(encoding='utf-8')
page = page.replace('@WASM@',b64encode((ROOT/'tests/fixtures/expr.wasm').read_bytes()).decode())
page = page.replace('@EVAL@',(ROOT/'tools/evaluate.js').read_text(encoding='utf-8').split('if (typeof require')[0])
page = page.replace('@SOURCE@',escape((ROOT/'src/frontend/expr.tw').read_text(encoding='utf-8')))
(OUT/'TurboWAT-E03.html').write_text(page, encoding='utf-8', newline='\n')
