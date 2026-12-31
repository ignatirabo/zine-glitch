import { composite, roundTiesToEven, pixelPairs, resize, variation, type Settings } from "./effect.js";
import { encode, reduce, ycbcr } from "./jpeg.js";

export type RenderId = { photo: number; revision: number };
export type PresetId = { photo: number; index: number };
type JobId = RenderId | PresetId;

export interface Job<Id extends JobId = JobId> {
  id: Id;
  width: number;
  height: number;
  rgba: ArrayBuffer;
  settings: Settings;
}

export type Reply<Id extends JobId> = { id: Id } & (
  { error: string } | { width: number; height: number; rgba: ArrayBuffer }
);

// One-entry cache for slider changes. Compare every input word, including
// alpha, so replacing the photo at the same dimensions cannot reuse samples.
let last: {
  width: number; height: number; dot: number; seed: number;
  input: Uint32Array; samples: Float32Array; noise: Float32Array;
} | undefined;
function same(a: Uint32Array, b: Uint32Array) {
  for (let i = 0; i < a.length; ++i) if (a[i] !== b[i]) return false;
  return true;
}

async function processJob({width, height, rgba, settings}: Job) {
  const {period, seed, pixel, phase, color} = settings;
  if (!Number.isSafeInteger(width) || !Number.isSafeInteger(height)
    || width < 1 || height < 1 || !(rgba instanceof ArrayBuffer)
    || rgba.byteLength !== width * height * 4) throw Error("Invalid RGBA dimensions");
  if (!(period >= .01 && period <= 1000 && color >= 0 && color <= 10)
    || !Number.isFinite(phase) || !Number.isSafeInteger(seed) || seed < 0
    || (pixel !== null && (!Number.isSafeInteger(pixel) || pixel < 1)))
    throw Error("Invalid settings");
  const side = Math.max(width, height);
  const dot = Math.min(side, pixel ?? Math.max(1, roundTiesToEven(side / 540)));
  const w = Math.ceil(width / dot), h = Math.ceil(height / dot), half = Math.ceil(w / 2);
  if (w > 65535 || h > 65535 || w * h > 16_000_000)
    throw Error("Pattern too large. Increase dot size or use Auto.");
  const pixels = new Uint32Array(rgba);
  if (last && (last.width !== width || last.height !== height
    || last.dot !== dot || !same(last.input, pixels))) last = undefined;
  const cacheable = width * height <= 12_000_000 && w * h <= 2_000_000;
  const input = last?.input ?? (cacheable ? pixels.slice() : null);
  const src = new Uint8Array(rgba);
  if (!last) composite(src);
  const samples = last?.samples ?? resize(src, width, height, half, h);
  const noise = last?.seed === seed ? last.noise : variation(half, h, seed);
  if (input) last = {width, height, dot, seed, input, samples, noise};
  const pairs = pixelPairs(samples, noise, w, h, settings);
  const [y, cb, cr] = ycbcr(pairs);
  const bytes = encode(y, reduce(cb, w, h), reduce(cr, w, h), w, h);
  const jpeg = await createImageBitmap(new Blob([bytes], {type: "image/jpeg"}));
  const ctx = new OffscreenCanvas(w, h).getContext("2d")!;
  ctx.drawImage(jpeg, 0, 0);
  jpeg.close();
  const pattern = new Uint32Array(ctx.getImageData(0, 0, w, h).data.buffer);
  const out = new Uint32Array(rgba);
  for (let j = 0; j < height; ++j) {
    const row = Math.floor(j / dot) * w;
    for (let i = 0; i < width; ++i) out[j * width + i] = pattern[row + Math.floor(i / dot)];
  }
  return {width, height, rgba};
}

self.onmessage = async ({data}: MessageEvent<Job>) => {
  const id = data?.id;
  try {
    const result = await processJob(data);
    self.postMessage({id, ...result}, {transfer: [result.rgba]});
  } catch (err) {
    self.postMessage({id, error: String(err)});
  }
};
