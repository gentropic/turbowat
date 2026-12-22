from pathlib import Path
from base64 import b64encode
from html import escape
s=Path('body.template').read_text()
s=s.replace('@MODULE@',b64encode(Path('body.wasm').read_bytes()).decode())
s=s.replace('@WRAP@',Path('body.js').read_text().split('if(typeof require')[0])
s=s.replace('@SOURCE@',escape(Path('body.tw').read_text()))
Path('TurboWAT-E04.html').write_text(s)
