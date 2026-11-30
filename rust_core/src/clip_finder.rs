use serde::{Deserialize, Serialize};
use std::collections::HashSet;

#[derive(Debug, Clone, Deserialize)]
pub struct TranscriptWord {
    pub word: String,
    pub start: f64,
    pub end: f64,
}

#[derive(Debug, Clone, Deserialize)]
pub struct FindClipsRequest {
    pub words: Vec<TranscriptWord>,
    #[serde(default = "default_min_duration")]
    pub min_duration_sec: f64,
    #[serde(default = "default_max_duration")]
    pub max_duration_sec: f64,
    #[serde(default = "default_target_duration")]
    pub target_duration_sec: f64,
    #[serde(default = "default_top_k")]
    pub top_k: usize,
    #[serde(default = "default_min_gap_sec")]
    pub min_gap_sec: f64,
    #[serde(default = "default_pause_trim")]
    pub pause_threshold_sec: f64,
    #[serde(default = "default_punch_zoom")]
    pub punch_in_zoom: f64,
}

fn default_min_duration() -> f64 {
    22.0
}
fn default_max_duration() -> f64 {
    55.0
}
fn default_target_duration() -> f64 {
    36.0
}
fn default_top_k() -> usize {
    5
}
fn default_min_gap_sec() -> f64 {
    8.0
}
fn default_pause_trim() -> f64 {
    0.55
}
fn default_punch_zoom() -> f64 {
    1.06
}

#[derive(Debug, Clone, Serialize)]
pub struct JumpCutSegment {
    pub start: f64,
    pub end: f64,
    pub zoom: f64,
}

#[derive(Debug, Clone, Serialize)]
pub struct ClipCandidate {
    pub start: f64,
    pub end: f64,
    pub duration_sec: f64,
    pub score: f64,
    pub wps: f64,
    pub dead_air_ratio: f64,
    pub opening_line: String,
    pub suggested_hook: String,
    pub reasons: Vec<String>,
    pub cuts: Vec<JumpCutSegment>,
    pub trimmed_duration_sec: f64,
}

#[derive(Debug, Clone, Serialize)]
pub struct FindClipsResponse {
    pub candidates: Vec<ClipCandidate>,
    pub total_windows_scored: usize,
}

#[derive(Debug, Clone)]
struct Sentence {
    start_idx: usize,
    end_idx: usize,
    start: f64,
    end: f64,
    text: String,
}

const HOOK_POWER_WORDS: &[&str] = &[
    "never",
    "secret",
    "mistake",
    "wrong",
    "nobody",
    "everyone",
    "truth",
    "crazy",
    "insane",
    "billion",
    "million",
    "thousand",
    "dollar",
    "dollars",
    "stopped",
    "quit",
    "fired",
    "killed",
    "destroyed",
    "changed",
    "why",
    "how",
    "actually",
    "realized",
    "worst",
    "best",
    "first",
    "biggest",
    "weird",
    "shocking",
    "banned",
    "illegal",
];

const PAYOFF_WORDS: &[&str] = &[
    "that's",
    "thats",
    "because",
    "lesson",
    "rule",
    "answer",
    "result",
    "worked",
    "works",
    "point",
    "truth",
    "changed",
    "everything",
    "forever",
    "finally",
    "always",
    "never",
    "why",
];

const FILLER_OPENERS: &[&str] = &[
    "um", "uh", "so", "and", "but", "well", "like", "yeah", "right", "okay", "ok", "mean",
];

const STOPWORDS: &[&str] = &[
    "the", "a", "an", "and", "or", "but", "to", "of", "in", "on", "for", "with", "at", "by",
    "from", "as", "is", "are", "was", "were", "be", "been", "being", "that", "this", "it",
];

fn round3(v: f64) -> f64 {
    (v * 1000.0).round() / 1000.0
}

fn round2(v: f64) -> f64 {
    (v * 100.0).round() / 100.0
}

fn round1(v: f64) -> f64 {
    (v * 10.0).round() / 10.0
}

fn clean_token(word: &str) -> String {
    word.trim_matches(|c: char| !c.is_alphanumeric() && c != '\'')
        .to_lowercase()
}

fn ends_sentence(word: &str) -> bool {
    let trimmed = word.trim();
    trimmed.ends_with('.') || trimmed.ends_with('?') || trimmed.ends_with('!')
}

