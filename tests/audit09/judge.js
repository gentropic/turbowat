const fs=require('fs');const P=JSON.parse(fs.readFileSync(process.argv[2])),R=JSON.parse(fs.readFileSync(process.argv[3]));
let ok=0,bad=0,open=0;const by={};
P.forEach((p,i)=>{const r=R[i],why=[];
 const w=p.want;
 if(r.hang)why.push('HANG '+r.hang);
 else if(w==='reject'){if(r.c===0)why.push('c accepted');if(r.m===0)why.push('make accepted, gives '+JSON.stringify(r.out))
   if(p.code&&!((r.cerr||'')+(r.merr||'')).includes(p.code))why.push('expected '+p.code+' got '+(r.cerr||r.merr).split('\n')[0])}
 else{
  if(r.c)why.push('c: '+r.cerr.split('\n')[0]);
  if(r.m)why.push('make: '+r.merr.split('\n')[0]);
  if(r.wasm){const b=Buffer.from(r.wasm,'hex');if(!WebAssembly.validate(b))why.push('INVALID WASM');
   else{for(const a in w){let v;try{const m=new WebAssembly.Module(b);v=new WebAssembly.Instance(m,{}).exports.run(+a)}catch(e){v='trap';if(!(e instanceof WebAssembly.RuntimeError))v=String(e)}
     if(v!==w[a])why.push(`wasm(${a})=${v} want ${w[a]}`)}}}
  if(r.out)for(const a in w){const [s,o]=r.out[a];const v=s?'trap':Number(o);if(v!==w[a])why.push(`native(${a})=${s?'exit '+s:o} want ${w[a]}`)}
 }
 by[p.area]??=[0,0];by[p.area][why.length?1:0]++;
 if(p.known&&why.length){open++;return}
 if(p.known)console.log(`\n[${p.area}] ${p.name} works now, remove it from KNOWN`);
 if(why.length){bad++;console.log(`\n[${p.area}] ${p.name}\n   ${why.join('\n   ')}`);if(process.argv[4])console.log(p.src.replace(/^/gm,'     | '))}else ok++});
console.log('\n',ok,'as specified',bad,'not',open,'known gaps',JSON.stringify(by));
process.exit(bad?1:0);
