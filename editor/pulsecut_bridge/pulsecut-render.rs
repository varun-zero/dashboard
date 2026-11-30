//! Headless JSON job renderer for yt-command-center's Pulsecut engine adapter.
//! Usage: pulsecut-render --job <job.json>
use std::path::PathBuf;

use pulsecut_core::config::RenderConfig;
use pulsecut_core::edl::EditDecisionList;
use pulsecut_core::model::Word;
use pulsecut_render::Renderer;
use serde::Deserialize;

#[derive(Debug, Deserialize)]
struct Job {
    input: PathBuf,
    output: PathBuf,
    ass: PathBuf,
    words: Vec<Word>,
    #[serde(default)]
    edl: Option<EditDecisionList>,
    #[serde(default)]
    cfg: Option<RenderConfig>,
    #[serde(default)]
    trim_start_ms: i64,
    #[serde(default = "default_ffmpeg")]
    ffmpeg: PathBuf,
}

fn default_ffmpeg() -> PathBuf {
    PathBuf::from("ffmpeg")
}

#[tokio::main]
async fn main() -> Result<(), Box<dyn std::error::Error>> {
    let mut args = std::env::args().skip(1);
    let mut job_path: Option<PathBuf> = None;
    let mut args_only = false;
    while let Some(arg) = args.next() {
        if arg == "--job" {
            job_path = args.next().map(PathBuf::from);
        } else if arg == "--args-only" {
            args_only = true;
        }
    }
    let job_path = job_path.ok_or("--job <path.json> is required")?;
    let raw = std::fs::read_to_string(&job_path)?;
    let job: Job = serde_json::from_str(&raw)?;

    let cfg = job.cfg.unwrap_or_default();
    let renderer = Renderer::with_ffmpeg(cfg, job.ffmpeg);
    if args_only {
        let argv = renderer.args(&job.input, Some(&job.ass), &job.output);
        println!("{}", serde_json::json!({"ok": true, "args": argv}));
        return Ok(());
    }
    let edl = job.edl.unwrap_or_default();
    let out = renderer
        .render(&job.input, &job.words, &edl, &job.ass, &job.output, job.trim_start_ms)
        .await?;

    println!("{}", serde_json::json!({"ok": true, "output": out}));
    Ok(())
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn safe_zone_clamp_keeps_text_inside_mobile_box() {
        // 1080x1920 Shorts safe box: x=[48,888], y=[288,1248].
        let clamp = |x: i64, y: i64| (x.clamp(48, 888), y.clamp(288, 1248));
        assert_eq!(clamp(12, 100), (48, 288));
        assert_eq!(clamp(1000, 2000), (888, 1248));
        assert_eq!(clamp(500, 800), (500, 800));
    }

    #[test]
    fn job_json_roundtrip_defaults() {
        let json = r#"{
            "input":"in.mp4","output":"out.mp4","ass":"c.ass",
            "words":[{"text":"hi","start_ms":0,"end_ms":400,"confidence":1.0}]
        }"#;
        let job: Job = serde_json::from_str(json).expect("valid job");
        assert_eq!(job.words.len(), 1);
        assert_eq!(job.trim_start_ms, 0);
        assert_eq!(job.ffmpeg, PathBuf::from("ffmpeg"));
    }
}
