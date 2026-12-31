//! Pillow-style separable filtering in floating point. Both passes accumulate
//! in f64 and round to f32 on storage. Truncate and renormalize at the edges.
use std::f64::consts::PI;

fn sinc(x: f64) -> f64 {
    if x == 0. {
        1.
    } else {
        (PI * x).sin() / (PI * x)
    }
}
pub fn lanczos(x: f64) -> f64 {
    if x.abs() >= 3. {
        0.
    } else {
        sinc(x) * sinc(x / 3.)
    }
}
pub fn cubic(x: f64) -> f64 {
    let a = x.abs();
    if a < 1. {
        ((1.5 * a - 2.5) * a) * a + 1.
    } else if a < 2. {
        -0.5 * (((a - 5.) * a + 8.) * a - 4.)
    } else {
        0.
    }
}

struct Weights {
    start: usize,
    coeffs: Vec<f64>,
}
fn weights(src: usize, dst: usize, radius: f64, filter: fn(f64) -> f64) -> Vec<Weights> {
    let scale = src as f64 / dst as f64;
    let stretch = scale.max(1.);
    let support = radius * stretch;
    (0..dst)
        .map(|i| {
            let center = (i as f64 + 0.5) * scale;
            let start = (center - support + 0.5) as usize;
            let end = ((center + support + 0.5) as usize).min(src);
            let mut coeffs: Vec<_> = (start..end)
                .map(|k| filter((k as f64 - center + 0.5) * (1. / stretch)))
                .collect();
            let sum = coeffs.iter().sum::<f64>();
            for v in &mut coeffs {
                *v /= sum;
            }
            Weights { start, coeffs }
        })
        .collect()
}
pub struct Plan {
    source_w: usize,
    source_h: usize,
    xs: Vec<Weights>,
    ys: Vec<Weights>,
}
impl Plan {
    pub fn new(
        sw: usize,
        sh: usize,
        w: usize,
        h: usize,
        radius: f64,
        filter: fn(f64) -> f64,
    ) -> Self {
        Self {
            source_w: sw,
            source_h: sh,
            xs: weights(sw, w, radius, filter),
            ys: weights(sh, h, radius, filter),
        }
    }
    pub fn apply(&self, input: impl Fn(usize) -> f64, mut output: impl FnMut(usize, f32)) {
        let mut rows = Vec::with_capacity(self.source_h * self.xs.len());
        for i in 0..self.source_h {
            for x in &self.xs {
                let start = i * self.source_w + x.start;
                let mut v = 0.;
                for (k, w) in x.coeffs.iter().enumerate() {
                    v += input(start + k) * w;
                }
                rows.push(v as f32);
            }
        }
        if self.source_h == self.ys.len() {
            for (i, v) in rows.into_iter().enumerate() {
                output(i, v)
            }
            return;
        }
        let width = self.xs.len();
        for (i, y) in self.ys.iter().enumerate() {
            for x in 0..width {
                let mut v = 0.;
                for (k, w) in y.coeffs.iter().enumerate() {
                    v += rows[(y.start + k) * width + x] as f64 * w;
                }
                output(i * width + x, v as f32);
            }
        }
    }
}
