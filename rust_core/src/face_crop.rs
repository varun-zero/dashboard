use serde::{Deserialize, Serialize};

const ALPHA: f64 = 0.14;
const MAX_KEYFRAMES: usize = 20;
const DEFAULT_DEADBAND_PX: f64 = 48.0;
const DEFAULT_MAX_PAN_PX_PER_SEC: f64 = 45.0;

#[derive(Debug, Clone, Deserialize)]
pub struct FaceCropRequest {
    /// Sequence of (time_sec, raw_face_center_x_or_null)
    pub samples: Vec<(f64, Option<f64>)>,
    pub source_width: i64,
    pub source_height: i64,
    #[serde(default = "default_center_fraction")]
    pub center_fraction: f64,
    #[serde(default)]
    pub crop_left: i64,
    #[serde(default = "default_deadband_px")]
    pub deadband_px: f64,
    #[serde(default = "default_max_pan_px_per_sec")]
    pub max_pan_px_per_sec: f64,
}

#[derive(Debug, Clone, Serialize)]
pub struct FaceCropResponse {
    pub expression: String,
    pub points: Vec<(f64, f64)>,
}

fn default_center_fraction() -> f64 {
    0.5
}

fn default_deadband_px() -> f64 {
    DEFAULT_DEADBAND_PX
}

fn default_max_pan_px_per_sec() -> f64 {
    DEFAULT_MAX_PAN_PX_PER_SEC
}

pub fn build_face_crop_expression(req: FaceCropRequest) -> FaceCropResponse {
    let source_w = req.source_width.max(2) as f64;
    let source_h = req.source_height.max(2) as f64;
    let crop_w = (((source_h * 9.0 / 16.0 / 2.0) as i64) * 2)
        .max(2)
        .min(req.source_width.max(2)) as f64;

    if req.samples.is_empty() {
        return FaceCropResponse {
            expression: "(iw-ow)/2".to_string(),
            points: Vec::new(),
        };
    }

    let first_detected = req
        .samples
        .iter()
        .find_map(|(_, cx)| *cx)
        .unwrap_or(source_w / 2.0);
    let mut smoothed = first_detected;
    let fraction = req.center_fraction.clamp(0.35, 0.65);
    let max_x = (source_w - crop_w).max(0.0);
    let left_offset = req.crop_left.max(0) as f64;
    let deadband = req.deadband_px.max(0.0);
    let max_pan = req.max_pan_px_per_sec.max(0.0);

    let mut points: Vec<(f64, f64)> = Vec::with_capacity(req.samples.len());
    let mut prev_t = req.samples[0].0;
    for (idx, (time_sec, raw_cx)) in req.samples.into_iter().enumerate() {
        let target = raw_cx.unwrap_or(smoothed);
        let dt = if idx > 0 { (time_sec - prev_t).max(0.033) } else { 0.033 };
        if (target - smoothed).abs() > deadband {
            let desired = ALPHA * target + (1.0 - ALPHA) * smoothed;
            if max_pan > 0.0 {
                let max_step = max_pan * dt;
                smoothed += (desired - smoothed).clamp(-max_step, max_step);
            } else {
                smoothed = desired;
            }
        }
        prev_t = time_sec;
        let x = ((smoothed - left_offset) - crop_w * fraction).clamp(0.0, max_x);
        let rounded_x = (x * 10.0).round() / 10.0;
        points.push(((time_sec * 1000.0).round() / 1000.0, rounded_x));
    }

    // Clamp final crop velocity so no step-teleport can ever survive.
    if max_pan > 0.0 && points.len() > 1 {
        let mut clamped = Vec::with_capacity(points.len());
        clamped.push(points[0]);
        for &(t, x) in &points[1..] {
            let (pt, px) = *clamped.last().unwrap();
            let dt = (t - pt).max(0.033);
            let max_step = max_pan * dt;
            let nx = (px + (x - px).clamp(-max_step, max_step)).clamp(0.0, max_x);
            clamped.push((t, (nx * 10.0).round() / 10.0));
        }
        points = clamped;
    }

    let min_x = points.iter().map(|p| p.1).fold(f64::INFINITY, f64::min);
    let max_pt_x = points.iter().map(|p| p.1).fold(f64::NEG_INFINITY, f64::max);
    if points.len() == 1 || (max_pt_x - min_x) <= (deadband * 0.5).max(8.0) {
        let mut xs: Vec<f64> = points.iter().map(|p| p.1).collect();
        xs.sort_by(|a, b| a.partial_cmp(b).unwrap_or(std::cmp::Ordering::Equal));
        let med = xs[xs.len() / 2];
        return FaceCropResponse {
            expression: format!("{:.1}", med),
            points,
        };
    }

    if points.len() > MAX_KEYFRAMES {
        let step = ((points.len() - 1) as f64) / ((MAX_KEYFRAMES - 1) as f64);
        points = (0..MAX_KEYFRAMES)
            .map(|i| points[((i as f64) * step).round() as usize])
            .collect();
    }

    // Continuous piecewise linear interpolation (lerp) across keyframes.
    let mut expr = format!("{:.1}", points[points.len() - 1].1);
    for idx in (0..points.len() - 1).rev() {
        let (t0, x0) = points[idx];
        let (t1, x1) = points[idx + 1];
        let dt = (t1 - t0).max(0.001);
        let dx = ((x1 - x0) * 10.0).round() / 10.0;
        let seg_expr = if dx.abs() < 0.2 {
            format!("{:.1}", x0)
        } else {
            format!("({:.1}+({:+.1})*(t-{:.3})/{:.3})", x0, dx, t0, dt)
        };
        expr = format!("if(lt(t,{:.3}),{},{})", t1, seg_expr, expr);
    }
    if points[0].0 > 0.001 {
        expr = format!("if(lt(t,{:.3}),{:.1},{})", points[0].0, points[0].1, expr);
    }

    FaceCropResponse { expression: expr, points }
}
