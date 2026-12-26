"""Cross-build with Node and run matching native Linux and Windows fixtures."""
import json
import os
from pathlib import Path
import platform
import shutil
import struct
import subprocess
import sys
from tempfile import TemporaryDirectory

ROOT = Path(__file__).resolve().parents[1]


def prepare(folder, *, language_only=False, all_backends=False):
    folder.mkdir(parents=True, exist_ok=True)
    for source in [ROOT/'src/echo.tw', ROOT/'examples/edition09.tw', ROOT/'examples/iteration.tw', ROOT/'examples/inferred.tw', ROOT/'examples/labels.tw', ROOT/'examples/unpack.tw', ROOT/'examples/enums.tw', ROOT/'examples/cleanup.tw', ROOT/'examples/scoped.tw', ROOT/'examples/text.tw', ROOT/'src/libwat/stdio.tw',
                   ROOT/'src/libwat/layout.tw', ROOT/'src/libwat/fixed.tw', ROOT/'src/libwat/blocks.tw',
                   *ROOT.glob('compiler/frontend/*.tw'), *ROOT.glob('compiler/make/*.tw'),
                   *ROOT.glob('examples/abi/*.tw'), *ROOT.glob('examples/streams/*.tw'), ROOT/'tools/twmake.sh', *ROOT.glob('tools/*.units'),
                   ROOT/'compiler/backend/pe64.tw', ROOT/'compiler/backend/app64.tw', ROOT/'compiler/backend/x86_64.tw',
                   ROOT/'compiler/backend/driver64.tw', ROOT/'compiler/backend/link64.tw',
                   ROOT/'compiler/backend/win64.tw', ROOT/'tools/rebuild-windows.ps1',
                   ROOT/'tools/rebuild-linux.sh']:
        copy = folder/'kit'/source.relative_to(ROOT)
        copy.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(source, copy)
    env = dict(os.environ, AS='missing-as', LD='missing-ld')
    if not language_only:
        prepare_apps(folder, env)
    exe = folder/'twc'
    subprocess.run(['node', 'tw.js', 'host', 'linux', '-o', exe], cwd=ROOT, check=True, env=env)
    image = exe.read_bytes()
    assert image[:6] == b'\x7fELF\x02\x01' and struct.unpack_from('<H', image, 18)[0] == 62
    start, = struct.unpack_from('<Q', image, 32)
    size, count = struct.unpack_from('<HH', image, 54)
    headers = [struct.unpack_from('<II', image, start+i*size) for i in range(count)]
    assert all(kind not in (2, 3) and flags & 3 != 3 for kind, flags in headers)
    assert (0x6474e551, 6) in headers  # Non-executable stack.
    # Generate reference artifacts with the existing host in one process.
    subprocess.run(['node', '-e', r"""
        const c = require('./compiler'), fs = require('node:fs'), path = require('node:path');
        const modules = c.build(), root = process.argv[1], cases = [];
        function add(name, input, expected) {
            const i = cases.length;
            fs.writeFileSync(path.join(root,i+'.tw'),input);
            try {
                const wasm = c.compile(input,modules,1);
                if (expected && !wasm.equals(expected)) throw Error('Self rebuild failed: '+name);
                fs.writeFileSync(path.join(root,i+'.wasm'),wasm);
                cases.push({name,status:0});
            } catch(e) {
                if (!e.status || !name.startsWith('bad-')) throw e;
                function diagnostic(diagnostics) {
                    try { c.compile(input,modules,1,undefined,undefined,{file:'SOURCE',diagnostics}); }
                    catch (err) { if (err.status!==e.status) throw err; return err.message+'\n'; }
                    throw Error('Expected diagnostic');
                }
                cases.push({name,status:e.status,error:diagnostic('text'),json:diagnostic('json').trimEnd().split('\n').map(JSON.parse)});
            }
        }
        // Use the same source fragments in both editions, as in TWBox's
        // standalone build. Keep the provider on its existing edition.
        const main = 'memory 1 1\nframes area32 auto\n'+
            'import "WATIO" "nextArg" fn nextArg(p:i32,cap:i32)->i32\n'+
            'import "WATIO" "getByte" fn getByte(p:i32)->i32\n'+
            'import "WATIO" "putByte" fn putByte(p:i32,b:i32)->i32\n'+
            'import "WATIO" "writeByte" fn writeByte(b:i32)->i32\n'+
            'import "WATIO" "writeAll" fn writeAll(p:i32,n:i32,err:i32=0)->i32\n'+
            'import "WATIO" "pathOffset" fn pathOffset(n:i32)->i32\n'+
            c.read('../src/twbox/support.tw')+'\n'+c.read('../src/twbox/echo.tw')+
            '\nexport fn run(seed:i32)->i32 {return echo()}\n';
        const bytes = 'frames auto\n'+c.read('../src/libwat/bytes.tw')+
            '\nexport fn run(n:i32)->i32 {let a="abc"\nreturn indexByte(a,n)+equalBytes(a,a)}';
        for (const edition of ['0.8','0.9']) {
            for (const [name,body] of [['echo',main],['bytes',bytes]]) {
                const text = Buffer.from('edition '+edition+'\n'+body);
                const file = name+edition+'.tw';
                fs.writeFileSync(path.join(root,'kit',file),text);
                add(file,text);
            }
        }
        fs.writeFileSync(path.join(root,'kit/wc.tw'),require('./tools/twbox').source('wc',true));
        fs.writeFileSync(path.join(root,'kit/cat.tw'),require('./tools/twbox').source('cat',true));
        for (const [id,file] of Object.entries(c.units))
            add(id,c.read('frontend/'+file+'.tw'),modules[id]);
        const targets = ['x86_64','driver64','win64','link64'];
        if (process.argv[2]!=='language') targets.push('app64','pe64','pack64','decode');
        add('make-link',c.read('make/link.tw'));
        for (const name of process.argv[2]==='all' ? c.targets : targets) add(name,c.read('backend/'+name+'.tw'));
        for (const file of fs.globSync('examples/**/*.tw').sort()) add(file,fs.readFileSync(file));
        const big = Array.from({length:10000},(_,i)=>'fn f'+i+'()->i32 { return '+i+' }\n').join('');
        const long = 'x'.repeat(8193);
        add('wide',Buffer.from(big+'export fn run(n:i32)->i32 { let '+long+'=n return '+long+'+f9999() }'));
        // Exercise named values and defaults through each installed frontend.
        for (const size of [65536,512])
            add('settings-'+size,Buffer.from('const Size='+size+' const Derived=Size+1 '+
                'fn f(x:i32=Derived)->i32{return x} export fn run(n:i32)->i32{return f()}'));
        add('edition09',fs.readFileSync('examples/edition09.tw'));
        const recovery = 'edition 0.9\nframes area32 auto\n';
        add('loop-recovery',Buffer.from(recovery+`
            enum Tag { A,B,C,D }
            fn pick(i:i32)->Tag { if i==0 {return Tag.A}; return Tag.B }
            fn some(i:i32)->?i32 { if i==0 {return None}; return Some(i) }
            fn add(a:i32,b:i32)->i32 { return a+b }
            export fn run(n:i32)->i32 {
                let total=0
                for i in 0..4 {
                    defer { total+=1 }
                    let x=add(0,match pick(i) {A=>add(0,some(i) orelse continue),B=>2,C=>3,D=>4})
                    if i>0 && (some(i-n) orelse break)>0 { total+=x }
                }
                while (some(n) orelse break)>0 {
                    n-=1
                    if n==4 {break}
                }
                return total+n
            }`));
        add('recover-values',Buffer.from(recovery+`
            enum E { A, B }
            const Values = [None,Some(9u64)]
            fn find(n:i32)->Result(i32,i32) {
                if n==0 {return Err(7)}
                return Ok(n)
            }
            export fn run(n:i32)->i32 {
                let scan = find(n) catch e { return e }
                let _ = find(n)
                let _ = n
                let a = match E.A {A=>[Some(3)],B=>[None]}
                let x = Values[1] orelse 0u64
                if match find(n) {Ok(v)=>v==scan,Err(e)=>false} {
                    return i32(x)+(a[0] orelse 1)+scan
                }
                return 0
            }`));
        for (const [name,body] of [
            ['no-loop','let x:?i32=None;let v=x orelse break'],
            ['missing-payload','let a=[None]'],
            ['borrowed-array','let a=[n,n]\nlet s:[]i32=a\na[0]=3'],
            ['zero-result','let a:[1]Result(i32,i32)=[]'],
            ['mask','let a:i32=0x80808080'],
            ['handler','let r:Result(i32,i32)=Ok(n)\nlet x=r catch e {let y=e}']
        ]) add('bad-recovery-'+name,Buffer.from(recovery+'export fn run(n:i32)->i32 {\n'+body+'\nreturn n\n}'));
        for (const [name,source] of [
            ['overflow','edition 0.9\nframes area32 auto\nimport "U" "f" fn f(a:[2147483641]u8)->i32\nexport fn run(n:i32)->i32{return n}'],
            ['void','edition 0.9\r\nfn f() {\r\nlet x = q }'],
            ['field','edition 0.9\nstruct P{x:i32}\nfn P.x(p:P)->i32{return p.x}'],
            ['version','edition 1.0\n'],
            ['separator','edition 0.9\r\nexport fn run()->i32 {let x=1 return x}'],
            ['condition','edition 0.9\nexport fn run()->i32 {if 1 {return 2}\nreturn 0}'],
            ['intrinsic','edition 0.9\nfn div_u(x:i32)->i32 {return x}'],
        ]) add('bad-edition-'+name,Buffer.from(source));
        add('bad-comment',Buffer.concat([Buffer.from('edition 0.9\n//'),Buffer.from([255])]));
        add('bad-namespace',Buffer.from('namespace lib namespace lib export fn run()->i32{return 0}'));
        add('bad-utf8',Buffer.concat([Buffer.from('export fn run()->i32{let s="'),
            Buffer.from([0xed,0xa0,0x80]),Buffer.from('" return s.len}')]));
        for (const [i,test] of require('./tests/diagnostic-spans').entries())
            add('bad-span-'+i,test.source);
        add('bad-recovery',Buffer.from(
            "fn first(count:i32)->i32{if count {return coutn} // }\r\n return '}'}\r\n"+
            'fn valid()->i32{return first(1)}\n'+
            'fn other()->i32{const x=1 x=2 return x}\n'+
            'export fn run()->i32{return valid()+unknown}'));
        add('bad-many',Buffer.from(Array.from({length:420},(_,i)=>
            'fn bad'+i+'()->i32{return missing'+i+'}\n').join('')));
        add('bad-empty',Buffer.alloc(0));
        const choice='enum Choice{A,B(i32)} export fn run(n:i32)->i32{match Choice.A {';
        for (const [name,arms] of [['variant','C=>0'],['repeated','A=>0,A=>1'],['coverage','A=>0'],
                                   ['payload','B=>0']])
            add('bad-enum-'+name,Buffer.from(choice+arms+'}}'));
        for (const [name,body] of [
            ['propagation','try n'],['cleanup','defer n'],['failure-only','errdefer close(n)'],
            ['error-type','let x:Result(?i32,u8)=Err(1) let y:Result(?i32,i32)=x'],
        ]) add('bad-'+name,Buffer.from('frames auto fn close(f:i32)->i32{return f} '+
            'export fn run(n:i32)->i32{'+body+' return n}'));
        add('bad-subject',Buffer.from('export fn run(n:i32)->i32{match n {A=>1}}'));
        add('bad-empty-array',Buffer.from('const Missing=[]'));
        const pair='fn pair()->(i32,u8){return 1,2} export fn run(n:i32)->i32{';
        add('bad-count',Buffer.from(pair+'let a,b,c=pair() return n}'));
        add('bad-result',Buffer.from(pair+'let _,b:i32=pair() return n}'));
        add('bad-type-label',Buffer.from('struct P{x:i32} fn f(p:P,b:i32)->i32{return b} '+
            'export fn run(n:i32)->i32{return f(b=n,p=n)}'));
        const signature='fn f(a:i32=0,b:i32)->i32{return b} export fn run(n:i32)->i32{return f(';
        for (const [name,args] of [['missing','a=n'],['duplicate','b=n,b=1'],['unknown','z=n']])
            add('bad-'+name,Buffer.from(signature+args+')}'));
        add('bad-ragged',Buffer.from('export fn run(n:i32)->i32 { let a=[[n,1],[2]] return n }'));
        add('bad-field',Buffer.from('struct P{x:i32}\r\nconst C=P{y:2}'));
        add('bad-record',Buffer.from('struct A{x:i32} struct B{x:i32}\nconst V:A=B{x:2}'));
        add('bad-range',Buffer.from('const C:[2]u8=[2,256]'));
        add('bad-eof',Buffer.from('export fn run()->i32{return 1'));
        add('bad-duplicate',Buffer.from(big+'export fn run(n:i32)->i32 { let n=0 return n }'));
        add('bad-type',Buffer.from('export fn run(n:i32)->i32 { let x:Missing=n return x }'));
        add('bad-truncated',Buffer.from(big+'export fn run(n:i32)->i32 { return '));
        fs.writeFileSync(path.join(root,'cases.json'),JSON.stringify(cases));
    """, folder, "language" if language_only else "all" if all_backends else "full"], cwd=ROOT, check=True)