fn split_sentences(words: &[TranscriptWord]) -> Vec<Sentence> {
    if words.is_empty() {
        return Vec::new();
    }
    let mut sentences: Vec<Sentence> = Vec::new();
    let mut seg_start = 0usize;

    for i in 0..words.len() {
        let is_last = i + 1 == words.len();
        let long_pause = if !is_last {
            (words[i + 1].start - words[i].end) >= 0.65
        } else {
            false
        };
        let punct = ends_sentence(&words[i].word);
        let too_long = (i - seg_start + 1) >= 24 && (words[i].end - words[seg_start].start) >= 8.0;

        if is_last || punct || long_pause || too_long {
            let text = words[seg_start..=i]
                .iter()
                .map(|w| w.word.trim())
                .filter(|w| !w.is_empty())
                .collect::<Vec<_>>()
                .join(" ");
            if !text.is_empty() {
                sentences.push(Sentence {
                    start_idx: seg_start,
                    end_idx: i,
                    start: words[seg_start].start,
                    end: words[i].end,
                    text,
                });
            }
            seg_start = i + 1;
        }
    }
    sentences
}

pub fn suggest_hook_headline(opening_line: &str) -> String {
    let raw_tokens: Vec<&str> = opening_line.split_whitespace().collect();
    if raw_tokens.is_empty() {
        return "Watch how this unfolds".to_string();
    }

    // Strip leading conversational filler words ("Um,", "So,", "Well,")
    let mut start = 0usize;
    while start < raw_tokens.len() {
        let tok = clean_token(raw_tokens[start]);
        if FILLER_OPENERS.contains(&tok.as_str()) {
            start += 1;
        } else {
            break;
        }
    }
    if start >= raw_tokens.len() {
        start = 0;
    }

    // Take up to 8 punchy words (must stay <= 9 words for HookCard linter)
    let mut picked: Vec<String> = Vec::new();
    for tok in &raw_tokens[start..] {
        let cleaned = tok
            .trim_matches(|c: char| matches!(c, '"' | '\'' | ',' | ';' | ':' | '(' | ')'))
            .to_string();
        if cleaned.is_empty() {
            continue;
        }
        picked.push(cleaned);
        if picked.len() >= 8 {
            break;
        }
        if tok.ends_with('?') || tok.ends_with('!') || (tok.ends_with('.') && picked.len() >= 4) {
            break;
        }
    }

    // Trim trailing stopwords so the hook doesn't dangle
    while picked.len() > 3 {
        let last_clean = clean_token(picked.last().map(|s| s.as_str()).unwrap_or(""));
        if STOPWORDS.contains(&last_clean.as_str()) {
            picked.pop();
        } else {
            break;
        }
    }

    let mut headline = picked.join(" ");
    // Capitalize first letter
    if let Some(first_char) = headline.chars().next() {
        let mut chars = headline.chars();
        chars.next();
        headline = format!("{}{}", first_char.to_uppercase(), chars.as_str());
    }
    if headline.len() > 58 {
        headline = headline.chars().take(58).collect::<String>().trim().to_string();
    }
    headline
}

pub fn build_jump_cut_plan(
    words: &[TranscriptWord],
    window_start: f64,
    window_end: f64,
    pause_threshold_sec: f64,
    punch_in_zoom: f64,
) -> (Vec<JumpCutSegment>, f64) {
    let slice: Vec<&TranscriptWord> = words
        .iter()
        .filter(|w| w.end > window_start - 0.05 && w.start < window_end + 0.05)
        .collect();

    if slice.is_empty() {
        let seg = JumpCutSegment {
            start: round3(window_start.max(0.0)),
            end: round3(window_end.max(window_start + 0.5)),
            zoom: 1.0,
        };
        let dur = round3(seg.end - seg.start);
        return (vec![seg], dur);
    }

    let pad_lead = 0.08;
    let pad_tail = 0.10;
    let mut raw_segments: Vec<(f64, f64)> = Vec::new();
    let mut cur_start = (slice[0].start - pad_lead).max(window_start).max(0.0);
    let mut cur_end = (slice[0].end + pad_tail).min(window_end);

    for pair in slice.windows(2) {
        let prev = pair[0];
        let next = pair[1];
        let gap = next.start - prev.end;
        if gap >= pause_threshold_sec {
            let cut_end = (prev.end + pad_tail).min(window_end);
            if cut_end - cur_start >= 0.45 {
                raw_segments.push((cur_start, cut_end));
                cur_start = (next.start - pad_lead).max(cut_end + 0.02);
            }
        }
        cur_end = (next.end + pad_tail).min(window_end);
    }
    if cur_end - cur_start >= 0.35 {
        raw_segments.push((cur_start, cur_end));
    }

    if raw_segments.is_empty() {
        raw_segments.push((window_start.max(0.0), window_end));
    }

    // Merge tiny segments (< 1.2s) if adjacent gap is modest so edits never feel jittery
    let mut merged: Vec<(f64, f64)> = Vec::new();
    for (s, e) in raw_segments {
        if let Some(last) = merged.last_mut() {
            if (e - s) < 1.2 && (s - last.1) < 1.1 {
                last.1 = e;
                continue;
            }
        }
        merged.push((s, e));
    }

    // Apply subtle alternating punch-in zoom on cuts >= 2.2s to hide jump-cut seams
    let safe_zoom = punch_in_zoom.clamp(1.0, 1.12);
    let mut cuts: Vec<JumpCutSegment> = Vec::with_capacity(merged.len());
    let mut total_dur = 0.0;
    for (idx, (s, e)) in merged.into_iter().enumerate() {
        let dur = (e - s).max(0.2);
        let zoom = if idx % 2 == 1 && dur >= 2.2 {
            round2(safe_zoom)
        } else {
            1.0
        };
        total_dur += dur;
        cuts.push(JumpCutSegment {
            start: round3(s),
            end: round3(e),
            zoom,
        });
    }

    (cuts, round3(total_dur))
}

