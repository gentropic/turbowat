from pathlib import Path
from base64 import b64encode
from html import escape

page = Path('demo.template').read_text()
page = page.replace('@WASM@',b64encode(Path('expr.wasm').read_bytes()).decode())
page = page.replace('@EVAL@',Path('evaluate.js').read_text().split('if (typeof require')[0])
page = page.replace('@SOURCE@',escape(Path('expr.tw').read_text()))
Path('TurboWAT-E03.html').write_text(page)