def prepare_apps(folder, env):
    subprocess.run(['node','tools/twbox.js',folder/'linked','--linked'], cwd=ROOT, check=True, env=env)
    shutil.copyfile(ROOT/'src/libwat/stdio.tw',folder/'linked/stdio.tw')
    subprocess.run(['node','tools/twbox.js',folder/'box'], cwd=ROOT, check=True, env=env)
    for name, source in [('PARTS','parts'),('MAIN','combine')]:
        subprocess.run(['node','tw.js','compile',f'examples/abi/{source}.tw',
                        '-o',folder/(name+'.WAS'),'--unit',name], cwd=ROOT,check=True,env=env)
    subprocess.run(['node','tw.js','compile','compiler/backend/x86_64.tw',
                    '-o',folder/'emit.wasm'],cwd=ROOT,check=True,env=env)
    app = subprocess.check_output(['node',ROOT/'tools/link.js','emit.wasm','--elf64'],
                                  cwd=folder,input=b'PARTS\nMAIN\n',env=env)
    (folder/'app').write_bytes(app)
    for name in ('PRINT','MAIN'):
        subprocess.run(['node','tw.js','compile',f'examples/streams/{name.lower()}.tw',
                        '-o',folder/(name+'BOX.WAS'),'--unit',name],cwd=ROOT,check=True,env=env)
    for fmt in ['elf','pe']:
        image = subprocess.check_output(
            ['node',ROOT/'tools/link.js','emit.wasm','--'+fmt+'64'],cwd=folder,
            input=b'PRINT=PRINTBOX\nMAIN=MAINBOX\n',env=env)
        (folder/('reverse.'+fmt)).write_bytes(image)
    trap = folder/'trap.tw'
    trap.write_text('export fn run(n:i32)->i32 { let a:[2]i32=[40,42] return a[n] }')
    subprocess.run(['node','tw.js','compile',trap,'-o',folder/'TRAP.WAS','--unit','TRAP'],
                   cwd=ROOT,check=True,env=env)
    (folder/'trap').write_bytes(subprocess.check_output(
        ['node',ROOT/'tools/link.js','emit.wasm','--elf64'],cwd=folder,input=b'TRAP\n',env=env))


def check_generations(folder, cases, exe, wd):
    kit = folder/'kit'
    expected = exe.read_bytes()
    env = {'PATH': '/nonexistent'}

    def rebuild(parent, child):
        subprocess.run(['/bin/sh', 'tools/rebuild-linux.sh', parent, child],
                       check=True, env=env, cwd=kit, timeout=30)
        assert child.read_bytes() == expected

    second, third = wd/'second', wd/'third'
    rebuild(exe, second)
    rebuild(second, third)
    # Relocate backward and forward. A different unit order must change
    # the code layout but still reproduce the canonical build.
    names = ['STREAM','LEX','WIDE','TYPES','FOLD','NUM','PCKD','SHAPE','INIT','CALL','EXPR','VALUE','SLICE','STMT','PREFIX','MODULE','x86_64','driver64','link64']
    labels = {'x86_64': 'EMIT', 'driver64': 'HOST', 'link64': 'LINK'}
    units = {labels.get(c['name'], c['name']): (folder/f'{i}.wasm').read_bytes()
             for i, c in enumerate(cases) if c['name'] in names}

    def bundle(items):
        return b''.join(name.encode()+b'\n'+code for name, code in items)+b'END\n'

    target = wd/'reordered'
    def link(data):
        return subprocess.run([third, '--link', '-o', target], cwd=wd, env=env,
                              capture_output=True, input=data, timeout=15)

    result = link(bundle(reversed(list(units.items()))))
    assert result.returncode == 0, result
    reordered = target.read_bytes()
    assert reordered != expected
    rebuild(target, wd/'restored')

    # Change just the emitter in a private source tree. The first child
    # contains the new emitter, which generates the grandchild's startup.
    modified = wd/'modified'
    shutil.copytree(kit,modified)
    driver = modified/'compiler/backend/driver64.tw'
    driver.write_bytes(driver.read_bytes().replace(b'0x69642d2d',b'0x69442d2d'))
    parent = third
    for i in range(2):
        child = wd/f'modified-{i}'
        subprocess.run(['/bin/sh','tools/rebuild-linux.sh',parent,child],
                       check=True,env=env,cwd=modified,timeout=30)
        parent = child
    bad_source = wd/'empty.tw'
    bad_source.write_bytes(b'')
    error = subprocess.run([parent,'--Diagnostics=json',bad_source],capture_output=True,env=env,timeout=15)
    assert error.returncode and json.loads(error.stderr)['file']==str(bad_source)

    valid = bundle(units.items())
    wrong = valid.replace(b'\x03LEX\x04peek', b'\x03LEX\x04fail', 1)
    assert wrong != valid
    for bad in [b'', b'END\n', valid[:-1], valid[:-32], valid+b'x', wrong,
                b'STREAM\n'+units['STREAM']+valid,
                bundle((k,v) for k,v in units.items() if k!='SHAPE'),
                bundle((k,v) for k,v in units.items() if k!='HOST'),
                bundle({**units, 'EMIT': units['MODULE']}.items())]:
        result = link(bad)
        assert result.returncode == 72 and not result.stdout, result
        assert target.read_bytes() == reordered
    print('Two identical native rebuilds, reordered graph and failed links verified')


def check_incremental(kit,tool,wd,env):
    from hashlib import sha256
    cache = wd/'cache'
    cache.mkdir()
    windows = tool.suffix == '.exe'
    out = wd/('incremental.exe' if windows else 'incremental')
    lib, helper, main = [wd/f'{name}.tw' for name in ('lib','helper','main')]
    plan = [f'lib={lib}',f'extra={helper}',f'main={main}']
    command = [tool,'--make','--cache',cache,out]

    def invoke(*args,success=True):
        old = out.read_bytes() if out.exists() else None
        p = subprocess.run(args,cwd=kit,env=env,capture_output=True,timeout=15)
        assert (p.returncode==0)==success,(p,args)
        if not success:
            assert out.read_bytes()==old
        return p.stderr.decode().splitlines()

    def compare(changed,value,emitted=None):
        log = invoke(*command,*plan)
        assert [s[8:] for s in log if s.startswith('compile ')]==changed,log
        if emitted is not None:
            assert [s[5:] for s in log if s.startswith('emit ')]==emitted,log
        clean = wd/('clean.exe' if windows else 'clean')
        invoke(tool,'--make',clean,*plan)
        assert out.read_bytes()==clean.read_bytes()
        assert subprocess.check_output([out,'40'],env=env)==f'{value}\n'.encode()
        return log

    if not windows:
        for n in [0,1,55,56,63,64,65,127,128,4097,131073]:
            data = bytes((i*13+97)&255 for i in range(n))
            assert subprocess.check_output([tool,'--hash'],input=data,env=env)==(
                sha256(data).hexdigest()+'\n').encode()
    original = ('export fn add(n:i32,bias:i32=2)->i32 { return n+bias }\n'
                'export fn other(x:i32=0)->i32 { return x }\n')
    lib.write_text(original)
    helper.write_text('import "lib" "other" fn other(x:i32=0)->i32 '
                      'export fn extra(x:i32)->i32 { return other(x) }')
    main.write_text('import "lib" "add" fn add(n:i32,bias:i32=2)->i32 '
                    'import "extra" "extra" fn extra(x:i32)->i32 '
                    'export fn run(n:i32)->i32 { return add(n)+extra(0) }')
    compare(['lib','extra','main'],42,['lib','extra','main'])
    stat = out.stat()
    assert compare([],42,[])[-1].startswith('up to date ')
    assert out.stat().st_ino==stat.st_ino
    manifest = cache/'u0.twi'
    if not windows:
        assert not any(p.stat().st_mode & 0o111 for p in cache.iterdir())
    before = manifest.read_bytes()
    changed = original.replace('bias:i32=2','bias:i32=9')
    lib.write_text(changed)
    # The provider's default is source metadata. The explicit import
    # declaration remains authoritative for the compiled constant.
    compare(['lib','main'],42,[])
    after = manifest.read_bytes()
    assert before.splitlines()[0]==after.splitlines()[0] and before!=after
    assert out.stat().st_ino!=stat.st_ino
    lib.write_text(changed.replace('n+bias','n+bias+1'))
    compare(['lib'],43,['lib'])
    lib.write_text(lib.read_text().replace('x:i32=0','v:i32=0').replace('return x','return v'))
    compare(['lib','extra'],43,[])
    main.write_text(main.read_text().replace('bias:i32=2','bias:i32=9'))
    compare(['main'],50,['main'])
    for suffix in ['two','twi','key']:
        path = cache/f'u0.{suffix}'
        path.write_bytes(b'damaged')
        compare(['lib'],50)
    # A cached native object is independent of the validated frontend.
    native = cache/'u0.twn'
    binary = native.read_bytes()
    assert binary[:4]==b'TWN3'
    assert binary[20:52].hex()==manifest.read_text().splitlines()[0][2:]
    for broken in [binary[:-1],binary[:52]+bytes([binary[52]^1])+binary[53:],
                   (cache/'u1.twn').read_bytes()]:
        native.write_bytes(broken)
        compare([],50,['lib'])
        assert native.read_bytes()==binary
    native.unlink()
    compare([],50,['lib'])
    out.write_bytes(b'damaged')
    assert compare([],50,[])[-1].startswith('link ')
    lib.write_text('export fn add(n:i32)->i32 { return n }')
    log = invoke(*command,*plan,success=False)
    assert 'Unresolved import: extra lib.other' in log,log
    lib.write_text('invalid source')
    invoke(*command,*plan,success=False)
    lib.write_text(original)
    compare(['lib','extra','main'],49)
    # A provider can come later in the plan and import its own caller.
    # Quoted delimiters in the private manifest leave spaces intact.
    cycle = [f'first unit={lib}',f'main={main}']
    lib.write_text('frames 32 area32 import "main" "again" fn again(n:i32)->i32 '
                   'export area32 fn bounce(n:i32)->i32 { return again(n)+1 }')
    main.write_text('frames 32 area32 import "first unit" "bounce" fn bounce(n:i32)->i32 '
                    'export area32 fn again(n:i32)->i32 { return n+1 } '
                    'export fn run(n:i32)->i32 { return bounce(n) }')
    plan[:] = cycle
    compare(['first unit','main'],42,['first unit','main'])
    compare([],42,[])
    main.write_text(main.read_text().replace('again(n:i32)','again(v:i32)').replace('n+1','v+1'))
    compare(['main','first unit'],42,[])
    invoke(*command,*cycle[:-1],success=False)
    compare([],42,[])
    # Missing plan commit and an absent source must not publish a file.
    if not windows:
        bad = subprocess.run([tool,'--plan'],input=b'00broken',capture_output=True,env=env,timeout=5)
        assert bad.returncode==72 and not bad.stdout
    invoke(*command,'first unit=missing.tw',cycle[1],success=False)
    for dest in [cache/'u0.two',cache/'image.key',tool,lib]:
        saved = dest.read_bytes()
        invoke(*command[:-1],dest,*plan,success=False)
        assert dest.read_bytes()==saved
    invoke(*command,'first unit=--make',cycle[1],success=False)
    invoke(*command,'first unit='+str(cache/'u0.two'),cycle[1],success=False)
    invoke(*command,'',success=False)
    compare([],42,[])
    # Exercise the slot counter across 9 -> 10, with literal shell
    # punctuation and an equals sign in a path.
    odd = wd/'literal $x; space=1.tw'
    odd.write_text('export fn value(n:i32)->i32 { return n }')
    plan[:0] = [f'aux {i}={odd}' for i in range(10)]
    compare([f'aux {i}' for i in range(10)]+['first unit','main'],42)
    if not windows:
        assert (cache/'u10.two').read_bytes()==subprocess.check_output([tool,lib],env=env)
    compare([],42,[])
    # Same Wasm, different nested default. Recompile the dependent
    # caller, whose explicit import still supplies the old argument.
    header = 'struct P { a:[2]i32 } '
    sig = 'fn val(p:P=P{a:[2,40]})->i32 '
    lib.write_text(header+'export '+sig+'{return p.a[0]+p.a[1]}')
    main.write_text(header+'import "DATA" "val" '+sig+'export fn run(n:i32)->i32{return val()}')
    plan[:] = [f'DATA={lib}',f'MAIN={main}']
    compare(['DATA','MAIN'],42)
    lib.write_text(lib.read_text().replace('[2,40]', '[3,40]'))
    compare(['DATA','MAIN'],42,[])
    compare([],42,[])
    # New typed leaves must change the export key even when the
    # physical area32 ABI and generated instructions stay identical.
    lib.write_bytes((ROOT/'examples/abi/readings.tw').read_bytes())
    main.write_bytes((ROOT/'examples/abi/scaled.tw').read_bytes())
    plan[:] = [f'DATA={lib}',f'MAIN={main}']
    compare(['DATA','MAIN'],42)
    compare([],42,[])
    assert b'TWI4' in (cache/'u0.two').read_bytes()
    lib.write_text(lib.read_text().replace('step:u64','step:i64'))
    invoke(*command,*plan,success=False)
    main.write_text(main.read_text().replace('step:u64','step:i64'))
    log = invoke(*command,*plan)
    assert subprocess.check_output([out,'40'],env=env)==b'42\n'
    compare([],42,[])
    print('Native scheduling, cycles, export invalidation, SHA-256 and cache recovery verified')


def check_native_kit(kit,exe,tool,wd,env):
    # Each generation gets only sources and manifests. The preceding
    # generation supplies both executables by absolute path.
    previous = None
    for i in range(2):
        root = wd/f'clean generation {i}'
        shutil.copytree(kit/'compiler',root/'compiler')
        (root/'tools').mkdir()
        children = []
        for name,parent in [('twc',exe),('twmake',tool)]:
            manifest = Path('tools')/(name+'.units')
            shutil.copyfile(kit/manifest,root/manifest)
            child = root/name
            subprocess.run([tool,'--make','--kit',exe,child,manifest],cwd=root,
                           env=env,check=True,timeout=30)
            assert child.read_bytes()==parent.read_bytes()
            children.append(child)
        exe,tool = children
        artifacts = {}
        for source in sorted((root/'compiler').rglob('*.tw')):
            for compiler in children:
                artifacts[compiler.name,source.relative_to(root)] = subprocess.check_output(
                    [compiler,source],cwd=root,env=env,timeout=10)
        if previous is not None:
            assert previous == artifacts
        previous = artifacts
        # Broken kit plans may never replace a working tool.
        failed = root/'failed'
        failed.write_bytes(b'previous')
        broken = root/'broken.units'
        broken.write_bytes(b'STREAM=compiler/frontend/stream.tw\r\nLEX=absent.tw')
        bad = subprocess.run([tool,'--make','--kit',exe,failed,broken],
                             cwd=root,env=env,capture_output=True,timeout=10)
        assert bad.returncode and failed.read_bytes()==b'previous'
    print(f'Two clean native kits identical, including {len(previous)} Wasm and interface artifacts')
    return tool


