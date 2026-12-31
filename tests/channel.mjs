import {readFileSync} from "node:fs";
import assert from "node:assert/strict";
const w = +process.argv[2], h = +process.argv[3], n = w*h;
const input = readFileSync(0);
const mod = new WebAssembly.Module(readFileSync("spike/kernel.wasm"));
assert.deepEqual(WebAssembly.Module.imports(mod), []);
const e = new WebAssembly.Instance(mod).exports;
e.__wasm_call_ctors?.();
const p = e.blood_alloc(n, 16), m = e.blood_alloc(512, 16);
assert(p && m);
const data = new Uint8Array(e.memory.buffer, p, n);
new Uint8Array(e.memory.buffer, m, 512).set(input.subarray(n));
const runs = [];
for (let i = 0; i < 11; ++i) {
  data.set(input.subarray(0, n));
  const start = performance.now();
  e.chroma(p, n, m, 128, w, h, 1);
  if (i) runs.push(performance.now() - start);
}
runs.sort((a,b) => a-b);
console.error((runs[4] + runs[5]) / 2);
process.stdout.write(data.slice());
e.blood_free(m, 512);
e.blood_free(p, n);
