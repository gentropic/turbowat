from pathlib import Path
from base64 import b64encode
from html import escape
s=Path('module.template').read_text()
s=s.replace('@MODULE@',b64encode(Path('module.wasm').read_bytes()).decode())
s=s.replace('@SOURCE@',escape(Path('module.tw').read_text()))
Path('TurboWAT-E05.html').write_text(s)