def check_stream_graph(folder,tool,wd,env,fmt):
    kit = folder/'kit'
    exe = wd/'stream graph.exe'
    cache = wd/'graph cache'
    cache.mkdir()
    lib, main = wd/'lib.tw', wd/'entry.tw'
    for dest, name in [(lib,'print'), (main,'main')]:
        shutil.copyfile(kit/f'examples/streams/{name}.tw',dest)

    def build(*units, cached=True, success=True):
        previous = exe.read_bytes() if exe.exists() else None
        args = ['--cache',cache] if cached else []
        result = subprocess.run([tool,'--make',*args,exe,*units],cwd=kit,env=env,
                                capture_output=True,timeout=15)
        assert (result.returncode==0)==success, (units,result)
        if not success:
            assert exe.read_bytes()==previous

    def run(*args, expected=0):
        r = subprocess.run([exe,*args],cwd=wd,env=env,capture_output=True,timeout=5)
        assert r.returncode==expected and not r.stderr, r
        return r.stdout

    specs = (f'PRINT={lib}',f'MAIN={main}')
    for cached in (False, True, True):
        build(*specs,cached=cached)
        assert exe.read_bytes()==(folder/('reverse.'+fmt)).read_bytes()
        assert run('first', 'a\u00e7\u00e3o')=='a\u00e7\u00e3o\nfirst\n'.encode()
        assert run('first',expected=2)==b''

    # Only the library uses the host. The main unit has a different layout.
    main.write_text('frames 64 area32 import "PRINT" "printNext" fn p()->i32 '
                    'export fn run(n:i32)->i32{return p()}')
    build(*specs)
    assert run('solo')==b'solo\n'
    original = lib.read_text()
    for old,new in [('"write"','"wrong"'),('cap:i32','cap:u32'),('platform','unknown')]:
        lib.write_text(original.replace(old,new))
        build(*specs,success=False)
    lib.write_text(original)
    build(*specs)
    assert run('restored')==b'restored\n'

    # Open in the caller, use and close in the callee, then output again
    # from the original unit. This also exercises the Win64 scratch area.
    main.write_text("""frames area32 auto
        import "platform" "arg" fn arg(p:i32,n:i32)->i32
        import "platform" "open" fn open(p:i32,n:i32)->i32
        import "PRINT" "show" fn show(h:i32)->i32
        import "platform" "write" fn write(p:i32,n:i32)->i32
        export fn run(seed:i32)->i32 {
            const n=arg(0,65535)
            if n<0 { return 1 }
            store8(n,0)
            const handle=open(0,n)
            if handle<0 { return 2 }
            if show(handle) { return 3 }
            return write(0,n)!=n
        }""")
    lib.write_text("""frames area32 auto
        import "platform" "readFile" fn read(p:i32,n:i32,h:i32)->i32
        import "platform" "close" fn close(h:i32)->i32
        import "platform" "write" fn write(p:i32,n:i32)->i32
        export area32 fn show(h:i32)->i32 {
            const n=read(0,4096,h)
            if close(h) { return 1 }
            return write(0,n)!=n
        }""")
    name = 'a\u00e7\u00e3o file.bin'
    data = bytes(range(256))*8
    (wd/name).write_bytes(data)
    build(*specs)
    assert run(name)==data+name.encode()

    # A real library shared across an application-only rebuild.
    linked = folder/'linked'
    shutil.copyfile(linked/'stdio.tw',lib)
    shutil.copyfile(linked/'twbox.tw',main)
    units = (f'WATIO={lib}',f'MAIN={main}')
    reference = linked/('windows/twbox.exe' if fmt=='pe' else 'twbox')
    for cached in (False,True,True):
        build(*units,cached=cached)
        assert exe.read_bytes()==reference.read_bytes()
        assert run('cat',name)==data
        assert run('wc','-c',name)==b'2048 '+name.encode()+b'\n'
    obj = cache/'u0.twn'
    os.utime(obj,(1000000000,1000000000))
    stamp = obj.stat().st_mtime_ns
    main.write_bytes(main.read_bytes().replace(b'"echo"',b'"say"'))
    build(*units)
    assert run('say','hello')==b'hello\n'
    assert obj.stat().st_mtime_ns==stamp

    # One frame page in the client, no raw buffer. Keep the full library
    # cached across clients, then force relocation by adding a dead body.
    shutil.copyfile(kit/'examples/streams/double.tw',main)
    build(*units)
    assert run('2147483647')==b'4294967294\n'
    double_size = exe.stat().st_size
    shutil.copyfile(kit/'examples/streams/newline.tw',main)
    build(*units)
    assert run()==b'\n'
    newline = exe.read_bytes()
    assert len(newline)<double_size<len(reference.read_bytes())
    assert obj.stat().st_mtime_ns==stamp
    old = lib.read_bytes()
    extra = b'export area32 fn unused(n:i32)->i32 { return readFile(0,n,0) }\n'
    lib.write_bytes(old.replace(b'fn fits(',extra+b'fn fits('))
    for cached in (True,False):
        build(*units,cached=cached)
        assert exe.read_bytes()==newline
        assert run()==b'\n'

    # Recursion must mark the cycle once, relocate the backward call
    # and keep the service used by the base case.
    lib.write_text("""frames area32 auto
        import "platform" "write" fn write(p:i32,n:i32)->i32
        fn dead(n:i32)->i32 {return n+42}
        export area32 fn down(n:i32)->i32 {
            let status = 0
            if n { status = down(n-1) }
            else { store8(0,65) status = write(0,1)!=1 }
            return status
        }""")
    main.write_text("""memory 1 1 frames area32 auto
        import "WATIO" "down" fn down(n:i32)->i32
        export fn run(n:i32)->i32 {return down(8)}""")
    build(*units)
    assert run()==b'A'

    # Explicit providers win even for a matching builtin service name.
    lib.write_text('frames area32 auto export area32 fn more()->i32{return 42}')
    main.write_text('frames area32 auto import "platform" "more" fn more()->i32 '
                    'export fn run(n:i32)->i32{return more()}')
    build(f'platform={lib}',specs[1])
    assert run()==b'42\n'


def check_json(run, src, out, case):
    result = run('--diagnostics=json', src, '-o', out)
    assert result.returncode == case['status'] and not result.stdout, result
    assert [json.loads(line) for line in result.stderr.splitlines()] == [dict(item,file=str(src)) for item in case['json']], result


def driver_error(tool, wd, env, status, *args, data=None):
    result = subprocess.run([tool,'--diagnostics=json',*args],cwd=wd,env=env,
                            input=data,capture_output=True,timeout=15)
    assert result.returncode==status and not result.stdout, result
    assert len(result.stderr.splitlines())==1, result
    record = json.loads(result.stderr)
    assert record['severity']=='error' and record['code']==f'TW{status:04d}', result
    assert record['message'].strip(), result
    return record


def check_normalization(tool, wd, env, src):
    def emit(expr):
        src.write_bytes(f'edition 0.9\nexport fn run(n:i32)->i32 {{return i32({expr})}}'.encode())
        return subprocess.check_output([tool,src],cwd=wd,env=env,timeout=10)

    for kind in ('i8','u8','i16','u16'):
        expr = f'{kind}(n)+1'
        assert emit(expr)==emit(f'{kind}({expr})')
    assert emit('u8(n)')!=emit('i8(u8(n))')


def check_driver_diagnostics(tool, wd, env, src):
    check_normalization(tool, wd, env, src)
    driver_error(tool,wd,env,64)
    driver_error(tool,wd,env,66,'absent source.tw')
    src.write_bytes(b'export fn run(n:i32)->i32{return n}')
    driver_error(tool,wd,env,74,src,'-o',wd/'absent'/'out')
    if tool.suffix=='.exe':
        driver_error(tool,wd,env,72,'--link',src)
    else:
        driver_error(tool,wd,env,72,'--link',data=b'broken')
    print('JSON usage, input, output and bundle errors verified')


def check_link_diagnostics(kit, tool, out, wd, env):
    lib, main = wd/'provider test.tw', wd/'caller test.tw'
    if tool.suffix != '.exe':
        lib = wd/'provider "test" \\ data.tw'
    cache = wd/'diagnostic-cache'
    cache.mkdir()
    previous = out.read_bytes()

    if tool.suffix != '.exe':
        driver_error(tool,kit,env,64,'--make')
        result = subprocess.run([tool,'--make','--diagnostics=json'],cwd=kit,env=env,capture_output=True,timeout=15)
        assert result.returncode==64 and json.loads(result.stderr)['code']=='TW0064', result
    driver_error(tool,kit,env,64,'--make',out,'broken')
    driver_error(tool,kit,env,74 if tool.suffix=='.exe' else 66,'--make',out,'MAIN=absent.tw')
    main.write_bytes(b'import "LIB" "absent" fn missing(x:i32)->i32 '
                     b'export fn run(n:i32)->i32{return missing(n)}')
    lib.write_bytes(b'export fn other(x:i32)->i32{return x}')
    for args in [[],['--cache',cache]]:
        for providers in [[],[f'LIB={lib}']]:
            err = driver_error(tool,kit,env,72,'--make',*args,out,*providers,f'MAIN={main}')
            assert err['message']=='Unresolved import: MAIN LIB.absent', err
            assert err.get('file')==str(main) and out.read_bytes()==previous, err
            assert err['offset']==main.read_bytes().index(b'missing') and err['length']==7, err

    # A later missing import must recover its own alias even on a warm cache.
    main.write_bytes(b'import "LIB" "other" fn ok(x:i32)->i32\r\n'
                     b'\timport "LIB" "absent" fn second(x:i32)->i32 '
                     b'export fn run(n:i32)->i32{return second(ok(n))}')
    args = ['--make','--cache',cache,out,f'LIB={lib}',f'MAIN={main}']
    err = driver_error(tool,kit,env,72,*args)
    assert err['line']==2 and err['offset']==main.read_bytes().index(b'second') and err['length']==6, err
    result = subprocess.run([tool,*args],cwd=kit,env=env,capture_output=True,timeout=15)
    assert result.returncode==72 and b'^^^^^^' in result.stderr and out.read_bytes()==previous, result

    # A worker error must not be followed by progress or job failure text.
    main.write_bytes(b'export fn run(n:i32)->i32{\r\n\treturn missing\r\n}')
    cmd = [tool,'--diagnostics=json','--make','--cache',cache,out,f'MAIN={main}']
    result = subprocess.run(cmd,cwd=kit,env=env,capture_output=True,timeout=15)
    assert result.returncode==3 and not result.stdout and out.read_bytes()==previous, result
    error = json.loads(result.stderr)
    assert (error['file'],error['code'],error['line'],error['column'],error['length']) == (
        str(main),'TW0003',2,9,7), error
    main.write_bytes(b'fn first(count:i32)->i32{return coutn}\r\n'
                     b'export fn run(n:i32)->i32{return first(n)+missing}')
    result = subprocess.run(cmd,cwd=kit,env=env,capture_output=True,timeout=15)
    assert result.returncode==3 and not result.stdout and out.read_bytes()==previous, result
    reports = [json.loads(line) for line in result.stderr.splitlines()]
    assert [r['line'] for r in reports]==[1,2] and reports[0]['hint']=='Did you mean count?', result
    main.write_bytes(b'export fn run(n:i32)->i32{return n}')
    for _ in range(2):
        result = subprocess.run(cmd,cwd=kit,env=env,capture_output=True,timeout=15)
        assert not result.returncode and not result.stdout and not result.stderr, result
    previous = out.read_bytes()

    # Only the edition byte changes. Successful builds must publish
    # a new contract even when the resulting code is byte-identical.
    for version, tag in [(b'8',b'TWI4'), (b'9',b'TWI5'), (b'8',b'TWI4')]:
        main.write_bytes(b'edition 0.'+version+b'\nexport fn run(n:i32)->i32{return n}')
        for _ in range(2):
            result = subprocess.run(cmd,cwd=kit,env=env,capture_output=True,timeout=15)
            assert result.returncode==0 and not result.stderr, result
            assert tag in (cache/'u0.two').read_bytes()
    previous = out.read_bytes()
    main.write_bytes(b'edition 0.9\nexport fn run(n:i32)->i32{let x=n return x}')
    for _ in range(2):
        result = subprocess.run(cmd,cwd=kit,env=env,capture_output=True,timeout=15)
        assert result.returncode==45 and out.read_bytes()==previous, result
        assert json.loads(result.stderr)['edition']=='0.9'
    main.write_bytes(main.read_bytes().replace(b'0.9',b'0.8'))
    result = subprocess.run(cmd,cwd=kit,env=env,capture_output=True,timeout=15)
    assert result.returncode==0 and not result.stderr, result
    previous = out.read_bytes()

    def mismatch(expected, provided, detail, *, cached=False, tokens=("local","pick")):
        main.write_bytes(('\r\n\t'+expected).encode())
        lib.write_bytes(('\n\n'+provided).encode())
        args = ['--cache',cache] if cached else []
        result = subprocess.run([tool,'--make',*args,out,f'DATA={lib}',f'MAIN={main}'],
                                cwd=kit,env=env,capture_output=True,timeout=15)
        assert result.returncode == 72 and not result.stdout, result
        message = 'MAIN -> DATA.pick '+detail
        text = result.stderr.decode()
        assert message in text.splitlines(), result
        assert str(main)+':' in text and str(lib)+':' in text and text.count('^') >= sum(map(len,tokens)), text
        result = subprocess.run([tool,'--make','--diagnostics=json',*args,out,f'DATA={lib}',f'MAIN={main}'],
                                cwd=kit,env=env,capture_output=True,timeout=15)
        assert result.returncode==72 and not result.stdout, result
        data = json.loads(result.stderr)
        assert data['code']=='TW0072' and data['message']==message, data
        for loc, path, token in [(data,main,tokens[0]),(data['related'][0],lib,tokens[1])]:
            assert loc['file']==str(path) and loc['length']==len(token), loc
            source = path.read_bytes()
            assert source[loc['offset']:][:len(token)]==token.encode(), loc
            before = source[:loc['offset']]
            assert loc['line']==before.count(b'\n')+1 and loc['column']==len(before.split(b'\n')[-1])+1, loc
        assert out.read_bytes() == previous

    area = 'frames area32 '
    imp = 'import "DATA" "pick" fn local'
    exp = 'export area32 fn pick'
    entry = ' export fn run(n:i32)->i32{return n}'
    result = 'Result(?i32,u8)'
    mismatch(area+imp+'(x:'+result+')->i32'+entry,
             area+exp+'(x:Result(?i32,i8))->i32{return 0}',
             'argument 1 x.Err: expected u8, got i8',cached=True,
             tokens=(result,'Result(?i32,i8)'))
    choice = area+'enum Choice { Empty, Value(i32) } '
    consumer = choice+imp+'(x:Choice)->i32'+entry
    producer = choice+exp+'(x:Choice)->i32{return 1}'
    for payload in ('', '(u32)'):
        mismatch(consumer,producer.replace('Value(i32)','Value'+payload),
                 'argument 1 x.Value: expected i32, got '+('u32' if payload else 'no payload'),
                 cached=True,tokens=('Choice','Choice'))
    header = area+'struct Item { tag:u8, value:i64 } struct Box { items:[3]Item } '
    caller = header+imp+'(n:i32,box:Box)->i32'+entry
    provider = header+exp+'(n:i32,b:Box)->i32{return n}'
    for cached in (False, True, True):
        mismatch(caller,provider.replace('i64','u64'),
                 'argument 2 box.items[].value: expected i64, got u64',cached=cached,tokens=('Box','Box'))
    for old,new,detail in [
        ('[3]', '[4]', 'box.items: expected [3], got [4]'),
        ('value:', 'other:', 'box.items[] field: expected value, got other'),
        (', value:i64', '', 'box.items[] field count: expected 2, got 1'),
        ('Item', 'Data', 'box.items[]: expected Item, got Data'),
    ]:
        mismatch(caller,provider.replace(old,new),'argument 2 '+detail,tokens=('Box','Box'))
    mismatch(caller,area+exp+'(n:i32)->i32{return n}','parameter count: expected 2, got 1')
    # Names and defaults are caller metadata. Skip the complete default
    # to locate the next argument, even for a long label.
    label = 'value'+'x'*1024
    mismatch(area+imp+'(a:i32=3,'+label+':i32)->i32'+entry,
             area+exp+'(first:i32,second:u32)->i32{return first}',
             'argument 2 '+label+': expected i32, got u32',tokens=('i32','u32'))
    mismatch(header+imp+'(n:i32)->(i32,Box)'+entry,
             header.replace('i64','u64')+exp+'(n:i32)->(i32,Box){let b:Box=Box{items:[]} return n,b}',
             'result 2.items[].value: expected i64, got u64',tokens=('Box','Box'))
    mismatch(area+imp+'(\r\n\tvalues:[12]u8)->i32'+entry,
             area+exp+'(\n\titems:[13]u8)->i32{return 0}',
             'argument 1 values: expected [12], got [13]',tokens=('[12]u8','[13]u8'))
    pair = area+imp+'(n:i32)->(i32,u8)'+entry
    mismatch(pair,area+exp+'(n:i32)->(i32,i8){return n,1}','result 2: expected u8, got i8',tokens=('u8','i8'))
    mismatch(pair,area+exp+'(n:i32)->i32{return n}','result count: expected 2, got 1')
    mismatch(area+imp+'(n:i32)->i32'+entry,area+exp+'(n:i32)->u32{return 1}',
             'result 1: expected i32, got u32',tokens=('i32','u32'))
    mismatch(area+imp+'(n:i32)->i32'+entry,'export fn pick(n:i32)->i32{return n}',
             'calling convention: expected area32, got direct32')
    print('Native clean and cached cross-unit diagnostics and output preservation verified')


