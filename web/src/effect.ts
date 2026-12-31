import { normalStream } from "./random.js";

export interface Settings {
  period: number;
  seed: number;
  pixel: number | null;
  phase: number;
  color: number;
}

const f = Math.fround;
const clip = (x: number) => Math.max(0, Math.min(1, x));
export function roundTiesToEven(x: number) {
  const r = Math.round(x);
  return r - ((r & 1) && r - x === 0.5 ? 1 : 0);
}

export class PatternTooLarge extends Error {}

export function patternSize(width: number, height: number, pixel: number | null) {
  const side = Math.max(width, height);
  const dot = Math.min(side, pixel ?? Math.max(1, roundTiesToEven(side / 540)));
  const w = Math.ceil(width / dot), h = Math.ceil(height / dot);
  if (w > 65535 || h > 65535 || w * h > 16_000_000)
    throw new PatternTooLarge("Pattern too large. Increase dot size or use Auto.");
  return {dot, w, h};
}

function cubic(x: number) {
  return x < 1 ? (1.5 * x - 2.5) * x * x + 1 :
    x < 2 ? ((x - 5) * x + 8) * x * -0.5 + 2 : 0;
}
function sinc(x: number) {
  return x ? Math.sin(Math.PI * x) / (Math.PI * x) : 1;
}
function lanczos(x: number) {
  return x < 3 ? sinc(x) * sinc(x / 3) : 0;
}

// Pillow F mode. Clip the support at borders, normalize each span in
// double precision and round after each of the two separable passes.
function spans(src: number, dst: number, noise: boolean) {
  const ratio = src / dst, scale = Math.max(1, ratio);
  const support = (noise ? 2 : 3) * scale;
  const kernel = noise ? cubic : lanczos;
  return Array.from({ length: dst }, (_, i) => {
    const center = (i + 0.5) * ratio;
    const start = Math.max(0, Math.floor(center - support + 0.5));
    const end = Math.min(src, Math.floor(center + support + 0.5));
    const weights = new Float64Array(end - start);
    let total = 0;
    for (let j = start; j < end; ++j)
      total += weights[j - start] = kernel(Math.abs(j + 0.5 - center) / scale);
    for (let j = 0; j < weights.length; ++j) weights[j] /= total;
    return { start, weights };
  });
}

export function resize(src: Uint8Array | Float32Array, sw: number, sh: number,
                       w: number, h: number, noise = false) {
  const channels = noise ? 1 : 3;
  const stride = w * channels;
  const tmp = new Float32Array(stride * sh);
  const xs = spans(sw, w, noise);
  for (let y = 0; y < sh; ++y) {
    for (let x = 0; x < w; ++x) {
      const { start, weights } = xs[x];
      const to = y * stride + x * channels;
      if (noise) {
        let value = 0;
        for (let j = 0; j < weights.length; ++j)
          value += weights[j] * src[y * sw + start + j];
        tmp[to] = value;
      } else {
        let r = 0, g = 0, b = 0;
        for (let j = 0, p = 4 * (y * sw + start); j < weights.length; ++j, p += 4) {
          r += weights[j] * src[p];
          g += weights[j] * src[p + 1];
          b += weights[j] * src[p + 2];
        }
        tmp[to] = r;
        tmp[to + 1] = g;
        tmp[to + 2] = b;
      }
    }
  }
  if (sh === h) return tmp;
  const out = new Float32Array(stride * h);
  const ys = spans(sh, h, noise);
  for (let y = 0; y < h; ++y) {
    const { start, weights } = ys[y];
    for (let i = 0; i < stride; ++i) {
      let value = 0;
      for (let j = 0; j < weights.length; ++j)
        value += weights[j] * tmp[(start + j) * stride + i];
      out[y * stride + i] = value;
    }
  }
  return out;
}

