// Wasm on stdin, raw callable 8086 image on stdout. Never execute the input.
const args = process.argv.slice(2);
const option = args[0]?.startsWith('-') ? args.shift() : null;
if ((option && !['-O0', '-Os'].includes(option)) || args.length>1 || args[0]?.startsWith('-')) {
    console.error(option==='-Oz' ? '-Oz is not implemented' : 'usage: emit86.js [-O0|-Os] [emitter.wasm]');
    process.exit(13);
}
require('./filter')('emit86', (code, header) => {
    console.error('Emitter error', code, 'at byte', header.getUint32(28, true));
}, args[0] || null, option);