def check_library_project(invoke,answer,main,other,out,cache,env):
    # The provider pins 0.8. Both project defaults must keep its names,
    # nominal error payload and multi-result functions intact.
    client = """edition 0.9
memory 2 16
frames area32 auto
import libwat.stdio as io
export fn run(n:i32)->i32 {
    let r:Result(i32,io.IOError)=io.openInput(-1)
    let h=match r { Ok(handle)=>handle, Err(e)=>90 }
    let bad=io.openInput(0)
    let failed=match bad { Ok(v)=>0, Err(e)=>match e {
        OpenFailed=>1, ReadFailed=>2, WriteFailed=>3, CloseFailed=>4
    } }
    let size=io.utf8.size(8364)
    let state,c=io.utf8.step(0,65)
    if h != -1 || failed != 1 || size != 3 || state != 0 { return 91 }
    return io.writeByte(c)
}
"""
    main.write_bytes(client.encode())
    args = ('--cache',cache,out,main)
    for opts in [(),('--edition=0.9',)]:
        invoke(*opts,out,main)
        assert answer()==b'A'
        invoke(*opts,*args)
        assert b'up to date' in invoke(*opts,*args)
        assert answer()==b'A'
    main.write_bytes(client.replace('io.utf8.size(8364)','io.utf8.valid(65,1)').encode())
    invoke(*args,success=False)

    for edition in ['0.8','0.9']:
        main.write_text('edition 0.9\nframes area32 auto\nimport other\n'
                        'export fn run(n:i32)->i32{let r=other.check()\nreturn 0}')
        src = (f'edition {edition}\nframes area32 auto\nenum Hidden{{Bad}}\n'
               'export area32 fn check()->Result(i32,Hidden){return Ok(1)}\n')
        other.write_bytes(src.encode())
        err = json.loads(invoke('--diagnostics=json',*args,success=False))
        assert err['code']=='TW0051' and err['file']==str(other),err
        assert err['offset']==src.index('Hidden') and 'Hidden' in err['message'],err
        other.write_bytes(src.replace('enum Hidden','export enum Hidden').encode())
        invoke(*args)
        assert answer('40')==b'0\n'

    # A hidden type in an exported field or method owner must fail in
    # the provider even when the importing unit only uses another export.
    main.write_bytes(b'edition 0.9\nimport other\nexport fn run(n:i32)->i32{return other.answer(n)}')
    for declaration in ('export struct Box{parts:[2]Hidden}',
                        'export area32 fn Hidden.read()->i32{return 42}'):
        src = ('edition 0.8\nframes area32 auto\nstruct Hidden{x:i32}\n'
               f'{declaration}\nexport fn answer(n:i32)->i32{{return n+2}}\n')
        other.write_bytes(src.encode())
        err = json.loads(invoke('--diagnostics=json',*args,success=False))
        assert err['code']=='TW0051' and err['offset']==src.index('Hidden'),err
        other.write_bytes(src.replace('struct Hidden','export struct Hidden').encode())
        invoke(*args)
        assert answer('40')==b'42\n'

    # Reuse a dirty frame. Every omitted scalar must overwrite a full ABI word.
    for kind,default,value in [('bool','false',0),('bool','true',1),('u8','250',250),
                               ('u16','45000',45000),('i8','-7',-7),('i16','-1000',-1000)]:
        other.write_bytes(('edition 0.9\nmemory 1 1\nframes area32 auto\n'
                           f'export area32 fn flag(n:i32,on:{kind}={default},k:i32=0)->i32 '
                           '{return 10*n+i32(on)+k}').encode())
        main.write_bytes(b"""edition 0.9
memory 1 1
frames area32 auto
import other
struct P { a:i32, b:i32, d:i32 }
fn dirty(p:P)->i32 { let q=p; return q.a+q.b+q.d }
fn use(p:P,n:i32)->i32 {
    let z=dirty(p)
    if n==0 { return other.flag(3) }
    return other.flag(k=1,n=3)
}
export fn run(n:i32)->i32 {
    let p=P{a:0x7a7a7a7a,b:0x7b7b7b7b,d:0x7c7c7c7c}
    return use(p,n)
}
""")
        invoke(*args)
        assert answer('0')==f'{30+value}\n'.encode()
        assert answer('1')==f'{31+value}\n'.encode()

    # Validate before dead-code pruning or publication, including --wasm.
    for name,signature,reason in [
        ('missing','(p:i32)->i32','known host service'),
        ('tooLongForAnEdge','(p:i32)->i32','known host service'),
        ('write','(p:i32)->i32','area32 (i32, i32) -> i32'),
        ('create','(p:i32,n:i32,b:bool)->i32','area32 (i32, i32, i32) -> i32'),
        ('more','()->bool','area32 () -> i32'),
    ]:
        main.write_bytes(('edition 0.9\nmemory 2 2\nframes area32 auto\n'
                          f'import "platform" "{name}" fn probe{signature}\n'
                          'export fn run(n:i32)->i32{return n}\n').encode())
        for options in [(),('--cache',cache),('--wasm',)]:
            cmd = (*options,out,main)
            text = invoke(*cmd,success=False).decode()
            err = json.loads(invoke('--diagnostics=json',*cmd,success=False))
            assert err['code']=='TW0072' and err['file']==str(main) and err['line']==4,err
            for part in ('MAIN','platform.'+name,reason):
                assert part in text and part in err['message'], (text,err)
    for layout in ('memory 2 16\nframes area32 auto','memory 2 2\nframes 32768 area32 auto'):
        src = (f'edition 0.9\n{layout}\n'
               'import "platform" "write" fn write(p:i32,n:i32)->i32\n'
               'export fn run(n:i32)->i32{return write(0,1)}\n')
        main.write_bytes(src.encode())
        err = json.loads(invoke('--diagnostics=json',*args,success=False))
        assert err['code']=='TW0072' and err['file']==str(main) and err['line']==4,err
        for part in ('MAIN','platform.write','memory 2 2','65536'):
            assert part in err['message'],err
        assert b'platform.write' in invoke(out,main,success=False)
    err = json.loads(invoke('--diagnostics=json','--cache',cache,cache/'image.key',main,success=False))
    assert err['code']=='TW0064' and 'cache' in err['message'],err

    # A growing client can use the fixed-size service through a typed
    # by-value interface. A short tail must not include a previous read.
    main.write_bytes(b"""edition 0.9
memory 2 16
frames area32 auto
import libwat.blocks as b
fn transfer()->Result(i32,b.ReadError) {
    while true {
        let block = try b.next(-1)
        if block.count == 0 { return Ok(0) }
        if block.count == 1 && block.words[0] > 255 { return Ok(2) }
        if !b.put(block) { return Ok(3) }
    }
    return Ok(4)
}
export fn run(n:i32)->i32 {
    if memgrow(3) < 0 { return 5 }
    return match transfer() { Ok(code)=>code, Err(e)=>6 }
}
""")
    invoke(*args)
    assert b'up to date' in invoke(*args)
    for n in (0,1,4095,4096,4097,8195):
        data=(bytes(range(256))*33)[:n]
        assert subprocess.check_output([out],input=data,env=env,timeout=10)==data


