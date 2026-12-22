// Independent module envelope for the raw instruction stream.
function evaluate(code, args) {
    function uleb(n) {
        const out = [];
        while (n >= 128) { out.push((n & 127) | 128); n >>>= 7; }
        return [...out,n];
    }
    function section(id, data) { return [id, ...uleb(data.length), ...data]; }
    const body = [0, ...code, 11];
    const module = new WebAssembly.Module(Uint8Array.from([
        0,97,115,109,1,0,0,0,
        ...section(1,[1,96,args.length,...args.map(()=>127),1,127]),
        ...section(3,[1,0]),
        ...section(7,[1,1,102,0,0]),
        ...section(10,[1,...uleb(body.length),...body])
    ]));
    return new WebAssembly.Instance(module).exports.f(...args);
}
if (typeof require !== 'undefined' && require.main === module) {
    const tests = JSON.parse(require('fs').readFileSync(0,'utf8'));
    for (const [hex,args,expected,source] of tests) {
        const got = evaluate(Buffer.from(hex,'hex'),args);
        if (got !== expected) throw Error(JSON.stringify({source,got,expected}));
    }
}
