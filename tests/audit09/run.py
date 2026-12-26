"""Linux side: compile each probe with the standalone c3, build and run natively with l3."""
import json,subprocess,sys,os,tempfile,concurrent.futures as cf
here=os.path.dirname(os.path.abspath(__file__)); C,L=[os.path.abspath(x) for x in sys.argv[1:3]]
probes=json.load(open(sys.argv[3]))
tmp=tempfile.mkdtemp()
import shutil; shutil.copy(C,tmp+'/c'); shutil.copy(L,tmp+'/l'); shutil.copytree('src/libwat',tmp+'/libwat')
os.chmod(tmp+'/c',0o755); os.chmod(tmp+'/l',0o755)
def go(k):
    p=probes[k]; r={}
    d=f'{tmp}/{k}'; os.mkdir(d); os.symlink(tmp+'/libwat',d+'/libwat')
    for n,s in p.get('files',{}).items():
        os.makedirs(os.path.dirname(f'{d}/{n}'),exist_ok=True); open(f'{d}/{n}','wb').write(s.encode('latin1' if p.get('raw') else 'utf8'))
    open(d+'/main.tw','wb').write(p['src'].encode('latin1' if p.get('raw') else 'utf8'))
    try:
        if not p.get('files') and 'import libwat' not in p['src']:
            q=subprocess.run([tmp+'/c','main.tw'],cwd=d,capture_output=True,timeout=20)
            r['c']=q.returncode; r['cerr']=q.stderr.decode('utf8','replace')[:300]
            if q.returncode==0: r['wasm']=q.stdout.hex()
        q=subprocess.run([tmp+'/l','--make','out','main.tw'],cwd=d,capture_output=True,timeout=20)
        r['m']=q.returncode; r['merr']=(q.stderr+q.stdout).decode('utf8','replace')[:300]
        if q.returncode==0:
            r['out']={}
            for a in p["want"] if isinstance(p["want"],dict) else ['0']:
                q=subprocess.run(['./out',a],cwd=d,capture_output=True,timeout=10)
                r['out'][a]=[q.returncode,q.stdout.decode('latin1').strip()]
    except subprocess.TimeoutExpired as e: r['hang']=str(e.cmd)[-60:]
    return r
with cf.ThreadPoolExecutor(8) as ex: json.dump(list(ex.map(go,range(len(probes)))),open(sys.argv[4],'w'))
shutil.rmtree(tmp)