def check_project(kit,tool,out,env):
    # Compile original files on disk. The host supplies no signatures.
    def invoke(*args, success=True):
        previous = out.read_bytes() if out.exists() else None
        p = subprocess.run([tool,'--make',*args],cwd=kit,env=env,
                           capture_output=True,timeout=20)
        assert (p.returncode==0)==success and not p.stdout, (args,p)
        if not success:
            assert out.read_bytes()==previous
        return p.stderr

    def answer(*args):
        return subprocess.check_output([out,*args],env=env,timeout=10)

    invoke(out,'src/echo.tw')
    assert answer('alpha','','two words')==b'alpha  two words\n'
    assert answer()==b'\n'
    with TemporaryDirectory(dir=out.parent) as tmp:
        root = Path(tmp)
        cache = root/'cache'
        cache.mkdir()
        contract_cache = root/'contract-cache'
        contract_cache.mkdir()
        # A source-only change to a parameter contract must invalidate
        # cached consumers, even though the positional ABI is unchanged.
        provider = root/'options.tw'
        caller = root/'use.tw'
        header = 'edition 0.9\nframes area32 auto\n'
        settings = header+'export area32 fn add(a:i32,b:i32=5,c:i32)->i32{return a+b+c}'
        use = (header+'import options as opt\nexport fn run(n:i32)->i32{'
               'store64(3,0x8123456789abcdefu64);'
               'if load64(3)!=i64(0x8123456789abcdefu64){return 1};'
               'return opt.add(n,5,37)}')
        provider.write_text(settings)
        caller.write_text(use)
        invoke('--cache',contract_cache,out,caller)
        assert answer('0').strip()==b'42'
        provider.write_text(settings.replace('b:i32','*,b:i32'))
        assert b'named argument' in invoke('--cache',contract_cache,out,caller,success=False)
        caller.write_text(use.replace('n,5,37','n,c=37'))
        invoke('--cache',contract_cache,out,caller)
        assert answer('0').strip()==b'42'
        settings = (header+'comptime fn square(n:i32)->i32{return n*n}\n'
                    'enum Factor{Missing,Value(i32)}\n'
                    'comptime fn weight(n:Factor)->(i32,i32){'
                    'return match n{Missing=>(1/0,0),Value(x)=>(x,square(x))}}\n'
                    'export area32 fn split(p:(u8,i64),*,bias:i32=weight(Factor.Value(3)).1)->(i32,i32)'
                    '{return i32(p.0)+bias,wrap32(p.1)}')
        provider.write_text(settings)
        caller.write_text(header+'import options as opt\nexport fn run(n:i32)->i32{'
                          'store64(5,0x123456780000001fu64);'
                          'let p=opt.split((2,i64(load32(5))));let a,b=p;return (n,a,b).1+b}')
        invoke('--cache',contract_cache,out,caller)
        assert answer('0').strip()==b'42'
        provider.write_text(settings.replace('n*n','n+n'))
        invoke('--cache',contract_cache,out,caller)
        assert answer('0').strip()==b'39'
        # Compile-time exports carry their provider's dependencies. A
        # private helper edit must invalidate an already cached caller.
        settings = (header+'export comptime fn f(x:i32,*,d:i32=2)->[2]i32{return [plus(x),d]}\n'
                    'comptime fn plus(x:i32)->i32{return x+K}\nconst K=1')
        use = (header+'import options as opt\nconst K=99\nconst V=opt.f(39)\n'
               'export fn run(n:i32)->i32{let a=opt.f(39);let b:[2]i64=a;return i32(b[n])+V[1]}')
        provider.write_text(settings)
        caller.write_text(use)
        args = ('--cache',contract_cache,out,caller)
        invoke(*args)
        assert answer('0').strip()==b'42'
        assert b'up to date' in invoke(*args)
        provider.write_text(settings.replace('x+K','x+K+1'))
        invoke(*args)
        assert answer('0').strip()==b'43'
        caller.write_text(use.replace('opt.f(39)','opt.plus(39)'))
        invoke(*args,success=False)
        provider.write_text(header+'export comptime fn f(n:i32)->i32{return 42/n}')
        caller.write_text(header+'import options as opt\nconst K=opt.f(0)\nexport fn run(n:i32)->i32{return K}')
        err = json.loads(invoke('--diagnostics=json',*args,success=False))
        assert (err['code'],err['line'],err['column'],err['dependencies'])==('TW0004',4,9,['K','opt.f']),err
        provider.write_text(header+'struct Hidden{x:i32}\nexport comptime fn f(x:Hidden)->i32{return x.x}')
        assert b'TW0051' in invoke(*args,success=False)
        provider.write_text(header+'export struct Id{x:i32}\nexport comptime fn value(p:Id)->i32{return p.x}')
        caller.write_text(header+'import options as opt\nexport fn run(n:i32)->i32{return opt.value(opt.Id{x:42})}')
        invoke(*args)
        assert answer('0').strip()==b'42'
        caller.write_text(header+'import options as opt\nfn opt.Id.foo(p:opt.Id)->i32{return p.x}\n'
                          'export fn run(n:i32)->i32{let p=opt.Id{x:n};return p.foo()}')
        assert b'TW0010' in invoke(*args,success=False)
        (root/'geometry').mkdir()
        point = root/'geometry/point.tw'
        main = root/'main.tw'
        other = root/'other.tw'
        source = ('edition 0.9\nframes area32 auto\n'
                  'export const Bias=2\nexport struct Point{x:i32,y:i32}\n'
                  'fn hidden(n:i32)->i32{return n}\n'
                  'export area32 fn Point.sum(p:Point)->i32{return p.x+p.y}\n'
                  'export area32 fn add(p:Point,k:i32=Bias)->i32{return p.x+p.y+k}\n')
        entry = ('edition 0.9\nframes area32 auto\nimport geometry.point as vec\n'
                 '// import imaginary.module\nexport fn run(n:i32)->i32 {\n'
                 'let p:vec.Point=vec.Point{x:n,y:1}\n'
                 'return vec.add(p)+p.sum()-vec.Point.sum(p)+vec.Bias\n}\n')
        point.write_bytes(source.encode())
        main.write_bytes(entry.encode())
        invoke(out,main)
        clean = out.read_bytes()
        assert answer('40')==b'45\n'
        args = ['--cache',cache,out,main]
        invoke(*args)
        assert out.read_bytes()==clean
        assert b'up to date' in invoke(*args)
        header, = cache.glob('*.thi')
        saved = header.read_bytes()
        assert b'hidden' not in saved and b'Point' in saved and b'add' in saved
        # A cache hit consumes the existing record without replacing it.
        os.utime(header,(1000000000,1000000000))
        stamp = header.stat().st_mtime_ns
        assert b'up to date' in invoke(*args)
        assert header.stat().st_mtime_ns==stamp
        for damaged in (saved[:13], bytes([saved[0]^1])+saved[1:]):
            header.write_bytes(damaged)
            invoke(*args)
            assert header.read_bytes()==saved and answer('40')==b'45\n'
        point.write_bytes(source.replace('p.y+k','p.y+k+1').encode())
        report = invoke(*args)
        assert b'compile geometry.point' in report and b'compile MAIN' not in report, report
        assert answer('40')==b'46\n'
        point.write_bytes(source.replace('Bias=2','Bias=4').encode())
        assert b'compile MAIN' in invoke(*args)
        assert answer('40')==b'49\n'
        assert b'up to date' in invoke(*args)
        other.write_text('edition 0.9\nframes area32 auto\nimport geometry.point as g\n'
                         'export area32 fn forward(p:g.Point)->i32{return g.add(p)}\n')
        main.write_text(entry.replace('import geometry','import other\nimport geometry')
                        .replace('vec.add(p)','other.forward(p)'))
        invoke(*args)
        assert answer('40')==b'49\n'
        assert b'up to date' in invoke(*args)
        main.write_text('edition 0.9\nimport other\nexport fn run(n:i32)->i32{return other.forward(n)}')
        err = json.loads(invoke('--diagnostics=json',*args,success=False))
        assert 'requires import geometry.point' in err['message'],err
        main.write_text('edition 0.9\nimport other\nexport fn run(n:i32)->i32{return other.Answer}')
        other.write_text('edition 0.9\nexport const Answer=42\n')
        invoke(*args)
        assert answer('0')==b'42\n'
        other.write_text('edition 0.9\nexport const Answer=42\nconst broken=\n')
        err = invoke(*args,success=False)
        assert b'other.tw' in err and b'TWI9' not in err,err
        assert answer('0')==b'42\n'
        # A consumer must never re-evaluate private provider expressions.
        provider = ('edition 0.9\nframes area32 auto\n'
                    'const Hidden=20\nexport struct Point{x:i32,y:i32}\n'
                    'const Origin:Point=Point{x:Hidden,y:2}\n'
                    'const Wide=0x100000001i64\n'
                    'export const Answer=Origin\n'
                    'export const Bias:i32 = Hidden+1\n'
                    'export area32 fn add(p:Point=Origin,k:i64=Wide,x:i32=Hidden)->i32'
                    '{return p.x+i32(k>>>32)+x}\n')
        client = ('edition 0.9\nframes area32 auto\nimport other as o\n'
                  'const Hidden=100\nconst Wide=0i64\n'
                  'export fn run(n:i32)->i32{return o.add()+o.Answer.x+o.Bias}\n')
        other.write_text(provider)
        main.write_text(client)
        invoke(out,main)
        assert answer('0')==b'82\n'
        invoke(*args)
        assert answer('0')==b'82\n'
        assert b'up to date' in invoke(*args)
        other.write_text(provider.replace('Hidden=20','Hidden=21'))
        assert b'compile MAIN' in invoke(*args)
        assert answer('0')==b'86\n'
        other.write_text(provider.replace('Hidden=20','Hidden=7*3'))
        assert b'compile MAIN' not in invoke(*args)
        assert answer('0')==b'86\n'
        main.write_text(client.replace('o.Bias','o.Hidden'))
        invoke(*args,success=False)
        other.write_text('edition 0.9\nframes area32 auto\nconst Hidden=20\n'
                         'export enum Choice{Empty,Pair([2]i32)}\n'
                         'const Secret=Choice.Pair([Hidden,2])\n'
                         'export const Answer=[Hidden,Hidden]\n'
                         'export area32 fn add(p:Choice=Secret)->i32 {\n'
                         'return match p { Empty=>0,Pair(v)=>v[0]+v[1] }\n}\n')
        main.write_text(client.replace('o.Answer.x+o.Bias','o.Answer[0]'))
        invoke(*args)
        assert answer('0')==b'42\n'
        bounds = ('edition 0.9\nframes area32 auto\nconst Size=2\n'
                  'export struct Pair{values:[Size]i32}\n'
                  'export area32 fn add(p:Pair,a:[Size]i32)->i32'
                  '{return p.values[0]+a[1]}\n')
        other.write_text(bounds)
        main.write_text('edition 0.9\nframes area32 auto\nimport other as o\n'
                        'const Size=3\nexport fn run(n:i32)->i32'
                        '{return o.add(o.Pair{values:[40,0]},[7,2])}')
        invoke(*args)
        assert answer('0')==b'42\n'
        other.write_text(bounds.replace('Size=2','Size=3'))
        invoke(*args,success=False)
        assert answer('0')==b'42\n'
        forward = ('edition 0.9\nframes area32 auto\n'
                   'export struct Box{item:Pair}\n'
                   'export const Bias=Extra+1\n'
                   'export struct Pair{values:[Size]i32}\n'
                   'const Extra=Size\nconst Size=2\n'
                   'export area32 fn total(b:Box,k:i32=Bias)->i32'
                   '{return b.item.values[1]+k}\n')
        other.write_text(forward)
        main.write_text('edition 0.9\nframes area32 auto\nimport other as o\n'
                        'export fn run(n:i32)->i32{\n'
                        'let b=o.Box{item:o.Pair{values:[0,39]}}\nreturn o.total(b)\n}')
        invoke(out,main)
        assert answer('0')==b'42\n'
        invoke(*args)
        assert answer('0')==b'42\n'
        other.write_text(forward.replace('total(b:Box,k:i32=Bias)', 'total( b : Box, k : i32 = Bias )'))
        assert b'compile MAIN' not in invoke(*args)
        assert answer('0')==b'42\n'
        other.write_text(forward.replace('const Size=2','const Size=Extra'))
        err = json.loads(invoke('--diagnostics=json',*args,success=False))
        assert 'cyclic' in err['message'] and err['file']==str(other),err
        other.write_text('edition 0.9\nframes area32 auto\nexport enum Oops{Missing,Other}\n'
                         'export area32 fn take(p:Result(?i32,Oops))->i32 {\n'
                         'let a:?i32=match p {Ok(v)=>v, Err(_)=>None}\n'
                         'return match a {Some(v)=>v,None=>0}\n}')
        main.write_text('edition 0.9\nframes area32 auto\nimport other as o\n'
                        'export fn run(n:i32)->i32 {\nlet y:?i32=Some(42)\n'
                        'let arg:Result(?i32,o.Oops)=Ok(y)\nreturn o.take(arg)\n}')
        invoke(*args)
        assert answer('0')==b'42\n'
        assert b'up to date' in invoke(*args)
        other.write_text('edition 0.9\nexport struct Point{x:i32,y:i32}\n')
        bad = entry.replace('import geometry','import other\nimport geometry')
        main.write_text(bad.replace('let p:vec.Point=vec.Point','let p=other.Point'))
        err = json.loads(invoke('--diagnostics=json',*args,success=False))
        assert err.get('file')==str(main) and 'other.Point' in err['message'],err
        main.write_text(entry.replace('vec.add(p)','vec.hidden(n)'))
        invoke(*args,success=False)
        main.write_text('edition 0.9\nimport other\nexport fn run(n:i32)->i32{return n}')
        other.write_text('edition 0.9\nimport loop\nexport fn ok()->i32{return 1}')
        (root/'loop.tw').write_text('edition 0.9\nimport other\nexport fn ok()->i32{return 1}')
        err = json.loads(invoke('--diagnostics=json',*args,success=False))
        assert 'other -> loop -> other' in err['message'],err
        main.write_text('edition 0.9\nimport missing\nexport fn run(n:i32)->i32{return n}')
        err = json.loads(invoke('--diagnostics=json',out,main,success=False))
        assert err['file'].endswith('missing.tw'),err
        main.write_bytes(entry.encode())
        invoke(*args)
        assert answer('40')==b'49\n'
        # Keep the alias and receiver spelling fixed while changing the
        # provider. Both providers declare their record after the method.
        for label,delta in (('one',2),('two',3)):
            (root/f'{label}.tw').write_bytes((
                'edition 0.9\nframes area32 auto\n'
                f'export area32 fn P.sum(p:P)->i32{{return p.x+{delta}}}\n'
                'export struct P{x:i32}\n').encode())
        for label,expected in (('one',b'42\n'),('two',b'43\n'),('one',b'42\n')):
            main.write_bytes(('edition 0.9\nframes area32 auto\n'
                              f'import {label} as m\n'
                              'export fn run(n:i32)->i32{\nlet p=m.P{x:n}\nreturn p.sum()}\n').encode())
            invoke(out,main)
            assert answer('40')==expected
            invoke('--cache',cache,out,main)
            assert answer('40')==expected
            assert b'up to date' in invoke('--cache',cache,out,main)
        # Same file and cache with different project defaults. An explicit
        # header pins its unit. No synthetic prefix may alter source spans.
        unmarked = b'export fn run(n:i32)->i32{let x=n return x}'
        main.write_bytes(unmarked)
        old = ('--edition=0.8','--cache',cache,out,main)
        new = ('--edition=0.9','--cache',cache,out,main)
        invoke(*old)
        assert answer('40')==b'40\n'
        err = json.loads(invoke('--diagnostics=json',*new,success=False))
        assert err['code']=='TW0045' and err['offset']==unmarked.index(b'return'),err
        assert b'up to date' in invoke(*old)
        invoke('--edition=0.7',out,main,success=False)
        main.write_bytes(b'edition 0.8\n'+unmarked)
        invoke(*new)
        assert answer('40')==b'40\n'
        other.write_bytes(b'export const Answer=42\n')
        main.write_bytes(b'import other as data\nexport fn run(n:i32)->i32{return data.Answer}')
        invoke(*new)
        assert answer('40')==b'42\n'
        assert b'up to date' in invoke(*new)
        invoke(*old,success=False)
        assert b'up to date' in invoke(*new)
        assert answer('40')==b'42\n'
        for file in ('layout','fixed','stdio','blocks'):
            (root/'libwat').mkdir(exist_ok=True)
            shutil.copyfile(kit/f'src/libwat/{file}.tw',root/f'libwat/{file}.tw')
        check_library_project(invoke,answer,main,other,out,cache,env)

        def exercise(program):
            main.write_bytes(('edition 0.9\n'+program).encode())
            invoke(out,main)
            assert answer('40')==b'42\n'
            invoke('--cache',cache,out,main)
            invoke('--cache',cache,out,main)
            assert answer('40')==b'42\n'

        exercise("""frames area32 auto
import libwat.layout as layout
export fn run(n:i32)->i32 {
    let end = layout.allocationEnd(3,17,2,8,42)
    let a0 = layout.allocationEnd(4294967295,1,1,2,4294967295)
    let x0 = match a0 { Some(v)=>1, None=>0 }
    let a1 = layout.allocationEnd(0,2147483648,2,1,4294967295)
    let x1 = match a1 { Some(v)=>1, None=>0 }
    let a2 = layout.allocationEnd(4294967294,2,1,1,4294967295)
    let x2 = match a2 { Some(v)=>1, None=>0 }
    let a3 = layout.allocationEnd(3,17,2,8,41)
    let x3 = match a3 { Some(v)=>1, None=>0 }
    let a4 = layout.allocationEnd(0,1,1,3,42)
    let x4 = match a4 { Some(v)=>1, None=>0 }
    if (x0+x1+x2+x3+x4)!=0 { return 0 }
    return match end { Some(v)=>i32(v), None=>0 }
}
""")
        exercise("""frames area32 auto
fn noop() {}
export fn run(n:i32)->i32 {
    noop()
    let v=match E.B(4294967296) { A=>0, B(x)=>x }
    let w=match E.B(4294967296) { B(y)=>y, A=>0 }
    let xs=[[0,1],[2,3u8]]
    return Answer+i32(v>>>32)+i32(w>>>32)+sizeof(xs)-4
}
const Answer=Later+ // continue
 2
enum E{A,B(u64)}
const Later=38
""")
        other.write_bytes(b'edition 0.9\nexport const Values=[4294967296,1u64]\n')
        exercise("""frames area32 auto
import other as data
enum E{A,B}
const Left=[0,1u8]
const Right=[1u8,0]
export fn run(n:i32)->i32 {
    let a=Left
    let b=Right
    let c=data.Values
    let x=match E.A {A=>[4294967296],B=>[1u64]}
    let y=match E.A {B=>[1u64],A=>[4294967296]}
    if (sizeof(a)!=2) | (sizeof(b)!=2) | (sizeof(c)!=16) {return 0}
    if (sizeof(x)!=8) | (sizeof(y)!=8) | (i32(c[0]>>>32)!=1) {return 0}
    return n+i32(x[0]>>>32)+i32(y[0]>>>32)
}
""")
        # Keep all four divide/remainder variants live, with nonzero
        # high halves and outer operands suspended across each operation.
        exercise('''frames area32 auto
fn calc(x:i64,y:i64)->i64 {return 3+(x/y)*y+x%y}
export fn run(n:i32)->i32 {
    let min=-9223372036854775808i64
    let neg=i64(n)-41
    let a=0xffffffffffffffffu64
    let b=0x100000001u64
    if min%neg!=0 || min/1!=min || min%1!=0 {return 1}
    if (min+1)/neg!=9223372036854775807i64 {return 2}
    if calc(min,3)!=min+3 || calc(min,-3)!=min+3 {return 3}
    if (a/b!=4294967295u64) || (a%b!=0) {return 4}
    if a/(b+1)!=4294967294u64 || a%(b+1)!=3 {return 5}
    if (min+1)%(-3)!=-1 || (min+1)/3!=-3074457345618258602i64 {return 6}
    if a/0x8000000000000000u64!=1 || a%0x8000000000000000u64!=a>>>1 {return 7}
    if (b*b)!=0x200000001u64 {return 8}
    return n+2
}
''')
        for expression in ('a/b','a%b','u64(a)/u64(b)','u64(a)%u64(b)','a/(b-1)'):
            main.write_text('edition 0.9\nexport fn run(n:i32)->i32{\n'
                            'let a=-9223372036854775808i64\nlet b=i64(n)\n'
                            f'return wrap32({expression})\n}}')
            invoke(out,main)
            fault = subprocess.run([out,'0'],env=env,capture_output=True,timeout=10)
            assert fault.returncode==70 and not fault.stdout, (expression,fault)
        for bits in (8,16,32,64):
            for sign in ('i','u'):
                high = (1 << (bits-(sign=='i')))-1
                exercise(f"""frames area32 auto
export fn run(n:i32)->i32 {{
    let upper:{sign}{bits}={high}
    let lower:{sign}{bits}={-high-1 if sign=='i' else 0}
    let x,bad = overflowingAdd(upper,1)
    if !bad | (x!=lower) {{ return 0 }}
    let y,under = overflowingSub(lower,1)
    if !under | (y!=upper) {{ return 0 }}
    let p,large = overflowingMul(upper,2)
    if !large | (p!=upper*2) {{ return 0 }}
    if saturatingAdd(upper,1)!=upper {{ return 0 }}
    if saturatingSub(lower,1)!=lower {{ return 0 }}
    if saturatingMul(upper,2)!=upper {{ return 0 }}
    let value = checkedSub(upper,1)
    let sum = checkedAdd(upper,1)
    let prod = checkedMul(upper,2)
    let a = match sum {{ Some(v)=>1, None=>0 }}
    let b = match prod {{ Some(v)=>1, None=>0 }}
    if (a+b)!=0 {{ return 0 }}
    return match value {{ Some(v)=>n+2, None=>0 }}
}}
""")
        exercise("""frames area32 auto
fn next(x:i32)->i32 {
    store32(0,load32(0)*10+x)
    return x
}
fn scale(n:i32)->?i32 {
    let v=try checkedAdd(n,2)
    return checkedMul(v,1)
}
export fn run(n:i32)->i32 {
    let count=checkedAdd(next(1),next(2))
    if load32(0)!=12 {return 0}
    let wide,flag=overflowingMul(4294967295u32,2i32)
    if flag | (i32(wide>>>32)!=1) {return 0}
    if saturatingAdd(255u8,1i8)!=256i16 {return 0}
    let bad=scale(2147483647)
    let fail=match bad {Some(v)=>1,None=>0}
    if fail!=0 {return 0}
    let nested=match ((checkedAdd(n,2))) {Some(v)=>v,None=>0}
    if nested!=n+2 {return 0}
    return match (scale(n)) {Some(v)=>v,None=>0}
}
""")
        exercise("""import libwat.fixed as fx
export fn run(n:i32)->i32 {
    return fx.mulsh(n,3,2)+fx.divsh(3,2,3)
}
""")
    print('Manifest-free TWBox echo, qualified modules, cache edits and graph errors verified')


