// Binary protocol shared with driver.c. Bounds and explicit traps return 2^32.
const fs = require("fs");
const mod = new WebAssembly.Module(fs.readFileSync(process.argv[2]));
const {memory, run} = new WebAssembly.Instance(mod).exports;
const input = fs.readFileSync(0);
if (input.length !== memory.buffer.byteLength) throw Error("page count");
new Uint8Array(memory.buffer).set(input);
let r;
const explicit = process.argv[3] === "--unreachable";
const arithmetic = process.argv[3] === "--arithmetic";
try {
  r = BigInt(run(Number(process.argv[explicit || arithmetic ? 4 : 3])) >>> 0);
} catch (err) {
  const expected = arithmetic ? /divide by zero|remainder by zero|divide result unrepresentable/ : explicit ? /unreachable/ : /out of bounds/;
  if (!(err instanceof WebAssembly.RuntimeError) || !expected.test(err.message)) throw err;
  r = 1n << 32n;
}
const result = Buffer.alloc(8);
result.writeBigUInt64LE(r);
fs.writeFileSync(1, Buffer.concat([result, Buffer.from(memory.buffer)]));