export function composite(rgba: Uint8Array) {
  for (let i = 0; i < rgba.length; i += 4) {
    const alpha = rgba[i + 3];
    if (alpha === 255) continue;
    for (let j = i; j < i + 3; ++j)
      rgba[j] = 255 - Math.round((255 - rgba[j]) * alpha / 255);
    rgba[i + 3] = 255;
  }
}

export function variation(w: number, h: number, seed: number) {
  const normal = normalStream(seed);
  const field = new Float32Array(w * h * 3);
  for (const [step, amp] of [[36, 1.3], [12, 0.52], [5, 0.22]]) {
    const sw = Math.max(2, Math.floor(2 * w / step) + 1);
    const sh = Math.max(2, Math.floor(h / step) + 1);
    const noise = new Float32Array(sw * sh);
    for (let c = 0; c < 3; ++c) {
      for (let j = 0; j < noise.length; ++j) noise[j] = normal();
      const smooth = resize(noise, sw, sh, w, h, true);
      for (let j = 0; j < smooth.length; ++j) field[3 * j + c] += f(f(amp) * smooth[j]);
    }
  }
  return field;
}

export function pixelPairs(samples: Float32Array, field: Float32Array,
                           width: number, h: number, settings: Settings) {
  const w = Math.ceil(width / 2);
  const luma = new Float32Array(w * h);
  for (let i = 0, j = 0; i < luma.length; ++i, j += 3) {
    luma[i] = f(f(samples[j] * f(0.299)) + f(samples[j + 1] * f(0.587)))
      + f(samples[j + 2] * f(0.114));
  }
  const sorted = luma.slice().sort();
  const percentile = (q: number) => {
    const p = (sorted.length - 1) * q, a = sorted[Math.floor(p)], b = sorted[Math.ceil(p)];
    return a + f(b - a) * (p % 1);
  };
  const black = Math.min(35, percentile(0.01));
  const range = Math.max(115, percentile(0.96)) - black;
  const period = f(settings.period), color = f(settings.color);
  const phase = f(((settings.phase % 1) + 1) % 1);
  const pairs = new Uint8Array(width * h * 3);
  for (let i = 0, j = 0; i < luma.length; ++i, j += 3) {
    const y = luma[i];
    const tone = f(clip((y - black) / range));
    const high = Math.min(255, f(20 + f(300 * f(tone ** f(0.78)))));
    const low = roundTiesToEven(Math.max(0, f(f(high * f(0.13)) - 5)));
    const mid = roundTiesToEven(f(75 + f(high * f(0.33))));
    const strength = f(clip(Math.min(y, f(255 - y)) / 15));
    const r = f(field[j] * strength), g = f(field[j + 1] * strength), b = f(field[j + 2] * strength);
    const ripple = f(f(f(r + g) + b) / 3);
    const shadow = Math.max(0, f(200 - y));
    const value = f(f(y - f(f(0.003) * f(shadow * shadow))) + f(f(1.45) * ripple));
    // Even slots carry high brightness. Odd slots carry the R,G,B waves,
    // including the G and B slots in the second pixel of a complete pair.
    const p = (Math.floor(i / w) * width + 2 * (i % w)) * 3;
    const count = width % 2 && (i % w === w - 1) ? 2 : 3;
    for (let c = 0; c < count; ++c) {
      pairs[p + c * 2] = roundTiesToEven(high);
      if (c === 1 && count === 2) break;
      const noise = c === 0 ? r : c === 1 ? g : b;
      const offset = f(f(f(0.2) * f(samples[j + c] - y)) + f(f(0.6) * f(noise - ripple)));
      const wave = f(f(f(f(value + f(color * offset)) / period) + phase) - f(0.18));
      const index = y >= 254.99 ? 3 : y <= 0.01 ? 0 : Math.floor(wave * 4) & 3;
      pairs[p + 2 * c + 1] = index === 0 ? low : index === 1 ? mid : 255;
    }
  }
  return pairs;
}
