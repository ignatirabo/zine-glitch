use crate::noise::Normal;
use crate::resample::{Plan, cubic, lanczos};

type Pixel = [f32; 3];
fn samples(rgba: &mut [u8], w: usize, h: usize, sw: usize, sh: usize) -> Vec<Pixel> {
    // Composite once before overlapping Lanczos windows revisit the pixels.
    for pixel in rgba[..w * h * 4].chunks_exact_mut(4) {
        let a = pixel[3] as u32;
        if a != 255 {
            for v in &mut pixel[..3] {
                *v = ((*v as u32 * a + (255 - a) * 255 + 127) / 255) as u8;
            }
        }
    }
    let plan = Plan::new(w, h, sw, sh, 3., lanczos);
    let mut out = vec![[0.; 3]; sw * sh];
    for c in 0..3 {
        plan.apply(|i| rgba[4 * i + c] as f64, |i, x| out[i][c] = x)
    }
    out
}
fn variation(w: usize, h: usize, seed: u64) -> Vec<Pixel> {
    let mut rng = Normal::new(seed);
    let mut field = vec![[0.; 3]; w * h];
    for (step, amp) in [(36, 1.3f32), (12, 0.52), (5, 0.22)] {
        let nw = (2 * w / step + 1).max(2);
        let nh = (h / step + 1).max(2);
        let plan = Plan::new(nw, nh, w, h, 2., cubic);
        for c in 0..3 {
            let noise: Vec<_> = (0..nw * nh).map(|_| rng.draw()).collect();
            plan.apply(|i| noise[i] as f64, |i, x| field[i][c] += amp * x);
        }
    }
    field
}

fn percentile(values: &mut [f32], fraction: f64) -> f64 {
    let t = fraction * (values.len() - 1) as f64;
    let (left, right, _) = values.select_nth_unstable_by(t.ceil() as usize, f32::total_cmp);
    if t.fract() == 0. {
        return *right as f64;
    }
    let lo = left.iter().copied().fold(f32::NEG_INFINITY, f32::max);
    lo as f64 + (*right - lo) as f64 * t.fract()
}

fn write_values(dest: &mut [u8], values: &[Pixel]) {
    for (out, v) in dest.chunks_exact_mut(4).zip(values.iter().flatten()) {
        out.copy_from_slice(&v.to_le_bytes())
    }
}

// Normal calls use stage 0 and replace the full RGBA raster with reduced RGB.
// Stages 1 and 2 write packed f32 samples for the comparison harness.
#[unsafe(no_mangle)]
pub unsafe extern "C" fn pairs(
    ptr: *mut u8,
    w: usize,
    h: usize,
    width: usize,
    height: usize,
    seed: u64,
    period: f32,
    phase: f32,
    color: f32,
    stage: u32,
) {
    let cols = width.div_ceil(2);
    let len = if stage > 0 {
        (cols * height * 12).max(4 * w * h)
    } else {
        4 * w * h
    };
    let out = unsafe { std::slice::from_raw_parts_mut(ptr, len) };
    let rgb = samples(out, w, h, cols, height);
    if stage == 1 {
        return write_values(out, &rgb);
    }
    let field = variation(cols, height, seed);
    if stage == 2 {
        return write_values(out, &field);
    }
    let luma: Vec<_> = rgb
        .iter()
        .map(|p| 0.299 * p[0] + 0.587 * p[1] + 0.114 * p[2])
        .collect();
    let mut sorted = luma.clone();
    let black = percentile(&mut sorted, 0.01).min(35.);
    let white = percentile(&mut sorted, 0.96).max(115.);
    drop(sorted);
    for (i, &lum) in luma.iter().enumerate() {
        let tone = ((lum as f64 - black) / (white - black)).clamp(0., 1.) as f32;
        let high = (20. + 300. * tone.powf(0.78)).min(255.);
        let low = (high * 0.13 - 5.).max(0.);
        let mid = 75. + high * 0.33;
        let scale = (lum.min(255. - lum) / 15.).clamp(0., 1.);
        let noise = field[i].map(|n| n * scale);
        let ripple = (noise[0] + noise[1] + noise[2]) / 3.;
        let shadow = (200. - lum).max(0.);
        let value = lum - 0.003 * (shadow * shadow) + 1.45 * ripple;
        let x = i % cols * 2;
        let pos = (i / cols * width + x) * 3;
        for c in 0..3 {
            let offset = 0.2 * (rgb[i][c] - lum) + 0.6 * (noise[c] - ripple);
            let wave = (value + color * offset) / period + phase - 0.18;
            let index = if lum >= 254.99 {
                3
            } else if lum <= 0.01 {
                0
            } else {
                ((wave * 4.).floor() as i32) & 3
            };
            let bit = match index {
                0 => low,
                1 => mid,
                _ => 255.,
            };
            if x + 1 < width || c <= 1 {
                out[pos + c * 2] = high.round_ties_even() as u8;
            }
            if x + 1 < width || c == 0 {
                out[pos + c * 2 + 1] = bit.round_ties_even() as u8;
            }
        }
    }
}
