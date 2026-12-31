// NumPy default_rng(integer): SeedSequence -> PCG64 -> float32 Ziggurat.
// The pool fits every safe JS integer seed. Math.imul wraps at 32 bits.
const f = Math.fround;
function seedSequence(seed) {
    let key = 0x43b0d7e5;
    const fold = (x) => x ^ (x >>> 16);
    function hash(x, factor) {
        x ^= key;
        key = Math.imul(key, factor);
        return fold(Math.imul(x, key));
    }
    const pool = [seed, seed / 2 ** 32, 0, 0].map(x => hash(x, 0x931e8875));
    for (let i = 0; i < 4; ++i) {
        for (let j = 0; j < 4; ++j) {
            if (i !== j)
                pool[j] = fold(Math.imul(pool[j], 0xca01f9dd)
                    - Math.imul(hash(pool[i], 0x931e8875), 0x4973f715));
        }
    }
    key = 0x8b51f9dd;
    const words = Array.from({ length: 8 }, (_, i) => BigInt(hash(pool[i % 4], 0x58f38ded) >>> 0));
    const pair = (i) => words[i] + (words[i + 1] << 32n);
    return [(pair(0) << 64n) + pair(2), (pair(4) << 64n) + pair(6)];
}
function pcg(seed) {
    const [initial, stream] = seedSequence(seed);
    const inc = (stream << 1n) | 1n;
    const advance = (x) => BigInt.asUintN(128, x * 0x2360ed051fc65da44385df649fccf645n + inc);
    let state = advance(inc + initial);
    let spare = -1;
    return () => {
        if (spare >= 0) {
            const hi = spare;
            spare = -1;
            return hi;
        }
        state = advance(state);
        const rot = state >> 122n;
        const bits = BigInt.asUintN(64, state ^ (state >> 64n));
        const n = BigInt.asUintN(64, (bits >> rot) | (bits << (64n - rot)));
        spare = Number(n >> 32n);
        return Number(BigInt.asUintN(32, n));
    };
}
// Build the 256 equal-area strips instead of shipping static tables.
const R = 3.654152885361009, area = 0.004928673233974655, scale = 2 ** 23;
const density = (x) => Math.exp(-0.5 * x * x);
const widths = new Float32Array(256), heights = new Float32Array(256);
const cutoff = new Uint32Array(256);
widths[0] = area / density(R) / scale;
heights[0] = 1;
cutoff[0] = R * density(R) / area * scale;
for (let i = 255, x = R; i > 0; --i) {
    widths[i] = x / scale;
    heights[i] = density(x);
    if (i > 1) {
        const next = Math.sqrt(-2 * Math.log(area / x + density(x)));
        cutoff[i] = scale * next / x;
        x = next;
    }
}
export function normalStream(seed) {
    const next = pcg(seed);
    const uniform = () => (next() >>> 8) / 2 ** 24;
    return () => {
        while (true) {
            const word = next(), i = word & 255, magnitude = word >>> 9;
            const x = f(magnitude * widths[i]) * (word & 256 ? -1 : 1);
            if (magnitude < cutoff[i])
                return x;
            if (!i) {
                while (true) {
                    const tail = f(-f(1 / R) * f(Math.log1p(-uniform())));
                    if (-2 * f(Math.log1p(-uniform())) > f(tail * tail))
                        return f(f(R) + tail) * (magnitude & 256 ? -1 : 1);
                }
            }
            const y = f(f(heights[i - 1] - heights[i]) * uniform());
            if (f(heights[i] + y) < density(x))
                return x;
        }
    };
}
