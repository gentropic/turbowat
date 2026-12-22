"""Build a standalone viewer. No remote assets or JS packages."""
from pathlib import Path
import json,base64
p=Path(__file__).resolve().parent
def quote(name):
    return json.dumps((p/name).read_text()).replace('<','\\u003c')
html=r'''<!doctype html>
<html lang="en"><meta charset="UTF-8"><meta name="viewport" content="width=device-width, initial-scale=1">
<title>TurboWAT · Lexer bench</title>
<style>
*{box-sizing:border-box}body{background:#0d191e;color:#edf3ee;font:15px system-ui,sans-serif;margin:0}
main{max-width:1280px;margin:auto;padding:22px 4vw}
header,.bar,.line{display:flex;align-items:center;justify-content:space-between;flex-wrap:wrap;gap:10px}
header{border-bottom:1px solid #3f555a;padding-bottom:16px}
b{color:#e6ff79;font:italic 900 25px system-ui;letter-spacing:-1px}
small,h3,button,.line,output{font:13px ui-monospace,monospace}
small,h3{letter-spacing:1px;text-transform:uppercase;color:#a1babb}
h1{font-size:clamp(30px,4vw,48px);letter-spacing:-1.5px;margin:24px 0 4px}p{margin:4px 0 18px;color:#bcd0cd;line-height:1.55}
button{color:#eee;background:#1b333a;border:1px solid #486169;border-radius:4px;padding:10px;cursor:pointer}
button:hover,button:focus-visible{color:#0d191e;background:#e6ff79}
.bar{justify-content:flex-start;margin-bottom:16px}
.stats{display:grid;grid-template-columns:repeat(4,1fr);gap:1px;background:#334b53;border:1px solid #334b53}
.stats div{background:#16272e;padding:12px 16px}
strong{display:block;font:600 26px ui-monospace,monospace;margin-top:4px}
section{display:grid;grid-template-columns:1.3fr 1fr;gap:16px}
article{min-width:0}
textarea,#list{height:clamp(290px,50vh,660px);width:100%;overflow:auto;background:#091316;border:1px solid #334b53;color:#e4eee7;font:14px/1.55 ui-monospace,monospace;resize:none}
textarea{padding:15px;tab-size:4;white-space:pre}
.line{display:grid;grid-template-columns:61px 75px 1fr 50px;gap:4px;padding:6px 9px;border-bottom:1px solid #1d3239;text-align:left;width:100%;border-radius:0;border-width:0 0 1px;background:transparent}
.line span{white-space:pre;overflow:hidden;text-overflow:ellipsis}
.line span:last-child{text-align:right}
.labels{background:#20383d;position:sticky;top:0;color:#bad0d1}
.k1,.name{color:#7fe9d2}.k2,.num{color:#ffc883}.k3{color:#c5d8e3}
output{color:#e6ff79;line-height:1.6}
footer{margin-top:16px;font-size:13px}
@media(max-width:760px){section{grid-template-columns:1fr;gap:2px}.stats{grid-template-columns:1fr 1fr}textarea,#list{height:32vh}.line{font-size:12px;grid-template-columns:52px 57px 1fr 38px}small{font-size:11px}}
</style>
<main>
<header><b>TurboWAT</b><small>GCU / Experiment 02</small></header>
<h1>Lexer bench</h1>
<p>The lexer starts by reading its own source. Edit the text to rescan it locally with the embedded 737-byte Wasm module.</p>
<div class="bar"><button id="self">Lexer source</button><button id="sum">Sum of odds</button><button id="edge">Cross 64 KiB</button><button id="save">Save token TSV</button></div>
<div class="stats">
<div><small>Input bytes</small><strong id="len"></strong></div>
<div><small>Tokens</small><strong id="count"></strong></div>
<div><small>Names</small><strong class="name" id="names"></strong></div>
<div><small>Decimals</small><strong class="num" id="nums"></strong></div>
</div>
<section>
<article><h3><label for="src">Source / ASCII</label></h3><textarea id="src" spellcheck="false" autocomplete="off" autocapitalize="off" wrap="off"></textarea></article>
<article><h3>Tokens / select a row</h3><div id="list"></div></article>
</section>
<output id="status" aria-live="polite"></output>
<footer><p>Names include keywords. Comments and whitespace disappear. Offsets and lengths count bytes from zero. Other bytes are symbols. This scanner does not execute your input.</p></footer>
</main>
<script>
const el=id=>document.getElementById(id);
const src=el('src'), statusLine=el('status'), list=el('list');
const selfText=__LEX__, sumText=__SUM__;
const wasm=Uint8Array.from(atob('__WASM__'),c=>c.charCodeAt(0));
const labels=['','name','decimal','symbol'];
let machine,tsv;
function scan(){
  const data=new TextEncoder().encode(src.value);
  el('len').textContent=data.length;
  for(const id of ['names','nums','count'])el(id).textContent='–';
  list.replaceChildren();
  el('save').disabled=true;
  if(!machine)return;
  if(data.length>98304){statusLine.textContent='Input exceeds 98,304 bytes. Shorten it to scan.';return;}
  if(data.some(c=>c>127)){statusLine.textContent='Use ASCII in this viewer so byte offsets match editor positions.';return;}
  const {memory,run}=machine;
  new Uint8Array(memory.buffer).set(data);
  run(data.length);
  const view=new DataView(memory.buffer,98304);
  const word=i=>view.getUint32(i*4,true);
  const n=word(2);
  el('names').textContent=word(0);
  el('nums').textContent=word(1);
  el('count').textContent=n;
  const label=document.createElement('div');
  label.className='line labels';
  for(const text of ['Byte','Class','Text','Size']) {
    const s=document.createElement('span');s.textContent=text;label.append(s);
  }
  list.append(label);
  tsv='offset\tclass\tlength\n';
  for(let i=0;i<n;i++){
    const k=word(4+3*i),at=word(5+3*i),len=word(6+3*i);
    const row=document.createElement('button');
    row.className='line k'+k;
    for(const text of [at,labels[k],src.value.slice(at,at+len),len]){
      const s=document.createElement('span');s.textContent=text;row.append(s);
    }
    row.onclick=()=>{
      src.focus();src.setSelectionRange(at,at+len);
      const pre=src.value.slice(0,at).split('\n');
      src.scrollTop=Math.max(0,(pre.length-3)*21.7);
      src.scrollLeft=Math.max(0,(pre.at(-1).length-6)*8.43);
    };
    list.append(row);
    tsv+=at+'\t'+labels[k]+'\t'+len+'\n';
  }
  list.scrollTop=0;
  el('save').disabled=!!word(3);
  statusLine.textContent=word(3)?'Table full. Showing the first 2,729 records.':
    'Scan complete · '+(n-word(0)-word(1))+' symbols · '+(data.length>65536?'two input pages':'one input page');
}
function setSource(s){src.value=s;src.scrollTop=src.scrollLeft=0;scan()}
el('self').onclick=()=>setSource(selfText);
el('sum').onclick=()=>setSource(sumText);
el('edge').onclick=()=>{setSource('// padding\n'+' '.repeat(65522)+'ore_grade123 77');list.querySelector('button').click()};
el('save').onclick=()=>{
  const a=document.createElement('a');
  a.href=URL.createObjectURL(new Blob([tsv],{type:'text/tab-separated-values'}));
  a.download='tokens.tsv';a.click();setTimeout(()=>URL.revokeObjectURL(a.href),1500);
};
src.oninput=scan;
try{machine=new WebAssembly.Instance(new WebAssembly.Module(wasm)).exports}
catch(err){statusLine.textContent='Wasm could not start. '+err.message}
setSource(selfText);
</script></html>'''
(p/'TurboWAT-Lexer.html').write_text(html.replace('__LEX__',quote('lexer.tw')).replace('__SUM__',quote('sum.tw')).replace('__WASM__',base64.b64encode((p/'lexer.wasm').read_bytes()).decode()))
