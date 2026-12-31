// One instance and one job at a time. Worker transfers detach ordinary buffers,
// so the caller never owns Rust heap memory or a stale view after memory.grow.
const now = () => performance.now()
let instance
async function load() {
  const response = await fetch(new URL('./zine.wasm', import.meta.url))
  if (!response.ok) throw Error('Could not load zine.wasm')
  const {instance} = await WebAssembly.instantiate(await response.arrayBuffer())
  return instance.exports
}

function options({width:w, height:h, rgba, settings = {}}) {
  const {seed=42, period=5, color=1, pixel=null, phase=0} = settings
  if (![w,h].every(x=>Number.isInteger(x) && x>0 && x<=65535) ||
      !(rgba instanceof ArrayBuffer) || rgba.byteLength !== 4*w*h || w*h>24000000)
    throw Error('Use a valid RGBA image up to 24 megapixels.')
  if (!Number.isSafeInteger(seed) || seed<0 || !Number.isFinite(phase) ||
      !Number.isFinite(period) || period<0.01 || period>1000 ||
      !Number.isFinite(color) || color<0 || color>10 ||
      (pixel!==null && (!Number.isSafeInteger(pixel) || pixel<1)))
    throw Error('Invalid effect settings.')
  const size = Math.max(w,h)
  const auto = size/540
  const halfEven = auto%2===0.5 ? Math.floor(auto) : Math.round(auto)
  const dot = pixel===null ? Math.max(1,halfEven) : Math.min(pixel,size)
  const cols = Math.ceil(w/dot), rows = Math.ceil(h/dot)
  if (cols*rows>6000000)
    throw Error('Choose a larger dot or Auto to keep the pattern under 6 megapixels.')
  return {seed, period, color, phase:phase-Math.floor(phase), dot, cols, rows}
}

function processJob(m, {width:w, height:h, rgba}, cfg, init_ms) {
  const {seed,period,color,phase,dot,cols,rows} = cfg
  const size = rgba.byteLength
  const start = now()
  const ptr = m.alloc(size)
  try {
    new Uint8Array(m.memory.buffer, ptr, size).set(new Uint8Array(rgba))
    const copied = now()
    m.pairs(ptr,w,h,cols,rows,BigInt(seed),period,phase,color,0)
    const paired = now()
    m.ycbcr(ptr,cols*rows)
    const converted = now()
    m.reduce(ptr,cols,rows)
    const reduced = now()
    const jpeg_bytes = m.jpeg(ptr,w,h,cols,rows,dot)
    if (!jpeg_bytes) throw Error('JPEG round trip failed.')
    const decoded = now()
    new Uint8Array(rgba).set(new Uint8Array(m.memory.buffer,ptr,size))
    const done = now()
    return {init_ms, input_ms:copied-start, pairs_ms:paired-copied,
      ycbcr_ms:converted-paired, kernel_ms:reduced-converted,
      jpeg_expand_ms:decoded-reduced, output_ms:done-decoded,
      heap_bytes:m.memory.buffer.byteLength, copy_bytes:size*2, jpeg_bytes}
  } finally {
    m.release(ptr,size)
  }
}

self.onmessage = async ({data}) => {
  const {id,width,height,rgba} = data
  try {
    const cfg = options(data)
    const start = now()
    instance ??= load()
    const m = await instance
    const timings = processJob(m,data,cfg,now()-start)
    self.postMessage({id,width,height,rgba,timings}, [rgba])
  } catch (error) {
    if (error instanceof WebAssembly.RuntimeError) instance = undefined
    self.postMessage({id,error:error.message})
  }
}