def check_text_apps(kit,tool,out,env):
    check_project(kit,tool,out,env)
    def build(*specs):
        subprocess.run([tool,'--make',out,*specs],cwd=kit,env=env,check=True,timeout=20)

    build('MAIN=examples/scoped.tw')
    for n,expected in [(0,30),(41,42)]:
        assert subprocess.check_output([out,str(n)],env=env,timeout=5)==f'{expected}\n'.encode()
    build('MAIN=examples/text.tw')
    for n,expected in [(0,9),(1,18)]:
        assert subprocess.check_output([out,str(n)],env=env,timeout=5)==f'{expected}\n'.encode()
    for edition in ('0.8','0.9'):
        build('MAIN=bytes'+edition+'.tw')
        assert subprocess.check_output([out,'98'],env=env,timeout=5)==b'2\n'
        build('WATIO=src/libwat/stdio.tw','MAIN=echo'+edition+'.tw')
        assert subprocess.check_output([out,'alpha','two words'],env=env,timeout=5)==b'alpha two words\n'
    build('WATIO=src/libwat/stdio.tw','MAIN=wc.tw')
    payload = b'a'*65535 + '\U0001f680\u4e16\u754c'.encode()
    for flag,expected in [('-m',65538),('-c',len(payload))]:
        result = subprocess.run([out,flag],input=payload,env=env,capture_output=True,timeout=10)
        assert result.returncode==0 and result.stdout==f'{expected}\n'.encode(), result
    bad = subprocess.run([out,'-m'],input=b'\xed\xa0\x80',env=env,capture_output=True,timeout=10)
    assert bad.returncode==1 and not bad.stdout and bad.stderr, bad
    # A correctly typed declaration still cannot bind a private function.
    client = out.parent/'private-import.tw'
    client.write_text('frames area32 namespace text '
        'import "WATIO" "utf8.valid" fn text.valid(value:i32,width:i32)->i32 '
        'export fn run(n:i32)->i32{return text.valid(n,1)}')
    previous = out.read_bytes()
    result = subprocess.run([tool,'--make',out,'WATIO=src/libwat/stdio.tw',f'MAIN={client}'],
                            cwd=kit,env=env,capture_output=True,timeout=20)
    assert result.returncode==72 and b'utf8.valid' in result.stderr, result
    assert out.read_bytes()==previous
    print('Native scoped cleanup, UTF-8 literals, linked wc and private visibility verified')


