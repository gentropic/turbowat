// Wasm on stdin, raw callable 8086 image on stdout. Never execute the input.
require('./filter')('emit86', (code, header) => {
    console.error('Emitter error', code, 'at byte', header.getUint32(28, true));
});