fn score_window(
    words: &[TranscriptWord],
    sentences: &[Sentence],
    s_start: usize,
    s_end: usize,
    target_duration: f64,
    pause_threshold: f64,
    punch_in_zoom: f64,
) -> ClipCandidate {
    let first_sent = &sentences[s_start];
    let last_sent = &sentences[s_end];
    let w_slice = &words[first_sent.start_idx..=last_sent.end_idx];
    let start = first_sent.start;
    let end = last_sent.end;
    let duration = (end - start).max(0.1);

    let word_count = w_slice.len() as f64;
    let wps = word_count / duration;

    // Dead air ratio: sum of pauses >= 0.45s divided by duration
    let mut dead_air = 0.0;
    for pair in w_slice.windows(2) {
        let gap = pair[1].start - pair[0].end;
        if gap >= 0.45 {
            dead_air += gap;
        }
    }
    let dead_air_ratio = (dead_air / duration).clamp(0.0, 1.0);

    let mut reasons: Vec<String> = Vec::new();

    // 1. Opening Hook Punch (0..30 pts)
    let opening_words: Vec<&TranscriptWord> = w_slice
        .iter()
        .take_while(|w| w.start - start <= 4.0)
        .collect();
    let opening_text = first_sent.text.clone();
    let opening_lower = opening_text.to_lowercase();
    let mut hook_pts = 10.0;

    if let Some(first_word) = opening_words.first() {
        let first_clean = clean_token(&first_word.word);
        if FILLER_OPENERS.contains(&first_clean.as_str()) {
            hook_pts -= 5.0;
        } else {
            hook_pts += 4.0;
        }
    }
    if opening_text.contains('?') {
        hook_pts += 6.0;
        reasons.push("Curiosity question opener".to_string());
    }
    if opening_text.chars().any(|c| c.is_ascii_digit())
        || opening_text.contains('$')
        || opening_text.contains('%')
    {
        hook_pts += 6.0;
        reasons.push("Concrete number in hook".to_string());
    }
    let power_hits = opening_lower
        .split_whitespace()
        .map(clean_token)
        .filter(|t| HOOK_POWER_WORDS.contains(&t.as_str()))
        .count();
    if power_hits > 0 {
        hook_pts += (power_hits as f64 * 4.5).min(9.0);
        reasons.push("High-contrast opening language".to_string());
    }
    hook_pts = hook_pts.clamp(0.0, 30.0);

    // 2. Pacing & Energy (0..22 pts): Shorts sweet spot 2.6..4.0 WPS
    let pacing_pts = if (2.6..=4.0).contains(&wps) {
        reasons.push(format!("Crisp {:.1} WPS delivery", wps));
        22.0
    } else if (2.1..=4.5).contains(&wps) {
        16.0
    } else if (1.7..=5.0).contains(&wps) {
        10.0
    } else {
        4.0
    };

    // 3. Dead-Air Tightness (0..15 pts)
    let tightness_pts = ((1.0 - dead_air_ratio * 2.5).clamp(0.0, 1.0)) * 15.0;

    // 4. Duration Sweet Spot (0..15 pts)
    let dist_from_target = (duration - target_duration).abs();
    let duration_pts = if (26.0..=45.0).contains(&duration) {
        15.0
    } else {
        (15.0 - dist_from_target * 0.45).clamp(4.0, 15.0)
    };

    // 5. Payoff & Resolution Arc (0..18 pts)
    let mut payoff_pts = 6.0;
    if ends_sentence(&last_sent.text) {
        payoff_pts += 5.0;
    }
    let last_lower = last_sent.text.to_lowercase();
    let payoff_hits = last_lower
        .split_whitespace()
        .map(clean_token)
        .filter(|t| PAYOFF_WORDS.contains(&t.as_str()))
        .count();
    if payoff_hits > 0 {
        payoff_pts += (payoff_hits as f64 * 3.5).min(7.0);
        reasons.push("Clean closing payoff".to_string());
    }
    // Lexical density bonus for substantive storytelling
    let unique_tokens: HashSet<String> = w_slice
        .iter()
        .map(|w| clean_token(&w.word))
        .filter(|t| t.len() >= 4)
        .collect();
    let vocab_ratio = unique_tokens.len() as f64 / word_count.max(1.0);
    if vocab_ratio >= 0.45 {
        payoff_pts += 2.0;
    }
    payoff_pts = payoff_pts.clamp(0.0, 18.0);

    let total_score = (hook_pts + pacing_pts + tightness_pts + duration_pts + payoff_pts)
        .clamp(0.0, 100.0);

    let (cuts, trimmed_duration_sec) =
        build_jump_cut_plan(w_slice, start, end, pause_threshold, punch_in_zoom);
    if cuts.len() > 1 {
        let saved = (duration - trimmed_duration_sec).max(0.0);
        if saved >= 0.8 {
            reasons.push(format!("Trims {:.1}s dead air ({} jump cuts)", saved, cuts.len()));
        }
    }

    ClipCandidate {
        start: round3(start),
        end: round3(end),
        duration_sec: round2(duration),
        score: round1(total_score),
        wps: round2(wps),
        dead_air_ratio: round3(dead_air_ratio),
        opening_line: opening_text.clone(),
        suggested_hook: suggest_hook_headline(&opening_text),
        reasons: reasons.into_iter().take(4).collect(),
        cuts,
        trimmed_duration_sec,
    }
}