def check_twmake(folder,cases,exe,wd, *, language_only=False):
    kit = folder/'kit'
    env = {'PATH':'/nonexistent'}
    tool, out = wd/'twmake', wd/'local app'
    for dest in [tool,wd/'duplicate']:
        subprocess.run(['/bin/sh','tools/rebuild-linux.sh',exe,dest,'--twmake'],
                       check=True,cwd=kit,env=env,timeout=30)
        assert dest.read_bytes() == tool.read_bytes()

    def build(*specs,success=True):
        previous = out.read_bytes() if out.exists() else None
        p = subprocess.run([tool,'--make',out,*specs],cwd=kit,
                           capture_output=True,env=env,timeout=30)
        assert (p.returncode==0)==success and not p.stdout, (specs,p)
        if not success:
            assert out.read_bytes()==previous

    def answer(n,value):
        assert subprocess.check_output([out,str(n)],env=env,timeout=5)==f'{value}\n'.encode()

    recovery = next(i for i,case in enumerate(cases) if case['name']=='recover-values')
    build(f'MAIN={folder}/{recovery}.tw')
    answer(0,7)
    answer(5,17)
    loop = next(i for i,case in enumerate(cases) if case['name']=='loop-recovery')
    build(f'MAIN={folder}/{loop}.tw')
    answer(0,10)
    answer(2,3)
    answer(5,8)
    build('MAIN=examples/iteration.tw')
    answer(0,19)
    answer(3,29)
    build('MAIN=examples/edition09.tw')
    for n in (0, 1, 2):
        answer(n, 88 if n < 2 else n)
    build('MAIN=examples/inferred.tw')
    for n in [-20, 0, 100]:
        answer(n, 42+2*n)
    build('MAIN=examples/labels.tw')
    for n in [-20, 0, 20]:
        answer(n, 2*(n+1))
    build('MAIN=examples/unpack.tw')
    for n in [-20, 0, 20]:
        answer(n, 11*n+20)
    # Reverse arm order to exercise the depth permutation, with both
    # relative code targets and direct constant data in the same body.
    dispatch = wd/'dispatch.tw'
    names = [f'V{i}' for i in range(130)]
    arms = ','.join(f'V{i}=>n+{i}' for i in reversed(range(len(names))))
    literals = ','.join(f'V{i}=>{i*3-10}' for i in reversed(range(len(names))))
    dispatch.write_text('frames auto enum E{'+','.join(names)+'} '
        'fn value(x:E,n:i32)->i32{let a=match x{'+arms+'} '
        'let b=match x{'+literals+'} return a+b} '
        'export fn run(n:i32)->i32{let xs=[E.V0,E.V64,E.V129] return value(xs[n],n)}')
    build(f'MAIN={dispatch}')
    for n,tag in enumerate((0,64,129)):
        answer(n,n+4*tag-10)
    check_text_apps(kit,tool,out,env)
    cleanup = wd/'scoped.tw'
    for mode in ['auto','area32','area32 auto']:
        cleanup.write_text('frames '+mode+'''
            fn mark(n:i32)->void {store32(0,n)}
            fn read(n:i32)->?i32 {if n{return Some(n)} return None}
            fn add(a:i32,b:i32)->i32{return a+b}
            fn work(n:i32)->?i32 {
                defer {let y=n+5 mark(y)}
                return Some(add(2,try read(n)*3)+try read(n))
            }
            export fn run(n:i32)->i32 {
                match work(n){None=>load32(0),Some(x)=>x+load32(0)}
            }''')
        build(f'MAIN={cleanup}')
        answer(0,5)
        answer(2,17)
    cleanup.write_text('''fn mark(n:i32)->void{store32(0,load32(0)*10+n)}
fn work(n:i32)->i32{
    defer {defer mark(9) mark(8)}
    if n==0 {return 1}
    defer mark(7)
    while n>0 {defer mark(3) if n==1 {return 2} break}
    return 3
}
export fn run(n:i32)->i32{store32(0,0) let y=work(n) return 10000*y+load32(0)}''')
    build(f'MAIN={cleanup}')
    for n,expected in enumerate([10089,23789,33789]):
        answer(n,expected)
    helper = wd/'helper.tw'
    for prefix,form in [('', ''), ('frames area32 ', 'area32 ')]:
        helper.write_text(prefix+'export '+form+'fn consume(x:i32)->void {if x {return}}')
        cleanup.write_text(prefix+'import "HELP" "consume" fn consume(x:i32)->void '
                           'export fn run(n:i32)->i32{consume(n) return n+2}')
        build(f'HELP={helper}',f'MAIN={cleanup}')
        answer(40,42)
        helper.write_text(prefix+'export '+form+'fn consume(x:i32)->i32 {return x}')
        build(f'HELP={helper}',f'MAIN={cleanup}',success=False)
    build('MAIN=examples/cleanup.tw')
    answer(0,4221)
    answer(1,231)
    build('WATIO=src/libwat/stdio.tw','MAIN=cat.tw')
    payload = bytes(range(256))*300
    (wd/'data').write_bytes(payload)
    for args, status in [(['data'],0), (['missing','data'],1)]:
        proc = subprocess.run([out,*args],cwd=wd,env=env,capture_output=True,timeout=10)
        assert proc.returncode==status and proc.stdout==payload, (proc.returncode,proc.stderr,len(proc.stdout))
        assert proc.stderr==(b'twbox: missing: input error\n' if status else b''), proc.stderr
    build('MAIN=examples/enums.tw')
    for n,value in enumerate((42,-2,0)):
        answer(n,value)
    choice = 'frames area32 enum Choice { Empty, Value(i32) } '
    main, lib = wd/'enum-main.tw', wd/'enum-data.tw'
    (wd/'enum-cache').mkdir()
    specs = ('--cache',wd/'enum-cache',f'DATA={lib}',f'MAIN={main}')
    main.write_text(choice+'import "DATA" "pick" fn pick(x:Choice)->Choice '
                    'export fn run(n:i32)->i32 { match pick(Choice.Value(n)) { Empty=>0, Value(x)=>x } }')
    lib.write_text(choice+'export area32 fn pick(x:Choice)->Choice { return x }')
    for _ in range(2):
        subprocess.run([tool,'--make',*specs[:2],out,*specs[2:]],cwd=kit,env=env,check=True,timeout=15)
        answer(42,42)
    previous = out.read_bytes()
    lib.write_text(lib.read_text().replace('Empty, Value(i32)','Value(i32), Empty'))
    bad = subprocess.run([tool,'--make',*specs[:2],out,*specs[2:]],cwd=kit,env=env,capture_output=True,timeout=15)
    assert bad.returncode==72 and out.read_bytes()==previous, bad
    check_link_diagnostics(kit,tool,out,wd,env)
    if language_only:
        print('Native TWMAKE ran inferred arrays, records, reordered calls and result lists')
        return

    tool = check_native_kit(kit,exe,tool,wd,env)
    check_incremental(kit,tool,wd,env)
    check_stream_graph(folder,tool,wd,env,"elf")

    box = folder/'box'
    spec = f"MAIN={box/'twbox.tw'}"
    build(spec)
    assert out.read_bytes()==(box/'twbox').read_bytes()
    data = bytes(range(256))*33
    assert subprocess.check_output([out,'cat'],input=data,env=env,timeout=5)==data
    cache = wd/'stream cache'
    cache.mkdir()
    for _ in range(2):
        subprocess.run([tool,'--make','--cache',cache,out,spec],cwd=kit,env=env,
                       check=True,timeout=15)
        assert out.read_bytes()==(box/'twbox').read_bytes()
    bad = wd/'bad stream.tw'
    bad.write_text('frames area32 auto import "platform" "readFile" fn f(n:i32)->i32 '
                   'export fn run(n:i32)->i32{return n}')
    build(f'MAIN={bad}',success=False)
    parts = 'PARTS=examples/abi/parts.tw'
    main = 'MAIN=examples/abi/combine.tw'
    build(parts,main)
    compat = wd/'compat'
    subprocess.run(['/bin/sh','tools/twmake.sh',tool,compat,parts,main],cwd=kit,
                   env=env,check=True,timeout=10)
    assert compat.read_bytes()==out.read_bytes()
    assert out.read_bytes()==(folder/'app').read_bytes()
    answer(40,42)
    build('geometry=examples/abi/geometry.tw','MAIN=examples/abi/client.tw')
    answer(5,2442)
    wide = next(i for i,c in enumerate(cases) if c['name']=='wide')
    build(f"ROOT={folder/f'{wide}.tw'}")
    answer(1,10000)
    build(f"ROOT={folder/'trap.tw'}")
    assert out.read_bytes()==(folder/'trap').read_bytes()
    assert subprocess.run([out,'2'],env=env).returncode==70

    lib, client = wd/'lib.tw', wd/'caller file.tw'
    def pair(a,b,success=True):
        lib.write_text(a)
        client.write_text(b)
        build(f'LIB={lib}',f'MAIN={client}',success=success)

    pair('frames 32 area32 import "MAIN" "again" fn again(n:i32)->i32 '
         'export area32 fn bounce(n:i32)->i32 { return again(n)+1 }',
         'frames 32 area32 import "LIB" "bounce" fn bounce(n:i32)->i32 '
         'export area32 fn again(n:i32)->i32 { return n+1 } '
         'export fn run(n:i32)->i32 { return bounce(n) }')
    answer(40,42)
    pair('memory 1 3 export fn f(a:i32,b:i32)->i32 { return a+b+memgrow(1) }',
         'import "LIB" "f" fn f(x:i32,y:i32)->i32 '
         'export fn run(n:i32)->i32 { return f(n,1) }')
    answer(40,42)
    # Same physical arity, incompatible nominal type, field or calling form.
    provider = 'frames area32 struct Point { x:i32 } export area32 fn f(p:Point)->i32 { return p.x }'
    caller = ('frames area32 struct Point { x:i32 } import "LIB" "f" fn f(p:Point)->i32 '
              'export fn run(n:i32)->i32 { return f(Point { x:n }) }')
    pair(provider,caller)
    answer(42,42)
    pair(provider.replace('Point','Other'),caller,False)
    pair(provider.replace('x:i32','y:i32').replace('p.x','p.y'),caller,False)
    pair('export fn f(a:i32,b:i32)->i32 { return a+b }',caller,False)
    pair('frames area32 export area32 fn f()->(i32,i32) { return 1,2 }',
         'frames area32 import "LIB" "f" fn f()->(i32,[1]i32) '
         'export fn run(n:i32)->i32 { let a,b=f() return a+b[0] }',False)
    build(parts,parts,main,success=False)
    build(main,success=False)
    build(parts,success=False)
    build(main,parts,success=False)
    build(parts,main,'X=missing.tw',success=False)
    build(parts,main,'X='+str(out),success=False)
    for data in [b'', b'\n', b'X\nbad', b'X\n'+subprocess.check_output([tool,lib])[:-1]]:
        old = out.read_bytes()
        p = subprocess.run([tool,'--link','-o',out],input=data,capture_output=True,env=env,timeout=5)
        assert p.returncode==72 and out.read_bytes()==old
    print('Native TWMAKE parity, typed calls, growth, traps and failed builds verified')


def check_app(app):
    for args, value in [([],2),(['40'],42),(['-4'],-2),(['2147483646'],-2147483648),
                        (['4294967295'],1),(['-2147483648'],-2147483646)]:
        assert subprocess.check_output([app,*args],env={}) == f'{value}\n'.encode()
    for args in [[''],['-'],['2x'],['1','2'],['4294967296'],['-2147483649']]:
        p = subprocess.run([app,*args],capture_output=True)
        assert p.returncode == 64 and not p.stdout


def verify(folder, *, language_only=False):
    import resource

    cases = json.loads((folder/'cases.json').read_text())
    with TemporaryDirectory() as tmp:
        wd = Path(tmp)
        exe = wd/'twc'
        exe.write_bytes((folder/'twc').read_bytes())
        exe.chmod(0o700)
        src, out = wd/'source file.tw', wd/'output file.wasm'

        def run(*args, **kw):
            return subprocess.run([exe, *args], cwd=wd, env={'PATH': '/nonexistent'},
                                  stderr=subprocess.PIPE, timeout=15, **kw)

        check_driver_diagnostics(exe,wd,{'PATH':'/nonexistent'},src)
        check_generations(folder, cases, exe, wd)
        if not language_only:
            app = wd/'app'
            app.write_bytes((folder/'app').read_bytes())
            app.chmod(0o700)
            check_app(app)
            with open('/dev/full','wb') as full:
                assert subprocess.run([app],stdout=full).returncode == 74
            trap = wd/'trap'
            trap.write_bytes((folder/'trap').read_bytes())
            trap.chmod(0o700)
            assert subprocess.check_output([trap,'1']) == b'42\n'
            fault = subprocess.run([trap,'2'],capture_output=True)
            assert fault.returncode == 70 and not fault.stdout
        check_twmake(folder,cases,exe,wd,language_only=language_only)
        good = 0
        previous = b'previous build'
        for i, case in enumerate(cases):
            src.write_bytes((folder/f'{i}.tw').read_bytes())
            out.write_bytes(previous)
            p = run(src, '-o', out, stdout=subprocess.PIPE)
            assert p.returncode == case['status'] and not p.stdout, (case, p)
            assert p.stderr == case.get('error', '').replace('SOURCE',str(src)).encode(), (case, p.stderr)
            if p.returncode:
                check_json(run, src, out, case)
                assert out.read_bytes() == previous
            else:
                expected = (folder/f'{i}.wasm').read_bytes()
                assert out.read_bytes() == expected, case
                (folder/f'{i}.native').write_bytes(out.read_bytes())
                pipe = run('--diagnostics=json',src, stdout=subprocess.PIPE)
                assert pipe.returncode == 0 and pipe.stdout == expected and not pipe.stderr, case
                good += 1
        invalid = [c for c in cases if c['name'].startswith('bad-')]
        assert good >= 17 and invalid and all(c['status'] for c in invalid)
        assert len(cases)-good == len(invalid)
        assert run().returncode == 64
        assert run('absent').returncode == 66
        assert run(wd).returncode == 66
        src.write_bytes((folder/'0.tw').read_bytes())
        assert run(src, '-o', src).returncode == 74
        assert src.read_bytes() == (folder/'0.tw').read_bytes()
        assert run(src, '-o', wd).returncode == 74
        assert run(src, '-o', wd/'absent'/'file').returncode == 74
        collision = Path(str(out)+'.twtmp')
        collision.write_bytes(b'occupied')
        assert run(src, '-o', out).returncode == 74
        assert collision.read_bytes() == b'occupied' and out.read_bytes() == previous
        collision.unlink()
        # Fail after part of the module has reached the output file.
        def limit_file():
            resource.setrlimit(resource.RLIMIT_FSIZE, (64, 64))
        assert run(src, '-o', out, preexec_fn=limit_file).returncode == 74
        assert not collision.exists() and out.read_bytes() == previous
        with open('/dev/full', 'wb') as full:
            assert run(src, stdout=full).returncode == 74
        with src.open('wb') as stream:
            stream.truncate(2**31)
        assert run(src, '-o', out).returncode == 65 and out.read_bytes() == previous
        print(f'{good} byte-identical modules, {len(cases)-good} matching diagnostics, file checks passed')


def relink(folder):
    # Use only the native compiler's outputs for the frontend and emitter.
    # Check each against the tracked bootstrap checkpoints before execution.
    subprocess.run(['node', '-e', r"""
        const fs = require('node:fs'), path = require('node:path');
        const {createHash} = require('node:crypto');
        const {units} = require('./compiler'), reference = require('./tests/checkpoint.json');
        const root = process.argv[1], read = name=>fs.readFileSync(path.join(root,name));
        const cases = JSON.parse(read('cases.json'));
        function artifact(id,key) {
            const i = cases.findIndex(c=>c.name===id);
            const wasm = read(i+'.native');
            if (createHash('sha256').update(wasm).digest('hex')!==reference[key])
                throw Error('Unexpected rebuilt artifact '+id);
            return wasm;
        }
        const modules = Object.fromEntries(Object.keys(units).map(id=>[id,artifact(id,id+'.WAS')]));
        const tools = ['x86_64','link64','driver64'].map(id=>artifact(id,id+'.wasm'));
        // Exercise native-produced INIT with explicit host settings. The
        // installed driver supplies the comparison via ordinary source.
        const source = read(cases.findIndex(c=>c.name==='settings-65536')+'.tw');
        const small = read(cases.findIndex(c=>c.name==='settings-512')+'.native');
        const bound = require('./compiler').compile(source,modules,1,undefined,undefined,
            {constants:{Size:512}});
        if (!bound.equals(small)) throw Error('Build constant disagrees with installed compiler');
        const image = require('./tools/compiler64')(modules,...tools);
        if (!image.equals(read('twc'))) throw Error('Native compiler rebuild differs');
        console.log('Identical relink from native-produced Wasm:', image.length, 'bytes');
    """, folder], cwd=ROOT, check=True)


def check_pe(folder):
    # No installed assembler, linker, compiler frontend or runtime required.
    node = shutil.which('node')
    env = dict(os.environ, PATH='')
    app = folder/'soma a\u00e7\u00e3o.exe'
    trap = folder/'trap.exe'
    for exe, plan in [(app, b'PARTS\nMAIN\n'), (trap, b'TRAP\n')]:
        image = subprocess.check_output([node, ROOT/'tools/link.js', 'emit.wasm', '--pe64'],
                                        cwd=folder, input=plan, env=env)
        pe, = struct.unpack_from('<I', image, 60)
        sections = pe + 24 + struct.unpack_from('<H', image, pe+20)[0]
        assert struct.unpack_from('<H', image, pe+6)[0] == 2
        flags = [struct.unpack_from('<I', image, sections+40*i+36)[0] for i in range(2)]
        assert flags == [0x40000040, 0x60000020]
        exe.write_bytes(image)
    if sys.platform == 'win32' and platform.machine().lower() in ('amd64', 'x86_64'):
        check_app(app)
        assert subprocess.check_output([trap, '1'], env=env) == b'42\n'
        fault = subprocess.run([trap, '2'], capture_output=True, env=env)
        assert fault.returncode == 70 and not fault.stdout
        methods = folder/'methods.exe'
        subprocess.run([node, 'tw.js', 'build', 'windows', 'examples/methods.tw', '-o', methods],
                       cwd=ROOT, env=env, check=True)
        assert subprocess.check_output([methods, '20'], env=env) == b'42\n'


