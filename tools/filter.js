const fs = require('node:fs');
const path = require('node:path');
const {execFileSync} = require('node:child_process');

function compile(name) {
    const fd = fs.openSync(path.join(__dirname, `../src/backend/${name}.tw`), 'r');
    try {
        return execFileSync(process.execPath, [path.join(__dirname, 'twc.js')],
                            {stdio: [fd, 'pipe', 'inherit']});
    } finally {
        fs.closeSync(fd);
    }
}

module.exports = function filter(name, report, pathArg=process.argv[2], option) {
    const tool = Buffer.isBuffer(pathArg) ? pathArg : pathArg ? fs.readFileSync(pathArg) : compile(name);
    const {memory, run} = new WebAssembly.Instance(new WebAssembly.Module(tool)).exports;
    const bytes = new Uint8Array(memory.buffer);
    const header = new DataView(memory.buffer);
    const base = 4096;
    const out = 65536;
    let size = 0;
    while (base + size < out) {
        const n = fs.readSync(0, bytes, base + size, out - base - size, null);
        if (!n) break;
        size += n;
    }
    if (base + size === out && fs.readSync(0, bytes, out, 1, null)) {
        console.error('Input exceeds 61440 bytes');
        process.exit(254);
    }
    [base, out, out].forEach((v, i) => header.setUint32(i * 4, v, true));
    if (option) {
        header.setUint32(12, 0x4f540000, true);
        bytes[36] = option.length;
        bytes.set(Buffer.from(option), 37);
    }
    const length = run(size);
    if (length < 0) {
        report(-length, header);
        process.exitCode = -length;
    } else {
        fs.writeFileSync(1, bytes.subarray(out, out + length));
    }
};
