// Wasm on stdin, raw System V x86-64 callable image on stdout.
if (process.argv.length>3 || process.argv[2]?.startsWith('-')) {
    console.error('usage: emit64.js [emitter.wasm]');
    process.exit(13);
}
require('./filter')('emit64', (code, header) => {
    console.error('Emitter error', code, 'at byte', header.getUint32(28, true));
});
