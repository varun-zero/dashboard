pub mod captions;
pub mod clip_finder;
pub mod face_crop;
pub mod linter;
pub mod scoring;

#[cfg(any(feature = "extension-module", feature = "pyo3-embed"))]
mod py_module;

/// Unified operation dispatcher shared by both the PyO3 Python extension (`ytcc_core`)
/// and the standalone NDJSON stdio worker (`ytcc-core --serve`).
pub fn dispatch(op: &str, payload: serde_json::Value) -> Result<serde_json::Value, String> {
    match op {
        "ping" => Ok(serde_json::json!({
            "pong": true,
            "engine": "ytcc-core",
            "version": env!("CARGO_PKG_VERSION"),
        })),
        "score_leads" => {
            let req: scoring::ScoreLeadsRequest = serde_json::from_value(payload)
                .map_err(|e| format!("invalid score_leads payload: {e}"))?;
            let resp = scoring::evaluate_and_rank(req);
            serde_json::to_value(resp).map_err(|e| e.to_string())
        }
        "filter_stage1" => {
            let req: scoring::Stage1FilterRequest = serde_json::from_value(payload)
                .map_err(|e| format!("invalid filter_stage1 payload: {e}"))?;
            let resp = scoring::filter_stage1_metadata(req);
            serde_json::to_value(resp).map_err(|e| e.to_string())
        }
        "chunk_captions" => {
            let req: captions::ChunkCaptionsRequest = serde_json::from_value(payload)
                .map_err(|e| format!("invalid chunk_captions payload: {e}"))?;
            let resp = captions::chunk_captions(req);
            serde_json::to_value(resp).map_err(|e| e.to_string())
        }
        "find_clips" => {
            let req: clip_finder::FindClipsRequest = serde_json::from_value(payload)
                .map_err(|e| format!("invalid find_clips payload: {e}"))?;
            let resp = clip_finder::find_best_clips(req);
            serde_json::to_value(resp).map_err(|e| e.to_string())
        }
        "lint_spec" => {
            let req: linter::LintSpecRequest = serde_json::from_value(payload)
                .map_err(|e| format!("invalid lint_spec payload: {e}"))?;
            let resp = linter::lint_spec_text(req);
            serde_json::to_value(resp).map_err(|e| e.to_string())
        }
        "face_crop_expr" => {
            let req: face_crop::FaceCropRequest = serde_json::from_value(payload)
                .map_err(|e| format!("invalid face_crop_expr payload: {e}"))?;
            let resp = face_crop::build_face_crop_expression(req);
            serde_json::to_value(resp).map_err(|e| e.to_string())
        }
        other => Err(format!("unknown operation: {other}")),
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn test_velocity_prioritized_over_absolute_views() {
        let payload = serde_json::json!({
            "candidates": [
                {
                    "video_id": "slow_giant",
                    "source_url": "https://www.youtube.com/shorts/slow_giant",
                    "source_title": "Why 90% of founders miss this rule",
                    "creator_name": "Modern Wisdom",
                    "creator_key": "modernwisdom",
                    "views": 900000,
                    "like_count": 36000,
                    "views_per_day": 32142.8,
                    "duration_sec": 35,
                    "age_days": 28.0,
                    "width": 1080,
                    "height": 1920,
                    "is_short": true,
                    "language": "en",
                    "hashtags": ["podcast"],
                    "yt_tags": []
                },
                {
                    "video_id": "breakout_rocket",
                    "source_url": "https://www.youtube.com/shorts/breakout_rocket",
                    "source_title": "Why 90% of founders miss this rule",
                    "creator_name": "Modern Wisdom",
                    "creator_key": "modernwisdom",
                    "views": 240000,
                    "like_count": 9600,
                    "views_per_day": 160000.0,
                    "duration_sec": 35,
                    "age_days": 1.5,
                    "width": 1080,
                    "height": 1920,
                    "is_short": true,
                    "language": "en",
                    "hashtags": ["podcast"],
                    "yt_tags": []
                }
            ],
            "creator_medians": { "modernwisdom": 80000.0 },
            "sort_by": "clip_score",
            "min_views": 50000,
            "min_ratio": 2.0
        });
        let res = dispatch("score_leads", payload).expect("score_leads should succeed");
        let items = res["results"].as_array().expect("results array");
        assert_eq!(items.len(), 2);
        assert_eq!(items[0]["video_id"], "breakout_rocket");
        assert!(
            items[0]["clip_score"].as_f64().unwrap() > items[1]["clip_score"].as_f64().unwrap()
        );
    }

    #[test]
    fn test_stage1_metadata_filter_drops_spam_and_ranks_by_ratio() {
        let payload = serde_json::json!({
            "candidates": [
                {
                    "video_id": "spam1",
                    "url": "https://www.youtube.com/shorts/spam1",
                    "flat_title": "Bollywood ke sath funny clip",
                    "flat_duration": 35,
                    "flat_views": 300000,
                    "creator_key": "@flagrant"
                },
                {
                    "video_id": "good1",
                    "url": "https://www.youtube.com/shorts/good1",
                    "flat_title": "Why founders fail at $1M",
                    "flat_duration": 38,
                    "flat_views": 250000,
                    "creator_key": "@flagrant"
                },
                {
                    "video_id": "good2",
                    "url": "https://www.youtube.com/shorts/good2",
                    "flat_title": "The 5-minute negotiation secret",
                    "flat_duration": 32,
                    "flat_views": 600000,
                    "creator_key": "@flagrant"
                }
            ],
            "existing_video_ids": [],
            "shorts_only": true,
            "duration_band": "sweet_spot",
            "english_only": true,
            "min_views": 50000,
            "min_ratio": 2.0,
            "mode": "channel_shorts",
            "creator_medians": { "@flagrant": 100000.0 },
            "candidate_budget": 10
        });
        let res = dispatch("filter_stage1", payload).expect("filter_stage1 should succeed");
        let items = res["candidates"].as_array().unwrap();
        assert_eq!(items.len(), 2);
        assert_eq!(items[0]["video_id"], "good2");
        assert_eq!(res["rejected"]["non_english"].as_u64(), Some(1));
    }

    #[test]
    fn test_captions_zero_word_loss() {
        let words: Vec<serde_json::Value> = [
            "Never", "trust", "the", "extraordinary", "algorithm", "in", "production", "today.",
        ]
        .iter()
        .enumerate()
        .map(|(i, w)| {
            serde_json::json!({
                "word": w,
                "start": (i as f64) * 0.3,
                "end": (i as f64) * 0.3 + 0.25
            })
        })
        .collect();
        let res = dispatch(
            "chunk_captions",
            serde_json::json!({
                "words": words,
                "target_words": 3,
                "max_words": 4,
                "max_pull_chars": 18
            }),
        )
        .expect("chunk_captions should succeed");
        let chunks = res["chunks"].as_array().unwrap();
        let rejoined: Vec<String> = chunks
            .iter()
            .flat_map(|c| {
                c["words"]
                    .as_array()
                    .unwrap()
                    .iter()
                    .map(|w| w["word"].as_str().unwrap().to_string())
                    .collect::<Vec<_>>()
            })
            .collect();
        assert_eq!(rejoined.len(), 8);
        assert_eq!(rejoined[2], "the");
    }

    #[test]
    fn test_find_clips_and_jump_cuts() {
        let mut words = Vec::new();
        let script = [
            "Why", "did", "I", "turn", "down", "$500,000", "on", "live", "TV?",
            "Everyone", "thought", "I", "was", "wrong.",
            "Here", "is", "the", "exact", "rule", "that", "changed", "everything.",
            "First", "we", "cut", "every", "single", "meeting", "in", "half.",
            "Second", "we", "rebuilt", "the", "onboarding", "flow", "in", "48", "hours.",
            "Within", "thirty", "days", "revenue", "tripled", "without", "spending", "one", "extra", "dollar.",
            "And", "that's", "the", "lesson", "that", "worked", "forever.",
        ];
        let mut t = 0.0_f64;
        for (idx, w) in script.iter().enumerate() {
            if idx == 14 || idx == 30 {
                t += 0.9;
            }
            words.push(serde_json::json!({
                "word": w,
                "start": t,
                "end": t + 0.42
            }));
            t += 0.46;
        }
        let res = dispatch(
            "find_clips",
            serde_json::json!({
                "words": words,
                "min_duration_sec": 18.0,
                "max_duration_sec": 45.0,
                "top_k": 3
            }),
        )
        .expect("find_clips should succeed");
        let cands = res["candidates"].as_array().unwrap();
        assert!(!cands.is_empty());
        assert!(cands[0]["score"].as_f64().unwrap() > 50.0);
        assert!(cands[0]["cuts"].as_array().unwrap().len() >= 2);
    }

    #[test]
    fn test_linter_detects_slop_and_unbacked_claim() {
        let res = dispatch(
            "lint_spec",
            serde_json::json!({
                "texts": [
                    { "field": "hook.headline", "text": "Let's dive in — this is 10x faster" }
                ],
                "claim_surfaces": [
                    { "field": "hook.headline", "text": "Let's dive in — this is 10x faster" }
                ],
                "channel_slug": "bytecutsfm",
                "has_fact_sources": false
            }),
        )
        .expect("lint_spec should succeed");
        let warnings = res["warnings"].as_array().unwrap();
        let codes: Vec<&str> = warnings
            .iter()
            .map(|w| w["code"].as_str().unwrap())
            .collect();
        assert!(codes.contains(&"AI_SLOP_EM_DASH"));
        assert!(codes.contains(&"AI_SLOP_PHRASE"));
        assert!(codes.contains(&"UNBACKED_CLAIM"));
    }

    #[test]
    fn test_face_crop_expression() {
        let res = dispatch(
            "face_crop_expr",
            serde_json::json!({
                "samples": [[0.0, null], [1.0, 960.0], [2.0, 1020.0]],
                "source_width": 1920,
                "source_height": 1080,
                "center_fraction": 0.5,
                "crop_left": 0
            }),
        )
        .expect("face_crop_expr should succeed");
        let expr = res["expression"].as_str().unwrap();
        assert!(expr.starts_with("if(lt(t,1.000),"));
    }
}
