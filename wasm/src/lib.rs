use std::slice;

// Only pointers returned by alloc are accepted. JS owns the buffer between
// calls; each operation exclusively borrows the indicated byte range.
#[unsafe(no_mangle)]
pub extern "C" fn alloc(n: usize) -> *mut u8 {
    Box::into_raw(vec![0u8; n].into_boxed_slice()).cast()
}
#[unsafe(no_mangle)]
pub unsafe extern "C" fn release(ptr: *mut u8, n: usize) {
    unsafe { drop(Box::from_raw(std::ptr::slice_from_raw_parts_mut(ptr, n))) }
}

fn downsample_matrix() -> [[f32; 16]; 8] {
    use std::f64::consts::PI;
    std::array::from_fn(|i| {
        std::array::from_fn(|j| {
            let mut v = 1. / 16.;
            for k in 1..8 {
                v += (PI / 8. * k as f64 * (i as f64 + 0.5)).cos()
                    * (PI / 16. * k as f64 * (j as f64 + 0.5)).cos()
                    / 8.;
            }
            v as f32
        })
    })
}

// In-place YCbCr. Read the whole block before overwriting either channel.
// Edge extension is local to a block; no padded frame allocation is needed.
#[unsafe(no_mangle)]
pub unsafe extern "C" fn reduce(ptr: *mut u8, w: usize, h: usize) {
    let data = unsafe { slice::from_raw_parts_mut(ptr, w * h * 3) };
    let a = downsample_matrix();
    for y in (0..h).step_by(16) {
        for x in (0..w).step_by(16) {
            for c in [1, 2] {
                let mut tmp = [[0f32; 16]; 8];
                for k in 0..16 {
                    let row = (y + k).min(h - 1) * w;
                    let src: [f32; 16] =
                        std::array::from_fn(|j| data[3 * (row + (x + j).min(w - 1)) + c] as f32);
                    for i in 0..8 {
                        for j in 0..16 {
                            tmp[i][j] += a[i][k] * src[j];
                        }
                    }
                }
                for i in 0..8 {
                    for j in 0..8 {
                        let mut val = 0f32;
                        for k in 0..16 {
                            val += tmp[i][k] * a[j][k];
                        }
                        for dy in 0..2 {
                            for dx in 0..2 {
                                let (u, v) = (x + 2 * j + dx, y + 2 * i + dy);
                                if u < w && v < h {
                                    data[(v * w + u) * 3 + c] = val.round_ties_even() as u8;
                                }
                            }
                        }
                    }
                }
            }
        }
    }
}

mod noise;
mod pattern;
mod resample;

// Pillow's six-bit fixed-point conversion rounds each contribution with
// truncation toward zero after adding 0.5, even for negative coefficients.
#[unsafe(no_mangle)]
pub unsafe extern "C" fn ycbcr(ptr: *mut u8, n: usize) {
    let data = unsafe { slice::from_raw_parts_mut(ptr, n * 3) };
    for p in data.chunks_exact_mut(3) {
        let term = |i: usize, coef: f64| (p[i] as f64 * 64. * coef + 0.5) as i32;
        let y = (term(0, 0.299) + term(1, 0.587) + term(2, 0.114)) >> 6;
        let cb = (term(0, -0.16874) + term(1, -0.33126) + term(2, 0.5)) >> 6;
        let cr = (term(0, 0.5) + term(1, -0.41869) + term(2, -0.08131)) >> 6;
        p.copy_from_slice(&[y as u8, (cb + 128) as u8, (cr + 128) as u8]);
    }
}

#[unsafe(no_mangle)]
pub unsafe extern "C" fn jpeg(
    ptr: *mut u8,
    w: usize,
    h: usize,
    width: usize,
    height: usize,
    pixel: usize,
) -> usize {
    use jpeg_encoder::{ColorType, Encoder, SamplingFactor};
    let data = unsafe { slice::from_raw_parts_mut(ptr, w * h * 4) };
    let mut bytes = Vec::new();
    let mut encoder = Encoder::new(&mut bytes, 98);
    encoder.set_sampling_factor(SamplingFactor::F_2_2);
    if encoder
        .encode(
            &data[..width * height * 3],
            width as u16,
            height as u16,
            ColorType::Ycbcr,
        )
        .is_err()
    {
        return 0;
    }
    let Ok(rgb) = jpeg_decoder::Decoder::new(&bytes[..]).decode() else {
        return 0;
    };
    for y in 0..h {
        let row = y / pixel * width;
        for x in 0..w {
            let i = 3 * (row + x / pixel);
            let out = 4 * (y * w + x);
            data[out..out + 3].copy_from_slice(&rgb[i..i + 3]);
            data[out + 3] = 255;
        }
    }
    bytes.len()
}