def check_tw(folder, parent, shell, env, cases, *, language_only=False):
    kit = folder/'kit'
    exe = kit/'tw.exe'
    # Use only the third-generation compiler to produce the daily driver.
    subprocess.run([shell, '-NoProfile', '-File', kit/'tools/rebuild-windows.ps1',
                    parent, exe, '-Tw'], cwd=kit, env=env, timeout=60, check=True)
    wd = folder/'isolated'
    wd.mkdir()
    tw = wd/'tw.exe'
    shutil.copyfile(exe, tw)
    src = wd/'a\u00e7\u00e3o teste.tw'
    output = wd/'program.exe'

    def run(*args, status=0):
        p = subprocess.run([tw,*args], cwd=wd, capture_output=True, env=env, timeout=15)
        assert p.returncode == status, (args, p.returncode, p.stderr)
        if status:
            assert not p.stdout
        else:
            assert not p.stderr
        return p.stdout

    for i, case in enumerate(cases):
        src.write_bytes((folder/f'{i}.tw').read_bytes())
        data = run('compile', src, status=case['status'])
        if not case['status']:
            assert data == (folder/f'{i}.wasm').read_bytes(), case
        if case['name'] == 'recover-values':
            assert run('run', src, '0') == b'7\n'
            assert run('run', src, '5') == b'17\n'
        if case['name'] == 'wide':
            assert run('run', src, '1') == b'10000\n'
    for example,arg,result in [('iteration',0,19),('iteration',3,29),('edition09',0,88),('edition09',1,88),('edition09',2,2),('text',0,9),('text',1,18),('scoped',0,30),('scoped',41,42)]:
        src.write_bytes((kit/f'examples/{example}.tw').read_bytes())
        assert run('run',src,str(arg))==f'{result}\n'.encode()
    if language_only:
        print('Isolated Windows tw compiled the corpus and ran text and cleanup samples')
        return
    src.write_bytes((ROOT/'examples/borrow.tw').read_bytes())
    assert run('run', src, '1') == b'42\n'
    src.write_bytes((ROOT/'examples/fields.tw').read_bytes())
    assert run('run', src, '1') == b'42\n'
    src.write_bytes((ROOT/'examples/methods.tw').read_bytes())
    wasm = wd/'methods.wasm'
    run('compile', src, '-o', wasm)
    assert wasm.read_bytes() == run('compile', src)
    run('build', src, '-o', output)
    assert output.read_bytes() == (folder/'methods.exe').read_bytes()
    assert run('run', src, '20') == b'42\n'
    assert run('run', src) == b'2\n'
    assert set(wd.iterdir()) == {src, tw, wasm, output}
    src.write_bytes(b'export fn run(n:i32)->i32 { return n }\nexport fn later()->i32 { return 7 }')
    for arg, value in [('0',0), ('-17',-17), ('4294967295',-1), ('-2147483648',-2147483648)]:
        assert run('run', src, arg) == f'{value}\n'.encode()
    for bad in ('', '-', 'x', '1z', '4294967296', '-2147483649'):
        run('run', src, bad, status=64)
    run('run', src, '1', '2', status=64)
    run('build', src, status=64)
    run('other', src, status=64)
    run('run', folder/'trap.tw', '2', status=70)
    assert run('run', folder/'trap.tw', '1') == b'42\n'
    old = output.read_bytes()
    for invalid in (b'export fn different(n:i32)->i32 { return n }',
                    b'export fn run()->i32 { return 1 }',
                    b'import "X" "f" fn f(n:i32)->i32 export fn run(n:i32)->i32 { return f(n) }'):
        src.write_bytes(invalid)
        assert run('compile', src).startswith(b'\0asm')
        run('build', src, '-o', output, status=72)
        run('run', src, status=72)
        assert output.read_bytes() == old
    src.write_bytes(b'')
    run('build', src, '-o', output, status=18)
    assert output.read_bytes() == old


def check_windows_kit(folder, parent, tool, env):
    kit = folder/'kit'
    expected = {'twc': parent, 'tw': kit/'tw.exe', 'twmake': tool}
    plans = {'twc': 'twc-windows.units', 'tw': 'tw.units', 'twmake': 'twmake-windows.units'}
    # Only the preceding TWMAKE is invoked. No scripts, compiled modules
    # or tools in either source tree, and no executable search path.
    for generation in (1, 2):
        root = folder/f'native generation {generation}'
        shutil.copytree(kit/'compiler', root/'compiler')
        (root/'tools').mkdir()
        for name, plan in plans.items():
            path = Path('tools')/plan
            rows = (kit/path).read_bytes().splitlines()
            (root/path).write_bytes(b'\r\n'.join(rows) if generation == 1
                                    else b'\n'.join(rows)+b'\n')
            dest = root/(name+'.exe')
            subprocess.run([tool, '--kit', dest, path], cwd=root, env=env,
                           check=True, timeout=30)
            assert dest.read_bytes() == expected[name].read_bytes()
        tool = root/'twmake.exe'

    # A missing unit, malformed manifest or bad link cannot replace the
    # last compiler, the running builder, a source or the manifest itself.
    plan = root/'tools'/plans['twc']
    compiler = root/'twc.exe'
    bad = root/'bad.units'
    for data in (b'', b'broken', b'LEX=missing.tw', b'LEX=x\0y',
                 b'LEX=compiler/frontend/lexer.tw'):
        bad.write_bytes(data)
        result = subprocess.run([tool, '--kit', compiler, bad], cwd=root,
                                env=env, capture_output=True, timeout=15)
        assert result.returncode and compiler.read_bytes() == parent.read_bytes()
    for dest in [plan, root/'compiler/frontend/lexer.tw', tool]:
        saved = dest.read_bytes()
        result = subprocess.run([tool, '--kit', dest, plan], cwd=root,
                                env=env, capture_output=True, timeout=15)
        assert result.returncode == 64 and dest.read_bytes() == saved
    return tool


def check_windows_make(folder, parent, shell, env):
    kit = folder/'kit'
    wd = folder/'build a\u00e7\u00e3o'
    wd.mkdir()
    tool = wd/'twmake.exe'
    subprocess.run([shell, '-NoProfile', '-File', kit/'tools/rebuild-windows.ps1',
                    parent, tool, '-TwMake'], cwd=kit, env=env, timeout=60, check=True)
    tool = check_windows_kit(folder, parent, tool, env)
    check_stream_graph(folder,tool,wd,env,"pe")
    # This check also runs without the optional binutils reference suite.
    joined = wd/'twbox.tw'
    subprocess.run([shell, '-NoProfile', '-File', ROOT/'tools/join-twbox.ps1', joined],
                   cwd=wd, env=env, timeout=15, check=True)
    box = wd/'box.exe'
    subprocess.run([kit/'tw.exe', 'build', joined, '-o', box], cwd=wd, env=env,
                   timeout=15, check=True)
    expected = box.read_bytes()
    subprocess.run([tool, box, f'MAIN={joined}'], cwd=wd, env=env, timeout=15, check=True)
    assert box.read_bytes() == expected
    assert subprocess.check_output([box,'echo','hello'], env=env, timeout=5) == b'hello\n'
    app = wd/'sum.exe'
    subprocess.run([tool, app, 'PARTS=examples/abi/parts.tw', 'MAIN=examples/abi/combine.tw'],
                   cwd=kit, env=env, timeout=15, check=True)
    assert app.read_bytes() == (folder/'soma a\u00e7\u00e3o.exe').read_bytes()
    # Cross multiple read and workspace growth boundaries. An occupied
    # staging path or a hard link to a source must survive publication.
    src = wd/'wide.tw'
    src.write_bytes(b' ' * 300000 + b'export fn run(n:i32)->i32 { return n+2 }')
    alias = wd/'alias.exe'
    try:
        os.link(src, alias)
    except OSError as exc:
        if exc.winerror not in (1, 5, 50):
            raise
        # Still test identity through distinct names in restricted environments.
        alias = wd/'..'/wd.name/src.name
    temp = wd/'sum.exe.twtmp'
    temp.write_bytes(b'occupied')
    for dest in [alias, app]:
        saved = dest.read_bytes()
        result = subprocess.run([tool, dest, f'MAIN={src}'], cwd=wd, env=env,
                                capture_output=True, timeout=15)
        assert result.returncode and dest.read_bytes() == saved
        assert temp.read_bytes() == b'occupied'
    temp.unlink()
    subprocess.run([tool, app, f'MAIN={src}'], cwd=wd, env=env, timeout=15, check=True)
    assert subprocess.check_output([app, '40'], env=env) == b'42\n'
    check_link_diagnostics(wd, tool, app, wd, env)
    check_incremental(wd, tool, wd, env)


def verify_windows(folder, *, language_only=False):
    """Use the Linux corpus, including its expected failures, with an empty PATH."""
    exe = folder/'twc.exe'
    subprocess.run([shutil.which('node'), 'tw.js', 'host', 'windows', '-o', exe],
                   cwd=ROOT, check=True, env=dict(os.environ, PATH=''))
    image = exe.read_bytes()
    pe, = struct.unpack_from('<I', image, 60)
    assert image[:2] == b'MZ' and image[pe:pe+6] == b'PE\0\0\x64\x86'
    assert struct.unpack_from('<H', image, pe+24)[0] == 0x20b
    cases = json.loads((folder/'cases.json').read_text())
    env = dict(os.environ, PATH='')

    def run(*args):
        return subprocess.run([exe, *args], cwd=folder, env=env, capture_output=True, timeout=20)

    src, out = folder/'fonte aÃƒÆ’Ã‚Â§ÃƒÆ’Ã‚Â£o.tw', folder/'saÃƒÆ’Ã‚Â­da final.wasm'
    previous = b'previous'
    for i, case in enumerate(cases):
        src.write_bytes((folder/f'{i}.tw').read_bytes())
        out.write_bytes(previous)
        proc = run(src, '-o', out)
        assert proc.returncode == case['status'] and not proc.stdout, (case, proc)
        assert proc.stderr == case.get('error', '').replace('SOURCE',str(src)).encode(), (case, proc.stderr)
        if proc.returncode:
            check_json(run, src, out, case)
            assert out.read_bytes() == previous
            continue
        expected = (folder/f'{i}.wasm').read_bytes()
        assert out.read_bytes() == expected, case
        pipe = run(src)
        assert pipe.returncode == 0 and pipe.stdout == expected and not pipe.stderr, case
        (folder/f'{i}.native').write_bytes(pipe.stdout)

    assert run().returncode == 64
    check_driver_diagnostics(exe,folder,env,src)
    assert run('absent').returncode == run(folder).returncode == 66
    original = (folder/'0.tw').read_bytes()
    src.write_bytes(original)
    assert run(src, '-o', src).returncode == 74 and src.read_bytes() == original
    alias = folder/'alias.tw'
    try:
        alias.hardlink_to(src)
    except OSError as exc:
        if exc.winerror not in (1, 5, 50):
            raise
    else:
        assert run(src, '-o', alias).returncode == 74 and alias.samefile(src)
    assert run(src, '-o', folder).returncode == 74
    assert run(src, '-o', folder/'absent'/'out').returncode == 74
    temp = Path(str(out)+'.twtmp')
    temp.write_bytes(b'occupied')
    assert run(src, '-o', out).returncode == 74
    assert temp.read_bytes() == b'occupied' and out.read_bytes() == previous

    relink(folder)  # Linux ELF rebuilt from Windows-produced Wasm.
    temp.unlink()
    bad = folder/'incomplete.bundle'
    bad.write_bytes(b'STREAM\n')
    result = run('--link', bad, '-o', out)
    assert result.returncode == 72 and not result.stdout
    assert result.stderr == b'Cannot link compiler bundle\n'
    assert out.read_bytes() == previous and not temp.exists()

    # Only the installed compiler, PowerShell and source inputs are in the kit.
    # The two PE generations must reproduce the cross-build byte for byte.
    shell = shutil.which('pwsh') or shutil.which('powershell')
    kit = folder/'kit'
    def rebuild(parent, name):
        child = kit/name
        subprocess.run([shell, '-NoProfile', '-File', kit/'tools/rebuild-windows.ps1', parent, child],
                       cwd=kit, env=env, timeout=60, check=True)
        return child

    second = rebuild(exe, 'second.exe')
    parent = rebuild(second, 'third.exe')
    assert second.read_bytes() == parent.read_bytes() == image
    for i, case in enumerate(cases):
        if case['name'] in ('win64','link64','x86_64','wide'):
            assert subprocess.check_output([parent,folder/f'{i}.tw'],env=env,timeout=15) == (
                folder/f'{i}.wasm').read_bytes()

    check_tw(folder, parent, shell, env, cases, language_only=language_only)
    if language_only:
        tool = kit/'twmake.exe'
        subprocess.run([shell,'-NoProfile','-File',kit/'tools/rebuild-windows.ps1',
                        parent,tool,'-TwMake'],cwd=kit,env=env,timeout=60,check=True)
        check_text_apps(kit,tool,folder/'application.exe',env)
        print(f'Windows rebuilt twice identically and checked {len(cases)} cases with empty PATH')
        return
    check_windows_make(folder, parent, shell, env)

    # Change the driver emitter in the private kit. The first child contains
    # the changed emitter and the next child must run the altered driver.
    driver = kit/'compiler/backend/win64.tw'
    driver.write_bytes(driver.read_bytes().replace(b'0x00690064', b'0x00690044'))
    modified = rebuild(rebuild(parent, 'changed.exe'), 'changed-driver.exe')
    src.write_bytes(b'')
    error = subprocess.run([modified,'--Diagnostics=json',src], env=env, capture_output=True, timeout=15)
    assert error.returncode and json.loads(error.stderr)['file']==str(src)


if __name__ == '__main__':
    action, directory = sys.argv[1:]
    folder = Path(directory).resolve()
    if action=='verify-windows-language':
        verify_windows(folder,language_only=True)
    elif action=='prepare-all-backends':
        prepare(folder,all_backends=True)
    elif action in ('prepare-language', 'verify-language'):
        operation = prepare if action == 'prepare-language' else verify
        operation(folder, language_only=True)
        if action=='verify-language':
            if shutil.which(os.environ.get('CC','cc')):
                subprocess.run([sys.executable,ROOT/'tests/test_recovery.py','--checkout',folder/'twc'],
                               check=True)
            else:
                print('Linux seed recovery skipped: no C99 compiler found', file=sys.stderr)
    else:
        {'prepare': prepare, 'verify': verify, 'relink': relink}[action](folder)
else:
    import pytest

    @pytest.mark.backend
    def test_compiler64(tmp_path):
        prepare(tmp_path)
        check_pe(tmp_path)
        if sys.platform == 'linux' and platform.machine() == 'x86_64':
            verify(tmp_path)
            relink(tmp_path)
        elif sys.platform == 'win32' and platform.machine().lower() in ('amd64', 'x86_64'):
            verify_windows(tmp_path)
