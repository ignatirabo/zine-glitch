//! The stream used by NumPy Generator.standard_normal(dtype=float32).
//! SeedSequence mixes four u32 words, PCG64 emits low half first; the
//! normal sampler consumes extra words on rejection (never reset by plane).
use std::num::Wrapping as W;

fn seed_sequence(seed: u64) -> [u128; 2] {
    let mut key = W(0x43b0d7e5u32);
    let mut mix = |v: W<u32>| {
        let x = v ^ key;
        key *= W(0x931e8875);
        let y = x * key;
        y ^ (y >> 16)
    };
    let mut pool = [seed as u32, (seed >> 32) as u32, 0, 0].map(|i| mix(W(i)));
    for i in 0..4 {
        for j in 0..4 {
            if i != j {
                let z = W(0xca01f9dd) * pool[j] - W(0x4973f715) * mix(pool[i]);
                pool[j] = z ^ (z >> 16);
            }
        }
    }
    let mut key = W(0x8b51f9dd);
    let words: [u64; 4] = std::array::from_fn(|i| {
        let mut word = 0;
        for j in 0..2 {
            let z = pool[(i * 2 + j) % 4] ^ key;
            key *= W(0x58f38ded);
            let z = z * key;
            word |= ((z ^ (z >> 16)).0 as u64) << (j * 32);
        }
        word
    });
    std::array::from_fn(|i| ((words[i * 2] as u128) << 64) | words[i * 2 + 1] as u128)
}

const R: f64 = 3.654152885361009;
const PCG: u128 = 0x2360ed051fc65da44385df649fccf645;

pub struct Normal {
    state: u128,
    inc: u128,
    spare: Option<u32>,
    widths: [f32; 256],
    heights: [f32; 256],
    limits: [u32; 256],
}
impl Normal {
    pub fn new(seed: u64) -> Self {
        let [init, stream] = seed_sequence(seed);
        let inc = (stream << 1) | 1;
        let state = inc.wrapping_add(init).wrapping_mul(PCG).wrapping_add(inc);
        // Equal-area ziggurat strips. Compute from tail area instead of
        // embedding the three large tables.
        let mut widths = [0.; 256];
        let mut heights = [0.; 256];
        let mut limits = [0; 256];
        let area = 0.004928673233974658;
        let unit = 8388608.;
        let mut edge = R;
        let mut y = (-0.5 * R * R).exp();
        widths[0] = (area / y / unit) as f32;
        heights[0] = 1.;
        limits[0] = (R * y / area * unit) as u32;
        for i in (1..256).rev() {
            widths[i] = (edge / unit) as f32;
            heights[i] = y as f32;
            if i > 1 {
                y += area / edge;
                let next = (-2. * y.ln()).sqrt();
                limits[i] = (next / edge * unit) as u32;
                edge = next;
            }
        }
        Self {
            state,
            inc,
            spare: None,
            widths,
            heights,
            limits,
        }
    }

    fn word(&mut self) -> u32 {
        if let Some(next) = self.spare.take() {
            return next;
        }
        self.state = self.state.wrapping_mul(PCG).wrapping_add(self.inc);
        let high = (self.state >> 64) as u64;
        let bits = (high ^ self.state as u64).rotate_right((high >> 58) as u32);
        self.spare = Some((bits >> 32) as u32);
        bits as u32
    }
    fn uniform(&mut self) -> f32 {
        (self.word() >> 8) as f32 / 16777216.
    }
    pub fn draw(&mut self) -> f32 {
        loop {
            let bits = self.word();
            let i = (bits & 255) as usize;
            let m = bits >> 9;
            let mut x = m as f32 * self.widths[i];
            if bits & 256 != 0 {
                x = -x;
            }
            if m < self.limits[i] {
                return x;
            }
            if i == 0 {
                loop {
                    let dx = ((-1. / R) as f32) * (-self.uniform()).ln_1p();
                    let dy = -(-self.uniform()).ln_1p();
                    if 2. * dy > dx * dx {
                        let tail = R as f32 + dx;
                        return if m & 256 != 0 { -tail } else { tail };
                    }
                }
            }
            let y = self.heights[i] + (self.heights[i - 1] - self.heights[i]) * self.uniform();
            if (y as f64) < (-0.5 * (x as f64) * (x as f64)).exp() {
                return x;
            }
        }
    }
}
