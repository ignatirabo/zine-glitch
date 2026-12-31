import { normalStream } from "./random.js";
import { jpeg, quant } from "./jpeg.js";

const now = () => performance.now();
const sinc = x => x === 0 ? 1 : Math.sin(Math.PI*x) / (Math.PI*x);
function filters(input, output, cubic) {
  const scale = input / output, factor = Math.max(1, scale);
  const radius = (cubic ? 2 : 3) * factor;
  const pitch = 3 + 2 * Math.ceil(radius);
  const table = new Float64Array(output * pitch);
  for (let x = 0; x < output; x++) {
    const row = pitch*x, center = (x + 0.5) * scale;
    const begin = Math.max(0, Math.floor(center - radius + 0.5));
    const end = Math.min(input, Math.floor(center + radius + 0.5));
    table[row] = begin;
    table[row+1] = end - begin;
    let sum = 0;
    for (let j = begin; j < end; j++) {
      const t = Math.abs((j - center + 0.5) / factor);
      const weight = cubic
        ? (t < 1 ? ((1.5*t-2.5)*t)*t+1 : ((-0.5*t+2.5)*t-4)*t+2)
        : sinc(t)*sinc(t/3);
      sum += weight;
      table[row+2+j-begin] = weight;
    }
    for (let j = 0; j < end-begin; j++) table[row+2+j] /= sum;
  }
  return table;
}

function basis(n, k, x) {
  return Math.sqrt((k ? 2 : 1) / n) * Math.cos(Math.PI / n * k * (x + 0.5));
}
const reduction = Float32Array.from({length:128}, (_, i) => {
  let sum = 0;
  for (let k = 0; k < 8; k++) sum += basis(8,k,i >> 4)*basis(16,k,i % 16);
  return sum / Math.SQRT2;
});

function percentile(sorted, q) {
  const x = (sorted.length - 1) * q, i = Math.floor(x);
  return sorted[i] + (x - i) * (sorted[Math.ceil(x)] - sorted[i]);
}

