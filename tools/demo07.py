"""Build a standalone inspector with local sample labels from each .tw file."""
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
OUT=ROOT/"build"
OUT.mkdir(exist_ok=True)
from base64 import b64encode
import json,re,html
samples={}
for key in ['module','decode','body','expr','lexer','boundary']:
    names=[]
    if key!='boundary':
        folder='src/backend' if key=='decode' else 'src/frontend'
        source=(ROOT/folder/(key+'.tw')).read_text(encoding='utf-8')
        names=re.findall(r'^(?:export )?fn (\w+)\(',source,re.M)
    folder='bootstrap' if key in ('module','decode') else 'tests/fixtures'
    samples[key]=[b64encode((ROOT/folder/(key+'.wasm')).read_bytes()).decode(),names]
template=(ROOT/'web/templates/decode.template').read_text(encoding='utf-8')
script=(ROOT/'tools/decode.js').read_text(encoding='utf-8').split('if(typeof require')[0]
page=template.replace('@HOST@',script).replace('@SAMPLES@',json.dumps(samples)).replace('@SOURCE@',html.escape((ROOT/'src/backend/decode.tw').read_text(encoding='utf-8')))
(OUT/'TurboWAT-E07.html').write_text(page, encoding='utf-8', newline='\n')
