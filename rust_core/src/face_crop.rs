use serde::{Deserialize, Serialize};

const ALPHA: f64 = 0.12;
const MAX_SAMPLES: usize = 32;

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
}

#[derive(Debug, Clone, Serialize)]
pub struct FaceCropResponse {
    pub expression: String,
    pub points: Vec<(f64, f64)>,
}

fn default_center_fraction() -> f64 {
    0.5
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

    let mut points: Vec<(f64, f64)> = Vec::with_capacity(req.samples.len());
    for (time_sec, raw_cx) in req.samples {
        let target = raw_cx.unwrap_or(smoothed);
        smoothed = ALPHA * target + (1.0 - ALPHA) * smoothed;
        let x = ((smoothed - left_offset) - crop_w * fraction).clamp(0.0, max_x);
        let rounded_x = (x * 10.0).round() / 10.0;
        points.push((time_sec, rounded_x));
    }

    if points.len() > MAX_SAMPLES {
        let step = (points.len() as f64) / (MAX_SAMPLES as f64);
        points = (0..MAX_SAMPLES)
            .map(|i| points[((i as f64) * step) as usize])
            .collect();
    }

    let expression = if points.len() == 1 {
        format!("{:.1}", points[0].1)
    } else {
        let mut expr = format!("{:.1}", points[points.len() - 1].1);
        for idx in (0..points.len() - 1).rev() {
            let curr_x = points[idx].1;
            let next_time = points[idx + 1].0;
            expr = format!("if(lt(t,{:.3}),{:.1},{})", next_time, curr_x, expr);
        }
        expr
    };

    FaceCropResponse { expression, points }
}