pub fn find_best_clips(req: FindClipsRequest) -> FindClipsResponse {
    if req.words.len() < 8 {
        return FindClipsResponse {
            candidates: Vec::new(),
            total_windows_scored: 0,
        };
    }

    let sentences = split_sentences(&req.words);
    if sentences.is_empty() {
        return FindClipsResponse {
            candidates: Vec::new(),
            total_windows_scored: 0,
        };
    }

    let min_dur = req.min_duration_sec.max(10.0);
    let max_dur = req.max_duration_sec.max(min_dur + 5.0);
    let mut all_scored: Vec<ClipCandidate> = Vec::new();

    for i in 0..sentences.len() {
        let start = sentences[i].start;
        for j in i..sentences.len() {
            let end = sentences[j].end;
            let dur = end - start;
            if dur < min_dur {
                continue;
            }
            if dur > max_dur {
                break;
            }
            all_scored.push(score_window(
                &req.words,
                &sentences,
                i,
                j,
                req.target_duration_sec,
                req.pause_threshold_sec,
                req.punch_in_zoom,
            ));
        }
    }

    let total_windows_scored = all_scored.len();
    all_scored.sort_by(|a, b| {
        b.score
            .partial_cmp(&a.score)
            .unwrap_or(std::cmp::Ordering::Equal)
            .then_with(|| {
                a.start
                    .partial_cmp(&b.start)
                    .unwrap_or(std::cmp::Ordering::Equal)
            })
    });

    // Non-maximum suppression: pick top_k non-overlapping clips separated by min_gap_sec
    let mut picked: Vec<ClipCandidate> = Vec::new();
    for cand in all_scored {
        if picked.len() >= req.top_k {
            break;
        }
        let overlaps = picked.iter().any(|p| {
            let overlap = (cand.end.min(p.end) - cand.start.max(p.start)).max(0.0);
            let close_start = (cand.start - p.start).abs() < req.min_gap_sec;
            overlap > 4.0 || close_start
        });
        if !overlaps {
            picked.push(cand);
        }
    }

    FindClipsResponse {
        candidates: picked,
        total_windows_scored,
    }
}
