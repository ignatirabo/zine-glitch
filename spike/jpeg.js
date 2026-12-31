// Q98 tables in natural order, obtained from Pillow Image.open(...).quantization.
export const quant = new Uint8Array([
  1,1,1,1,1,2,2,2, 1,1,1,1,1,2,2,2, 1,1,1,1,2,2,3,2, 1,1,1,1,2,3,3,2,
  1,1,1,2,3,4,4,3, 1,1,2,3,3,4,5,4, 2,3,3,3,4,5,5,4, 3,4,4,4,4,4,4,4,
  1,1,1,2,4,4,4,4, 1,1,1,3,4,4,4,4, 1,1,2,4,4,4,4,4, 2,3,4,4,4,4,4,4,
  ...Array(32).fill(4),
]);
const zig = [
  0,1,8,16,9,2,3,10,17,24,32,25,18,11,4,5,
  12,19,26,33,40,48,41,34,27,20,13,6,7,14,21,28,
  35,42,49,56,57,50,43,36,29,22,15,23,30,37,44,51,
  58,59,52,45,38,31,39,46,53,60,61,54,47,55,62,63,
];

// Baseline JPEG with deliberately simple canonical Huffman tables.
// DC uses four bits per symbol, AC eight, regardless of frequency.
// Compression ratio only affects the temporary local file.
export function jpeg(width, height, coefficients) {
  const dc = Array.from({length: 12}, (_, i) => i);
  const ac = [0, 240];
  for (let run = 0; run < 16; run++) {
    for (let bits = 1; bits <= 10; bits++) ac.push(16 * run + bits);
  }
  const counts = (n, count) => Array.from({length: 16}, (_, i) => i + 1 === n ? count : 0);
  let output = new Uint8Array(coefficients.length + 1024);
  let size = 0;
  function emit(b) {
    if (size === output.length) {
      const larger = new Uint8Array(size * 2);
      larger.set(output);
      output = larger;
    }
    output[size++] = b;
  }
  function segment(marker, payload) {
    const length = payload.length + 2;
    for (const b of [255, marker, length >> 8, length, ...payload]) emit(b);
  }
  emit(255); emit(216);
  segment(219, [0, ...zig.map(i => quant[i]), 1, ...zig.map(i => quant[64+i])]);
  segment(192, [8, height >> 8, height, width >> 8, width, 3, 1, 34, 0, 2, 17, 1, 3, 17, 1]);
  segment(196, [0, ...counts(4, dc.length), ...dc, 16, ...counts(8, ac.length), ...ac]);
  segment(218, [3, 1, 0, 2, 0, 3, 0, 0, 63, 0]);
  let pending = 0, count = 0;
  function write(value, length) {
    pending = (pending << length) | (value & ((1 << length) - 1));
    count += length;
    while (count >= 8) {
      count -= 8;
      const b = (pending >>> count) & 255;
      emit(b);
      if (b === 255) emit(0);
    }
  }
  const last = [0, 0, 0];
  for (let base = 0; base < coefficients.length; base += 64) {
    const c = Math.max(0, (base / 64) % 6 - 3);
    const diff = coefficients[base] - last[c];
    last[c] = coefficients[base];
    const n = 32 - Math.clz32(Math.abs(diff));
    write(n, 4);
    write(diff < 0 ? diff - 1 : diff, n);
    let run = 0;
    for (let k = 1; k < 64; k++) {
      const v = coefficients[base + zig[k]];
      if (!v) { run++; continue; }
      while (run >= 16) { write(1, 8); run -= 16; }
      const bits = 32 - Math.clz32(Math.abs(v));
      write(2 + run * 10 + bits - 1, 8);
      write(v < 0 ? v - 1 : v, bits);
      run = 0;
    }
    if (run) write(0, 8);
  }
  if (count) write(255, 8-count);
  emit(255); emit(217);
  return new Blob([output.subarray(0, size)], {type: 'image/jpeg'});
}
