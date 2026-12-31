import { even } from "./effect.js";
// Pillow quantizes each term to signed fixed point separately.
function terms(coef) {
    return Int16Array.from({ length: 256 }, (_, i) => 64 * coef * i + 0.5);
}
const yr = terms(.299), yg = terms(.587), yb = terms(.114);
const cbr = terms(-.16874), cbg = terms(-.33126);
const crg = terms(-.41869), crb = terms(-.08131);
export function ycbcr(pairs) {
    const y = new Uint8Array(pairs.length / 3), cb = y.slice(), cr = y.slice();
    for (let i = 0, p = 0; i < y.length; ++i, p += 3) {
        const r = pairs[p], g = pairs[p + 1], b = pairs[p + 2];
        y[i] = (yr[r] + yg[g] + yb[b]) >> 6;
        cb[i] = 128 + ((cbr[r] + cbg[g] + b * 32) >> 6);
        cr[i] = 128 + ((r * 32 + crg[g] + crb[b]) >> 6);
    }
    return [y, cb, cr];
}
function basis(n, k, j) {
    return Math.sqrt((k ? 2 : 1) / n) * Math.cos(Math.PI / n * k * (j + 0.5));
}
const d = Float32Array.from({ length: 128 }, (_, i) => {
    let sum = 0;
    for (let k = 0; k < 8; ++k)
        sum += basis(8, k, i >> 4) * basis(16, k, i & 15);
    return sum / Math.SQRT2;
});
// Match the measured float32 matmul order on the reference CPU. Two
// accumulators reproduce its even and odd fused multiply-add lanes.
function dot(row, src, start, stride) {
    let a = 0, b = 0;
    for (let k = 0; k < 16; k += 2, start += 2 * stride) {
        a = Math.fround(a + d[row + k] * src[start]);
        b = Math.fround(b + d[row + k + 1] * src[start + stride]);
    }
    return Math.fround(a + b);
}
// Preserve just the lowest 8x8 frequencies in each 16x16 chroma block.
// Feed these values directly to a 4:2:0 encoder: repeat + average cancels.
export function reduce(channel, w, h) {
    const cw = Math.ceil(w / 2), ch = Math.ceil(h / 2);
    const out = new Uint8ClampedArray(cw * ch), tmp = new Float32Array(128);
    const block = new Uint8Array(256);
    for (let y = 0; y < h; y += 16)
        for (let x = 0; x < w; x += 16) {
            for (let j = 0; j < 16; ++j) {
                const row = Math.min(y + j, h - 1) * w;
                for (let i = 0; i < 16; ++i)
                    block[j * 16 + i] = channel[row + Math.min(x + i, w - 1)];
            }
            for (let j = 0; j < 8; ++j) {
                for (let i = 0; i < 16; ++i) {
                    tmp[j * 16 + i] = dot(j * 16, block, i, 16);
                }
                for (let i = 0; i < 8 && x + i * 2 < w; ++i) {
                    out[(y / 2 + j) * cw + x / 2 + i] = even(dot(i * 16, tmp, j * 16, 1));
                }
            }
        }
    return out;
}
// JPEG Annex K quantizers scaled to quality 98.
const qY = [
    1, 1, 1, 1, 1, 2, 2, 2, 1, 1, 1, 1, 1, 2, 2, 2, 1, 1, 1, 1, 2, 2, 3, 2, 1, 1, 1, 1, 2, 3, 3, 2,
    1, 1, 1, 2, 3, 4, 4, 3, 1, 1, 2, 3, 3, 4, 5, 4, 2, 3, 3, 3, 4, 5, 5, 4, 3, 4, 4, 4, 4, 4, 4, 4
];
const qC = [1, 1, 1, 2, 4, 4, 4, 4, 1, 1, 1, 3, 4, 4, 4, 4, 1, 1, 2, 4, 4, 4, 4, 4, 2, 3, ...Array(38).fill(4)];
const zig = [
    0, 1, 8, 16, 9, 2, 3, 10, 17, 24, 32, 25, 18, 11, 4, 5, 12, 19, 26, 33, 40, 48, 41, 34, 27, 20, 13, 6, 7, 14,
    21, 28, 35, 42, 49, 56, 57, 50, 43, 36, 29, 22, 15, 23, 30, 37, 44, 51, 58, 59, 52, 45, 38, 31, 39, 46,
    53, 60, 61, 54, 47, 55, 62, 63
];
// Integer DCT-II. Resolve the Loeffler factorization into four weights
// per output, preserving the IJG slow DCT's 13-bit intermediate scaling.
const weights = [
    8192, 8192, 8192, 8192, 11363, 9633, 6437, 2260,
    10703, 4433, -4433, -10703, 9633, -2259, -11362, -6436,
    8192, -8192, -8192, 8192, 6437, -11362, 2261, 9633,
    4433, -10704, 10704, -4433, 2260, -6436, 9633, -11363
];
function pass(src, dst, shift) {
    const half = 1 << (shift - 1);
    for (let j = 0; j < 8; ++j) {
        const p = j * 8;
        for (let k = 0; k < 8; ++k) {
            const s = k & 1 ? -1 : 1, i = k * 4;
            const sum = weights[i] * (src[p] + s * src[p + 7])
                + weights[i + 1] * (src[p + 1] + s * src[p + 6])
                + weights[i + 2] * (src[p + 2] + s * src[p + 5])
                + weights[i + 3] * (src[p + 3] + s * src[p + 4]);
            dst[k * 8 + j] = (sum + half) >> shift;
        }
    }
}
// Baseline sequential JPEG. Fixed-length canonical Huffman codes trade
// compression for a tiny encoder. Only decoded RGBA leaves the worker.
export function encode(y, cb, cr, w, h) {
    let data = new Uint8Array(w * h * 2 + 2048), pos = 0;
    function byte(x) {
        if (pos === data.length) {
            const next = new Uint8Array(pos * 2);
            next.set(data);
            data = next;
        }
        data[pos++] = x;
    }
    function segment(marker, payload) {
        const size = payload.length + 2;
        byte(255);
        byte(marker);
        byte(size >> 8);
        byte(size);
        for (const x of payload)
            byte(x);
    }
    byte(255);
    byte(216);
    segment(0xdb, [0, ...zig.map(i => qY[i]), 1, ...zig.map(i => qC[i])]);
    segment(0xc0, [8, h >> 8, h, w >> 8, w, 3, 1, 0x22, 0, 2, 0x11, 1, 3, 0x11, 1]);
    const dc = Array(16).fill(0), ac = Array(16).fill(0);
    dc[3] = 12;
    ac[7] = 162;
    const symbols = [0, 0xf0];
    for (let run = 0; run < 16; ++run)
        for (let size = 1; size <= 10; ++size)
            symbols.push(run * 16 + size);
    segment(0xc4, [0, ...dc, ...Array.from({ length: 12 }, (_, i) => i), 16, ...ac, ...symbols]);
    segment(0xda, [3, 1, 0, 2, 0, 3, 0, 0, 63, 0]);
    let pending = 0, count = 0;
    function bits(x, n) {
        pending = (pending << n) | (x & ((1 << n) - 1));
        count += n;
        while (count >= 8) {
            count -= 8;
            const b = (pending >> count) & 255;
            byte(b);
            if (b === 255)
                byte(0);
        }
    }
    const prev = [0, 0, 0], block = new Int32Array(64), temp = new Int32Array(64);
    function emit(src, c, x, y) {
        const sw = c ? Math.ceil(w / 2) : w, sh = c ? Math.ceil(h / 2) : h;
        const q = c ? qC : qY;
        for (let j = 0; j < 8; ++j) {
            const row = Math.min(y + j, sh - 1) * sw;
            for (let i = 0; i < 8; ++i)
                block[j * 8 + i] = src[row + Math.min(x + i, sw - 1)] - 128;
        }
        pass(block, temp, 11);
        pass(temp, block, 15);
        let zeros = 0;
        for (let k = 0; k < 64; ++k) {
            const i = zig[k], v = block[i];
            let n = Math.sign(v) * Math.round(Math.abs(v) / (8 * q[i]));
            if (!k) {
                const delta = n - prev[c];
                prev[c] = n;
                n = delta;
            }
            else if (!n) {
                ++zeros;
                continue;
            }
            while (zeros >= 16) {
                bits(1, 8);
                zeros -= 16;
            }
            const len = 32 - Math.clz32(Math.abs(n));
            bits(k ? 1 + 10 * zeros + len : len, k ? 8 : 4);
            bits(n < 0 ? n - 1 : n, len);
            zeros = 0;
        }
        if (zeros)
            bits(0, 8);
    }
    for (let j = 0; j < h; j += 16)
        for (let i = 0; i < w; i += 16) {
            emit(y, 0, i, j);
            emit(y, 0, i + 8, j);
            emit(y, 0, i, j + 8);
            emit(y, 0, i + 8, j + 8);
            emit(cb, 1, i / 2, j / 2);
            emit(cr, 2, i / 2, j / 2);
        }
    bits(127, 7);
    byte(255);
    byte(217);
    return data.subarray(0, pos);
}
