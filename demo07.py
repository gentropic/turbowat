"""Build a standalone inspector with local sample labels from each .tw file."""
from pathlib import Path
from base64 import b64encode
import json,re,html
samples={}
for key in ['module','decode','body','expr','lexer','boundary']:
    names=[]
    if key!='boundary':
        source=Path(key+'.tw').read_text()
        names=re.findall(r'^(?:export )?fn (\w+)\(',source,re.M)
    samples[key]=[b64encode(Path(key+'.wasm').read_bytes()).decode(),names]
template=Path('decode.template').read_text()
script=Path('decode.js').read_text().split('if(typeof require')[0]
page=template.replace('@HOST@',script).replace('@SAMPLES@',json.dumps(samples)).replace('@SOURCE@',html.escape(Path('decode.tw').read_text()))
Path('TurboWAT-E07.html').write_text(page)