let wasm;
async function processJob({id, width, height, rgba, settings}) {
  const {pixel, period, seed, color, phase} = settings;
  const big = Math.max(width,height);
  if (![width,height].every(x => Number.isInteger(x) && x > 0 && x <= 65535) ||
      !(rgba instanceof ArrayBuffer) || rgba.byteLength !== width*height*4 ||
      width*height > 32000000) throw Error("Expected RGBA8 up to 32 MP and 65,535 px per side.");
  if ((pixel !== null && (!Number.isSafeInteger(pixel) || pixel < 1)) ||
      !Number.isSafeInteger(seed) || seed < 0 || !Number.isFinite(phase) ||
      !Number.isFinite(period) || period < 0.01 || period > 1000 ||
      !Number.isFinite(color) || color < 0 || color > 10) throw Error("Invalid settings.");
  const auto = big % 1080 === 270 ? Math.floor(big / 540) : Math.round(big / 540);
  const p = Math.min(big, pixel ?? Math.max(1, auto));
  const w = Math.ceil(width / p), h = Math.ceil(height / p), sw = Math.ceil(w / 2);
  if (w*h > 4000000) throw Error("Increase pixel size or use Auto to keep the pattern under 4 MP.");

  const timings = {};
  if (!wasm) {
    const start = now();
    const response = await fetch(new URL("./kernel.wasm", import.meta.url));
    if (!response.ok) throw Error("Wasm fetch failed");
    const {instance} = await WebAssembly.instantiate(await response.arrayBuffer());
    wasm = instance.exports;
    wasm.__wasm_call_ctors?.();
    timings.init_ms = now() - start;
  }

  const e = wasm, allocations = [];
  let copied = 0, allocated = 0;
  function alloc(Type, n, input) {
    const bytes = n * Type.BYTES_PER_ELEMENT;
    const ptr = e.blood_alloc(bytes, 16) >>> 0;
    if (!ptr) throw Error("Insufficient Wasm memory.");
    allocations.push([ptr, bytes]);
    allocated += bytes;
    // Each allocation may grow memory, invalidating earlier typed arrays.
    const view = () => new Type(e.memory.buffer, ptr, n);
    if (input) { view().set(input); copied += bytes; }
    return {ptr, n, args:[ptr,n], view};
  }
  const put = a => alloc(a.constructor, a.length, a);
  let start = now();
  const src = put(new Uint8Array(rgba));
  const temp = alloc(Float32Array, sw * height * 3);
  const samples = alloc(Float32Array, sw * h * 3);
  const light = alloc(Float32Array, sw * h);
  const field = alloc(Float32Array, sw * h * 3);
  field.view().fill(0);
  e.sample(...src.args, ...temp.args, ...put(filters(width,sw,false)).args, width, sw);
  e.vertical(...temp.args, ...samples.args, ...put(filters(height,h,false)).args, sw, 0);
  e.luma(...samples.args, ...light.args);
  const sorted = light.view().slice().sort();
  copied += sorted.byteLength;
  const black = Math.min(35, percentile(sorted,0.01));
  const white = Math.max(115, percentile(sorted,0.96));
  timings.sample_ms = now()-start;
  start = now();
  const normal = normalStream(seed);
  for (const [step, amplitude] of [[36,1.3],[12,0.52],[5,0.22]]) {
    const nw = Math.max(2,Math.floor(2*sw/step)+1), nh = Math.max(2,Math.floor(h/step)+1);
    const grid = alloc(Float32Array, nw*nh*3);
    const row = alloc(Float32Array, sw*nh*3);
    const values = grid.view();
    for (let i = 0; i < values.length; i++) values[i] = normal();
    e.noise(...grid.args, ...row.args, ...put(filters(nw,sw,true)).args, nw, sw);
    e.vertical(...row.args, ...field.args, ...put(filters(nh,h,true)).args, sw, amplitude);
  }
  timings.variation_ms = now()-start;
  const data = alloc(Uint8Array, w*h*3);
  start = now();
  e.pairs(...samples.args, ...light.args, ...field.args, ...data.args,
          w, black, white, period, ((phase % 1) + 1) % 1, color);
  timings.pairs_ms = now()-start;
  const matrix = put(reduction);
  start = now();
  for (const c of [1,2]) e.chroma(data.ptr+c, data.n-c, ...matrix.args, w,h,3);
  timings.chroma_ms = now()-start;
  start = now();
  const coeffs = alloc(Int16Array, Math.ceil(w/16) * Math.ceil(h/16) * 384);
  e.coefficients(...data.args, ...coeffs.args, ...put(quant).args, w,h);
  timings.dct_ms = now()-start;
  start = now();
  const blob = jpeg(w,h,coeffs.view());
  const bitmap = await createImageBitmap(blob);
  const ctx = new OffscreenCanvas(w,h).getContext("2d", {alpha:false});
  ctx.drawImage(bitmap,0,0);
  bitmap.close();
  const decoded = ctx.getImageData(0,0,w,h).data;
  timings.jpeg_ms = now()-start;
  start = now();
  if (p > 1) {
    e.expand(...put(decoded).args, ...src.args, width, p);
    new Uint8Array(rgba).set(src.view());
    copied += rgba.byteLength;
  } else {
    rgba = decoded.buffer;
  }
  for (const [ptr, bytes] of allocations.reverse()) e.blood_free(ptr,bytes);
  timings.expand_ms = now()-start;
  timings.wasm_bytes = e.memory.buffer.byteLength;
  timings.allocated_bytes = allocated;
  timings.copied_bytes = copied;
  return {id,width,height,rgba,timings};
}

// Serialize jobs across the asynchronous decode. Discard a trapped instance.
let queue = Promise.resolve();
self.onmessage = ({data}) => {
  queue = queue.then(async () => {
    try {
      const result = await processJob(data);
      self.postMessage(result, [result.rgba]);
    } catch (error) {
      wasm = null;
      self.postMessage({id:data?.id,error:String(error.message || error)});
    }
  });
};
