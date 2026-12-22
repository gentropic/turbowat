// Wasm on stdin, raw callable 8086 image on stdout. Never execute the input.
const args = process.argv.slice(2);
let option = args[0]?.startsWith('-') ? args.shift() : null;
const unchecked = option==='-O2' && args[0]==='--unchecked';
if (unchecked) args.shift();
if ((option && !['-O0', '-Os', '-Oz', '-O2'].includes(option)) || args.length>1 || args[0]?.startsWith('-')) {
    console.error('usage: emit86.js [-O0|-Os|-Oz|-O2 [--unchecked]] [emitter.wasm]');
    process.exit(13);
}
if (unchecked) option += ' --unchecked';
const emitter = args[0] || (unchecked ? require('./refill').compileSource(require('./build33').source()) : null);
require('./filter')('emit86', (code, header) => {
    console.error('Emitter error', code, 'at byte', header.getUint32(28, true));
}, emitter, option);
