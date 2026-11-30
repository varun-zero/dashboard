use serde::{Deserialize, Serialize};
use std::collections::VecDeque;

const HANGING_CONNECTORS: &[&str] = &[
    "the", "a", "an", "and", "but", "or", "to", "of", "in", "for", "with", "on", "at", "is", "are",
];
const PHRASE_GAP_SEC: f64 = 0.65;

#[derive(Debug, Clone, Deserialize, Serialize)]
pub struct WordTimestamp {
    pub word: String,
    pub start: f64,
    pub end: f64,
}

#[derive(Debug, Clone, Deserialize)]
pub struct ChunkCaptionsRequest {
    pub words: Vec<WordTimestamp>,
    #[serde(default = "default_target")]
    pub target_words: usize,
    #[serde(default = "default_max")]
    pub max_words: usize,
    #[serde(default = "default_min_hold")]
    pub min_hold_sec: f64,
    #[serde(default = "default_max_wps")]
    pub max_wps: f64,
    #[serde(default = "default_max_pull_chars")]
    pub max_pull_chars: usize,
}

#[derive(Debug, Clone, Serialize)]
pub struct CaptionChunk {
    pub start: f64,
    pub end: f64,
    pub text: String,
    pub word_count: usize,
    pub words_per_sec: f64,
    pub words: Vec<WordTimestamp>,
}

#[derive(Debug, Clone, Serialize)]
pub struct ChunkCaptionsResponse {
    pub chunks: Vec<CaptionChunk>,
}

fn default_target() -> usize {
    3
}
fn default_max() -> usize {
    4
}
fn default_min_hold() -> f64 {
    0.45
}
fn default_max_wps() -> f64 {
    3.5
}
fn default_max_pull_chars() -> usize {
    22
}

fn clean_token(word: &str) -> String {
    word.trim()
        .trim_matches(|c: char| !c.is_ascii_alphanumeric() && c != '\'')
        .to_ascii_lowercase()
}

fn is_connector(word: &str) -> bool {
    let tok = clean_token(word);
    HANGING_CONNECTORS.contains(&tok.as_str())
}

fn ends_sentence(word: &str) -> bool {
    let trimmed = word.trim().trim_end_matches(|c| matches!(c, '"' | '\'' | ')' | ']'));
    trimmed.ends_with('.') || trimmed.ends_with('!') || trimmed.ends_with('?')
}

fn ends_phrase(curr: &WordTimestamp, next: Option<&WordTimestamp>) -> bool {
    let Some(nxt) = next else {
        return true;
    };
    if ends_sentence(&curr.word) {
        return true;
    }
    (nxt.start - curr.end) > PHRASE_GAP_SEC
}

fn round3(v: f64) -> f64 {
    (v * 1000.0).round() / 1000.0
}

fn round2(v: f64) -> f64 {
    (v * 100.0).round() / 100.0
}

fn join_words(words: &[WordTimestamp]) -> String {
    words
        .iter()
        .map(|w| w.word.as_str())
        .collect::<Vec<_>>()
        .join(" ")
}

/// Strictly forward-only, zero-word-loss caption chunker with No Hanging Connectors
/// and reading-speed hold guard.
pub fn chunk_captions(req: ChunkCaptionsRequest) -> ChunkCaptionsResponse {
    let normalized: Vec<WordTimestamp> = req
        .words
        .into_iter()
        .filter_map(|w| {
            let text = w.word.trim().to_string();
            if text.is_empty() {
                return None;
            }
            let start = round3(w.start);
            let end = round3(w.end.max(w.start + 0.05));
            Some(WordTimestamp {
                word: text,
                start,
                end,
            })
        })
        .collect();

    if normalized.is_empty() {
        return ChunkCaptionsResponse { chunks: Vec::new() };
    }

    let step_target = req.target_words.clamp(2, req.max_words.max(2));
    let max_words = req.max_words.max(2);
    let mut raw_groups: Vec<Vec<WordTimestamp>> = Vec::new();
    let mut pending: VecDeque<WordTimestamp> = VecDeque::new();
    let mut i = 0usize;
    let total = normalized.len();

    while i < total || !pending.is_empty() {
        let mut group: Vec<WordTimestamp> = Vec::new();
        while group.len() < step_target {
            if let Some(p) = pending.pop_front() {
                let nxt = pending.front().or_else(|| normalized.get(i));
                let stop = ends_phrase(&p, nxt);
                group.push(p);
                if stop {
                    break;
                }
            } else if i < total {
                let curr = normalized[i].clone();
                i += 1;
                let nxt = normalized.get(i);
                let stop = ends_phrase(&curr, nxt);
                group.push(curr);
                if stop {
                    break;
                }
            } else {
                break;
            }
        }

        // Enforce No Hanging Connectors without ever deleting a spoken word.
        while let Some(last) = group.last() {
            let next_ref = pending.front().or_else(|| normalized.get(i));
            if ends_phrase(last, next_ref) || !is_connector(&last.word) {
                break;
            }
            let Some(next_word) = next_ref else {
                break;
            };
            let candidate_len = join_words(&group).len() + 1 + next_word.word.len();
            if group.len() < max_words && candidate_len <= req.max_pull_chars {
                let pulled = if let Some(p) = pending.pop_front() {
                    p
                } else {
                    let w = normalized[i].clone();
                    i += 1;
                    w
                };
                let after = pending.front().or_else(|| normalized.get(i));
                let stop = ends_phrase(&pulled, after);
                group.push(pulled);
                if stop {
                    break;
                }
            } else if group.len() > 1 {
                // Move dangling connector to the front of pending so the next chunk starts with it.
                if let Some(popped) = group.pop() {
                    pending.push_front(popped);
                }
                break;
            } else {
                // Single-word connector: pull the next word so it is never orphaned.
                let pulled = if let Some(p) = pending.pop_front() {
                    p
                } else {
                    let w = normalized[i].clone();
                    i += 1;
                    w
                };
                group.push(pulled);
                break;
            }
        }

        if !group.is_empty() {
            raw_groups.push(group);
        }
    }

    let mut chunks: Vec<CaptionChunk> = Vec::with_capacity(raw_groups.len());
    let max_wps = req.max_wps.max(0.5);
    for idx in 0..raw_groups.len() {
        let group = &raw_groups[idx];
        let start = group[0].start;
        let natural_end = group[group.len() - 1].end;
        let needed_for_wps = (group.len() as f64) / max_wps;
        let desired_end = natural_end
            .max(start + req.min_hold_sec)
            .max(start + needed_for_wps);

        let end = if idx + 1 < raw_groups.len() {
            let next_start = raw_groups[idx + 1][0].start;
            if next_start > start + 0.15 {
                desired_end.min(natural_end.max(next_start - 0.01))
            } else {
                natural_end.max(start + 0.15)
            }
        } else {
            desired_end
        };

        let final_end = round3(end.max(start + 0.15));
        let duration = (final_end - start).max(0.05);
        let text = join_words(group);
        chunks.push(CaptionChunk {
            start: round3(start),
            end: final_end,
            text,
            word_count: group.len(),
            words_per_sec: round2((group.len() as f64) / duration),
            words: group.clone(),
        });
    }

    ChunkCaptionsResponse { chunks }
}
