use serde::{Deserialize, Serialize};
use std::collections::{HashMap, HashSet};

const PODCAST_HASHTAGS: &[&str] = &[
    "podcast",
    "podcastclips",
    "podcasts",
    "podcastclip",
    "podcastmoments",
    "sportspodcast",
    "interviewclips",
    "debateclips",
];

const SPAM_HIJACK_TAGS: &[&str] = &[
    "shortsfeed",
    "shortvideo",
    "viralshorts",
    "viral",
    "trending",
    "trendingshorts",
    "ytshorts",
    "fyp",
    "funny",
    "comedy",
    "cartoon",
    "memes",
    "trollface",
    "troll",
    "edit",
    "edits",
    "sigma",
    "attitudestatus",
    "wkwkproject",
];

const REGIONAL_SPAM_PHRASES: &[&str] = &[
    "ke sath",
    "aur",
    "bollywood",
    "doraemon",
    "nobita",
    "voiceoverby",
    "bacchamatbolna",
    "harshbeniwal",
    "wkwkproject",
    "whatsapp status",
    "kaise",
    "kyun",
    "nahi",
    "bhai",
    "shayari",
    "shayar",
    "tollywood",
    "cuma",
    "doang",
    "kaget",
    "bagaikan",
    "banget",
    "ngakak",
    "trollface",
];

const PODCAST_SIGNALS: &[&str] = &[
    "podcast",
    "podcasts",
    "interview",
    "interviews",
    "episode",
    "host",
    "guest",
    "clip",
    "clips",
    "debate",
    "debates",
    "conversation",
    "talk show",
    "talks",
    "rogan",
    "jre",
    "theo von",
    "theovon",
    "flagrant",
    "schulz",
    "williamson",
    "modern wisdom",
    "diary of a ceo",
    "doac",
    "bartlett",
    "lex fridman",
    "impaulsive",
    "logan paul",
    "huberman",
    "shawn ryan",
    "patrick bet",
    "pbd",
    "valuetainment",
    "all-in",
    "allin",
    "hormozi",
    "bad friends",
    "bobby lee",
    "kill tony",
    "shane gillis",
    "conan",
    "teamcoco",
    "smartless",
    "hot ones",
    "peter attia",
    "tim ferriss",
    "jocko",
    "rich roll",
    "rhonda patrick",
    "lewis howes",
    "mel robbins",
    "jay shetty",
    "tom bilyeu",
    "codie sanchez",
    "dan martell",
    "david senra",
    "acquired",
    "dwarkesh",
    "bg2",
    "a16z",
    "y combinator",
    "ycombinator",
    "fireship",
    "primetime",
    "waveform",
    "mkbhd",
    "club shay shay",
    "shannon sharpe",
    "new heights",
    "kelce",
    "nightcap",
    "bussin",
    "comedian",
    "founder",
    "ceo",
    "billionaire",
    "psychologist",
    "neuroscientist",
    "author",
    "professor",
    "mic",
    "studio",
    "asked",
    "explains",
    "reveals",
    "admits",
    "breaks down",
];

const HOOK_TRIGGER_WORDS: &[&str] = &[
    "why",
    "how",
    "never",
    "stop",
    "truth",
    "secret",
    "mistake",
    "worst",
    "best",
    "biggest",
    "changed",
    "exposed",
    "realized",
    "ruined",
    "destroyed",
    "million",
    "billion",
    "rule",
    "hack",
    "warning",
    "actually",
    "nobody",
    "everyone",
];

#[derive(Debug, Clone, Deserialize, Serialize)]
pub struct ScoreLeadsRequest {
    pub candidates: Vec<serde_json::Value>,
    #[serde(default = "default_true")]
    pub shorts_only: bool,
    #[serde(default)]
    pub max_age_days: Option<i64>,
    #[serde(default = "default_min_views")]
    pub min_views: i64,
    #[serde(default = "default_min_ratio")]
    pub min_ratio: f64,
    #[serde(default = "default_duration_band")]
    pub duration_band: String,
    #[serde(default = "default_sort_by")]
    pub sort_by: String,
    #[serde(default)]
    pub exclude_terms: Vec<String>,
    #[serde(default = "default_max_results")]
    pub max_results: usize,
    #[serde(default)]
    pub creator_medians: HashMap<String, f64>,
    #[serde(default = "default_true")]
    pub english_only: bool,
    #[serde(default)]
    pub source_mode: String,
    #[serde(default)]
    pub queried_hashtags: Vec<String>,
}

#[derive(Debug, Clone, Serialize)]
pub struct ScoreLeadsResponse {
    pub results: Vec<serde_json::Value>,
    pub rejected: HashMap<String, usize>,
}

#[derive(Debug, Clone, Deserialize, Serialize)]
pub struct Stage1FilterRequest {
    pub candidates: Vec<serde_json::Value>,
    #[serde(default)]
    pub existing_video_ids: Vec<String>,
    #[serde(default = "default_true")]
    pub shorts_only: bool,
    #[serde(default = "default_duration_band")]
    pub duration_band: String,
    #[serde(default = "default_true")]
    pub english_only: bool,
    #[serde(default)]
    pub exclude_terms: Vec<String>,
    #[serde(default = "default_min_views")]
    pub min_views: i64,
    #[serde(default = "default_min_ratio")]
    pub min_ratio: f64,
    #[serde(default)]
    pub mode: String,
    #[serde(default)]
    pub creator_medians: HashMap<String, f64>,
    #[serde(default = "default_candidate_budget")]
    pub candidate_budget: usize,
}

#[derive(Debug, Clone, Serialize)]
pub struct Stage1FilterResponse {
    pub candidates: Vec<serde_json::Value>,
    pub rejected: HashMap<String, usize>,
}

fn default_true() -> bool {
    true
}
fn default_min_views() -> i64 {
    50_000
}
fn default_min_ratio() -> f64 {
    2.0
}
fn default_duration_band() -> String {
    "sweet_spot".to_string()
}
fn default_sort_by() -> String {
    "clip_score".to_string()
}
fn default_max_results() -> usize {
    20
}
fn default_candidate_budget() -> usize {
    120
}

pub fn normalize_hashtag(raw: &str) -> String {
    raw.trim()
        .trim_start_matches('#')
        .to_ascii_lowercase()
        .chars()
        .filter(|c| c.is_ascii_alphanumeric() || *c == '_')
        .take(40)
        .collect()
}

pub fn has_non_latin_script(text: &str) -> bool {
    text.chars().any(|ch| {
        let code = ch as u32;
        (0x0370..=0x03FF).contains(&code)
            || (0x0400..=0x052F).contains(&code)
            || (0x0590..=0x05FF).contains(&code)
            || (0x0600..=0x06FF).contains(&code)
            || (0x0750..=0x077F).contains(&code)
            || (0x08A0..=0x08FF).contains(&code)
            || (0x0900..=0x0D7F).contains(&code)
            || (0x0E00..=0x0E7F).contains(&code)
            || (0x1100..=0x11FF).contains(&code)
            || (0x3040..=0x30FF).contains(&code)
            || (0x3400..=0x4DBF).contains(&code)
            || (0x4E00..=0x9FFF).contains(&code)
            || (0xAC00..=0xD7AF).contains(&code)
    })
}

fn is_word_char(b: u8) -> bool {
    b.is_ascii_alphanumeric() || b == b'_'
}

pub fn contains_word_phrase(haystack_lower: &str, phrase_lower: &str) -> bool {
    if phrase_lower.is_empty() || haystack_lower.len() < phrase_lower.len() {
        return false;
    }
    let hay = haystack_lower.as_bytes();
    let needle = phrase_lower.as_bytes();
    let mut start = 0;
    while let Some(pos) = haystack_lower[start..].find(phrase_lower) {
        let abs = start + pos;
        let end = abs + needle.len();
        let left_ok = abs == 0 || !is_word_char(hay[abs - 1]);
        let right_ok = end == hay.len() || !is_word_char(hay[end]);
        if left_ok && right_ok {
            return true;
        }
        start = abs + 1;
        if start >= haystack_lower.len() {
            break;
        }
    }
    false
}

fn has_regional_spam(text: &str) -> bool {
    if text.is_empty() {
        return false;
    }
    let lower = text.to_lowercase();
    for phrase in REGIONAL_SPAM_PHRASES {
        if phrase.len() >= 10 && lower.contains(phrase) {
            return true;
        }
        if contains_word_phrase(&lower, phrase) {
            return true;
        }
    }
    false
}

fn strip_hashtags(text: &str) -> String {
    let mut out = String::with_capacity(text.len());
    let mut chars = text.chars().peekable();
    while let Some(ch) = chars.next() {
        if ch == '#' {
            let mut skipped = 0;
            while let Some(&nxt) = chars.peek() {
                if nxt.is_ascii_alphanumeric() || nxt == '_' {
                    chars.next();
                    skipped += 1;
                } else {
                    break;
                }
            }
            if skipped > 0 {
                out.push(' ');
            } else {
                out.push('#');
            }
        } else {
            out.push(ch);
        }
    }
    out
}

fn matches_duration_band(duration_sec: i64, band: &str) -> bool {
    if duration_sec <= 0 {
        return false;
    }
    match band {
        "sweet_spot" => (20..=60).contains(&duration_sec),
        "ultra_short" => (1..=25).contains(&duration_sec),
        _ => (1..=180).contains(&duration_sec),
    }
}

fn compute_median(values: &mut [f64]) -> f64 {
    if values.is_empty() {
        return 10_000.0;
    }
    values.sort_by(|a, b| a.total_cmp(b));
    let mid = values.len() / 2;
    if values.len() % 2 == 1 {
        values[mid]
    } else {
        (values[mid - 1] + values[mid]) / 2.0
    }
}

/// Velocity-first 0..100 "Perfect Clip Score" prioritizing daily breakout velocity
/// (views/day + velocity-to-volume surge) over raw historical view counts.
///
/// Factor budget (100 pts total):
///   1. Daily Velocity (`views_per_day`) .................. 0..42 pts
///   2. Breakout Velocity-to-Volume Surge ................. 0..6  pts
///   3. Outlier Ratio (creator / cohort multiple) ......... 0..20 pts
///   4. Duration Sweet Spot (24-48s ideal) ................ 0..12 pts
///   5. Recency Momentum .................................. 0..8  pts
///   6. Hook & Title Structure ............................ 0..8  pts
///   7. Production & Engagement Rate (HD 9:16 + like %) ... 0..4  pts
pub fn compute_clip_score(
    views_per_day: f64,
    outlier_ratio: f64,
    duration_sec: i64,
    age_days: Option<f64>,
    title: &str,
    width: i64,
    height: i64,
    likes: i64,
    views: i64,
) -> (f64, Vec<String>) {
    let mut reasons: Vec<String> = Vec::with_capacity(5);

    // 1. Primary signal: Daily Velocity (0..42)
    let vel_score = if views_per_day > 0.0 {
        ((views_per_day + 1.0).log10() / 5.7 * 42.0).clamp(0.0, 42.0)
    } else {
        0.0
    };
    if views_per_day >= 100_000.0 {
        reasons.push(format!("{:.0}K/d breakout velocity", views_per_day / 1000.0));
    } else if views_per_day >= 30_000.0 {
        reasons.push(format!("{:.0}K/d velocity", views_per_day / 1000.0));
    }

    // 2. Breakout Velocity-to-Volume Surge (0..6)
    // Rewards videos earning a high share of their total views every single day
    // instead of stale clips coasting on weeks-old cumulative view totals.
    let daily_share = if views > 0 && views_per_day > 0.0 {
        views_per_day / (views as f64)
    } else {
        0.0
    };
    let surge_score = if views_per_day >= 15_000.0 {
        if daily_share >= 0.40 {
            reasons.push("breakout surge".to_string());
            6.0
        } else if daily_share >= 0.20 {
            4.0
        } else if daily_share >= 0.10 {
            2.0
        } else {
            0.0
        }
    } else {
        0.0
    };

    // 3. Outlier ratio (0..20)
    let ratio_score = if outlier_ratio > 0.0 {
        ((outlier_ratio + 1.0).log2() / 3.5 * 20.0).clamp(0.0, 20.0)
    } else {
        0.0
    };
    if outlier_ratio >= 3.0 {
        reasons.push(format!("{:.1}x outlier", outlier_ratio));
    }

    // 4. Duration sweet spot (0..12)
    let dur_score = if (24..=48).contains(&duration_sec) {
        reasons.push(format!("{}s sweet spot", duration_sec));
        12.0
    } else if (18..=58).contains(&duration_sec) {
        9.0
    } else if (10..=75).contains(&duration_sec) {
        5.0
    } else {
        2.0
    };

    // 5. Recency momentum (0..8)
    let recency_score = match age_days {
        Some(d) if d <= 2.0 => {
            if reasons.len() < 4 {
                reasons.push("fresh wave (<=2d)".to_string());
            }
            8.0
        }
        Some(d) if d <= 5.0 => {
            if reasons.len() < 4 {
                reasons.push("rising wave (<=5d)".to_string());
            }
            6.5
        }
        Some(d) if d <= 10.0 => 5.0,
        Some(d) if d <= 21.0 => 3.0,
        Some(_) => 1.0,
        None => 2.0,
    };

    // 6. Hook & title structure (0..8)
    let clean_title = strip_hashtags(title).trim().to_string();
    let lower_title = clean_title.to_lowercase();
    let mut hook_score = 1.0_f64;
    let has_number = clean_title.chars().any(|c| c.is_ascii_digit())
        || clean_title.contains('$')
        || clean_title.contains('%');
    if has_number {
        hook_score += 2.5;
        if reasons.len() < 4 {
            reasons.push("number hook".to_string());
        }
    }
    let has_question = clean_title.contains('?');
    let has_trigger = HOOK_TRIGGER_WORDS
        .iter()
        .any(|w| contains_word_phrase(&lower_title, w));
    if has_question || has_trigger {
        hook_score += 2.5;
        if reasons.len() < 4 {
            reasons.push(if has_question {
                "question hook".to_string()
            } else {
                "curiosity opener".to_string()
            });
        }
    }
    let char_len = clean_title.chars().count();
    if (14..=68).contains(&char_len) {
        hook_score += 1.5;
    }
    if PODCAST_SIGNALS
        .iter()
        .any(|sig| contains_word_phrase(&lower_title, sig))
    {
        hook_score += 0.5;
    }
    if clean_title.contains('—') {
        hook_score -= 1.5;
    }
    let hook_score = hook_score.clamp(0.0, 8.0);

    // 7. Production & engagement rate fit (0..4)
    let mut prod_score = 0.0_f64;
    if height > width && height >= 1280 {
        prod_score += 2.0;
    } else if height > width {
        prod_score += 1.0;
    }
    if views > 0 && likes > 0 {
        let like_rate = (likes as f64) / (views as f64);
        if like_rate >= 0.04 {
            prod_score += 2.0;
            if reasons.len() < 4 {
                reasons.push(format!("{:.1}% like rate", like_rate * 100.0));
            }
        } else if like_rate >= 0.02 {
            prod_score += 1.0;
        }
    } else {
        prod_score += 1.0;
    }

    let total = (vel_score
        + surge_score
        + ratio_score
        + dur_score
        + recency_score
        + hook_score
        + prod_score)
        .clamp(0.0, 100.0);
    let rounded = (total * 10.0).round() / 10.0;
    reasons.truncate(4);
    (rounded, reasons)
}

fn json_str(obj: &serde_json::Map<String, serde_json::Value>, key: &str) -> String {
    obj.get(key)
        .and_then(|v| v.as_str())
        .unwrap_or("")
        .to_string()
}

fn json_i64(obj: &serde_json::Map<String, serde_json::Value>, key: &str) -> i64 {
    obj.get(key)
        .and_then(|v| v.as_i64().or_else(|| v.as_f64().map(|f| f.round() as i64)))
        .unwrap_or(0)
}

fn json_opt_i64(obj: &serde_json::Map<String, serde_json::Value>, key: &str) -> Option<i64> {
    obj.get(key)
        .and_then(|v| v.as_i64().or_else(|| v.as_f64().map(|f| f.round() as i64)))
}

fn json_f64(obj: &serde_json::Map<String, serde_json::Value>, key: &str) -> Option<f64> {
    obj.get(key).and_then(|v| v.as_f64())
}

fn json_str_vec(obj: &serde_json::Map<String, serde_json::Value>, key: &str) -> Vec<String> {
    obj.get(key)
        .and_then(|v| v.as_array())
        .map(|arr| {
            arr.iter()
                .filter_map(|x| x.as_str().map(|s| s.to_string()))
                .collect()
        })
        .unwrap_or_default()
}

/// Fast Stage-1 metadata pre-filtering before Stage-2 yt-dlp hydration calls.
pub fn filter_stage1_metadata(req: Stage1FilterRequest) -> Stage1FilterResponse {
    let existing: HashSet<String> = req.existing_video_ids.into_iter().collect();
    let cleaned_excludes: Vec<String> = req
        .exclude_terms
        .iter()
        .map(|t| t.trim().to_lowercase())
        .filter(|t| !t.is_empty())
        .collect();
    let mut rejected: HashMap<String, usize> = HashMap::new();
    let mut survivors: Vec<serde_json::Value> = Vec::new();
    let mode_lower = req.mode.to_lowercase();

    for cand in req.candidates {
        let Some(mut obj) = cand.as_object().cloned() else {
            continue;
        };
        let vid = json_str(&obj, "video_id");
        if !vid.is_empty() && existing.contains(&vid) {
            continue;
        }

        if let Some(dur_int) = json_opt_i64(&obj, "flat_duration") {
            if req.shorts_only && dur_int > 180 {
                *rejected.entry("non_short".to_string()).or_insert(0) += 1;
                continue;
            }
            if dur_int > 0 && !matches_duration_band(dur_int, &req.duration_band) {
                *rejected.entry("duration_band".to_string()).or_insert(0) += 1;
                continue;
            }
        }

        let flat_title = json_str(&obj, "flat_title");
        if req.english_only
            && !flat_title.is_empty()
            && (has_non_latin_script(&flat_title) || has_regional_spam(&flat_title))
        {
            *rejected.entry("non_english".to_string()).or_insert(0) += 1;
            continue;
        }

        if !cleaned_excludes.is_empty() && !flat_title.is_empty() {
            let title_low = flat_title.to_lowercase();
            if cleaned_excludes.iter().any(|term| title_low.contains(term)) {
                *rejected.entry("excluded_term".to_string()).or_insert(0) += 1;
                continue;
            }
        }

        let mut est_ratio: Option<f64> = None;
        if let Some(fv) = json_opt_i64(&obj, "flat_views") {
            if fv < req.min_views {
                *rejected.entry("low_views".to_string()).or_insert(0) += 1;
                continue;
            }
            let ck = json_str(&obj, "creator_key").to_lowercase();
            if mode_lower == "channel_shorts" {
                if let Some(&med) = req.creator_medians.get(&ck) {
                    if med > 0.0 {
                        let ratio = (fv as f64) / med.max(100.0);
                        est_ratio = Some(ratio);
                        if req.min_ratio > 0.0 && ratio < req.min_ratio * 0.95 {
                            *rejected.entry("low_ratio".to_string()).or_insert(0) += 1;
                            continue;
                        }
                    }
                }
            }
        }

        obj.insert(
            "_est_ratio".to_string(),
            match est_ratio {
                Some(r) => serde_json::json!(r),
                None => serde_json::Value::Null,
            },
        );
        survivors.push(serde_json::Value::Object(obj));
    }

    if mode_lower == "channel_shorts" {
        survivors.sort_by(|a, b| {
            let ao = a.as_object().unwrap();
            let bo = b.as_object().unwrap();
            let a_has = json_f64(ao, "_est_ratio").is_some();
            let b_has = json_f64(bo, "_est_ratio").is_some();
            b_has
                .cmp(&a_has)
                .then_with(|| {
                    json_f64(bo, "_est_ratio")
                        .unwrap_or(0.0)
                        .total_cmp(&json_f64(ao, "_est_ratio").unwrap_or(0.0))
                })
                .then_with(|| json_i64(bo, "flat_views").cmp(&json_i64(ao, "flat_views")))
        });
    }

    survivors.truncate(req.candidate_budget);
    Stage1FilterResponse {
        candidates: survivors,
        rejected,
    }
}

pub fn evaluate_and_rank(req: ScoreLeadsRequest) -> ScoreLeadsResponse {
    let mut rejected: HashMap<String, usize> = HashMap::new();
    let cleaned_excludes: Vec<String> = req
        .exclude_terms
        .iter()
        .map(|t| t.trim().to_lowercase())
        .filter(|t| !t.is_empty())
        .collect();

    let normalized_queried_tags: HashSet<String> = req
        .queried_hashtags
        .iter()
        .map(|t| normalize_hashtag(t))
        .filter(|t| !t.is_empty())
        .collect();
    let podcast_set: HashSet<&str> = PODCAST_HASHTAGS.iter().copied().collect();
    let spam_set: HashSet<&str> = SPAM_HIJACK_TAGS.iter().copied().collect();

    let normalized_mode = req.source_mode.to_lowercase();
    let check_podcast_hijack = (normalized_mode.is_empty() || normalized_mode == "hashtag")
        && (normalized_queried_tags.is_empty()
            || normalized_queried_tags
                .iter()
                .any(|t| podcast_set.contains(t.as_str())));

    let mut valid_views: Vec<f64> = req
        .candidates
        .iter()
        .filter_map(|v| v.as_object())
        .map(|obj| json_i64(obj, "views"))
        .filter(|&v| v > 0)
        .map(|v| v as f64)
        .collect();
    let cohort_median = compute_median(&mut valid_views);

    let mut seen_ids: HashSet<String> = HashSet::new();
    let mut survivors: Vec<serde_json::Value> = Vec::new();

    for cand in req.candidates {
        let Some(mut obj) = cand.as_object().cloned() else {
            *rejected.entry("invalid".to_string()).or_insert(0) += 1;
            continue;
        };

        let source_url = json_str(&obj, "source_url");
        let vid = {
            let v = json_str(&obj, "video_id");
            if v.is_empty() {
                source_url.clone()
            } else {
                v
            }
        };
        if vid.is_empty() || source_url.is_empty() {
            *rejected.entry("invalid".to_string()).or_insert(0) += 1;
            continue;
        }
        if !seen_ids.insert(vid) {
            continue;
        }

        let duration = json_i64(&obj, "duration_sec");
        let width = json_i64(&obj, "width");
        let height = json_i64(&obj, "height");
        let views = json_i64(&obj, "views");
        let likes = json_i64(&obj, "like_count");
        let age_days = json_f64(&obj, "age_days");
        let is_short = obj
            .get("is_short")
            .and_then(|v| v.as_bool())
            .unwrap_or(false);

        if req.shorts_only
            && (!is_short
                || (width > 0 && height > 0 && width >= height)
                || duration <= 0
                || duration > 180)
        {
            *rejected.entry("non_short".to_string()).or_insert(0) += 1;
            continue;
        }

        let title = json_str(&obj, "source_title");
        let creator = json_str(&obj, "creator_name");
        let lang = json_str(&obj, "language").trim().to_lowercase();
        if req.english_only {
            let bad_lang = !lang.is_empty() && !lang.starts_with("en");
            if bad_lang
                || has_non_latin_script(&title)
                || has_regional_spam(&title)
                || has_regional_spam(&creator)
            {
                *rejected.entry("non_english".to_string()).or_insert(0) += 1;
                continue;
            }
        }

        if check_podcast_hijack {
            let eff_mode = if normalized_mode.is_empty() {
                json_str(&obj, "source_mode").to_lowercase()
            } else {
                normalized_mode.clone()
            };
            if eff_mode == "hashtag" {
                let item_tags: HashSet<String> = json_str_vec(&obj, "hashtags")
                    .into_iter()
                    .map(|t| normalize_hashtag(&t))
                    .filter(|t| !t.is_empty())
                    .collect();
                let scanning_pod = normalized_queried_tags
                    .iter()
                    .any(|t| podcast_set.contains(t.as_str()))
                    || (normalized_queried_tags.is_empty()
                        && item_tags.iter().any(|t| podcast_set.contains(t.as_str())));
                if scanning_pod {
                    let mut all_tags = item_tags;
                    for t in json_str_vec(&obj, "yt_tags") {
                        let norm = normalize_hashtag(&t);
                        if !norm.is_empty() {
                            all_tags.insert(norm);
                        }
                    }
                    let classic = all_tags.contains("shortsfeed")
                        && (all_tags.contains("viral")
                            || all_tags.contains("shortvideo")
                            || all_tags.contains("viralshorts"));
                    let spam_hits = all_tags
                        .iter()
                        .filter(|t| spam_set.contains(t.as_str()))
                        .count();
                    if classic || spam_hits >= 3 {
                        let desc = json_str(&obj, "description");
                        let clean_text = format!(
                            "{} {} {}",
                            strip_hashtags(&title),
                            creator,
                            strip_hashtags(&desc)
                        )
                        .to_lowercase();
                        let has_signal = PODCAST_SIGNALS
                            .iter()
                            .any(|sig| contains_word_phrase(&clean_text, sig));
                        if !has_signal {
                            *rejected.entry("spam_hijack".to_string()).or_insert(0) += 1;
                            continue;
                        }
                    }
                }
            }
        }

        if !matches_duration_band(duration, &req.duration_band) {
            *rejected.entry("duration_band".to_string()).or_insert(0) += 1;
            continue;
        }

        if let Some(max_age) = req.max_age_days {
            match age_days {
                Some(d) if d <= max_age as f64 => {}
                _ => {
                    *rejected.entry("too_old".to_string()).or_insert(0) += 1;
                    continue;
                }
            }
        }

        if views < req.min_views {
            *rejected.entry("low_views".to_string()).or_insert(0) += 1;
            continue;
        }

        if !cleaned_excludes.is_empty() {
            let hashtags_joined = json_str_vec(&obj, "hashtags").join(" ");
            let haystack = format!("{} {} {}", title, creator, hashtags_joined).to_lowercase();
            if cleaned_excludes.iter().any(|term| haystack.contains(term)) {
                *rejected.entry("excluded_term".to_string()).or_insert(0) += 1;
                continue;
            }
        }

        let creator_key = json_str(&obj, "creator_key").to_lowercase();
        let subs = json_i64(&obj, "creator_subscribers");
        let baseline = if let Some(&med) = req.creator_medians.get(&creator_key) {
            if med > 0.0 {
                med.max(100.0)
            } else if subs > 0 {
                (subs.max(100)) as f64
            } else {
                cohort_median.max(1000.0)
            }
        } else if subs > 0 {
            (subs.max(100)) as f64
        } else {
            cohort_median.max(1000.0)
        };
        let ratio = ((views as f64 / baseline) * 100.0).round() / 100.0;
        if ratio < req.min_ratio {
            *rejected.entry("low_ratio".to_string()).or_insert(0) += 1;
            continue;
        }

        let views_per_day = json_f64(&obj, "views_per_day").unwrap_or_else(|| {
            if views > 0 {
                (views as f64) / age_days.unwrap_or(1.0).max(1.0)
            } else {
                0.0
            }
        });
        let (clip_score, clip_score_reasons) = compute_clip_score(
            views_per_day,
            ratio,
            duration,
            age_days,
            &title,
            width,
            height,
            likes,
            views,
        );

        obj.insert("outlier_ratio".to_string(), serde_json::json!(ratio));
        obj.insert("clip_score".to_string(), serde_json::json!(clip_score));
        obj.insert(
            "clip_score_reasons".to_string(),
            serde_json::json!(clip_score_reasons),
        );
        obj.insert(
            "clip_score_reasons_json".to_string(),
            serde_json::json!(
                serde_json::to_string(&clip_score_reasons).unwrap_or_else(|_| "[]".to_string())
            ),
        );
        survivors.push(serde_json::Value::Object(obj));
    }

    match req.sort_by.as_str() {
        "outlier_ratio" => survivors.sort_by(|a, b| {
            let ao = a.as_object().unwrap();
            let bo = b.as_object().unwrap();
            json_f64(bo, "outlier_ratio")
                .unwrap_or(0.0)
                .total_cmp(&json_f64(ao, "outlier_ratio").unwrap_or(0.0))
                .then_with(|| {
                    json_f64(bo, "views_per_day")
                        .unwrap_or(0.0)
                        .total_cmp(&json_f64(ao, "views_per_day").unwrap_or(0.0))
                })
                .then_with(|| {
                    json_f64(bo, "clip_score")
                        .unwrap_or(0.0)
                        .total_cmp(&json_f64(ao, "clip_score").unwrap_or(0.0))
                })
        }),
        "views" => survivors.sort_by(|a, b| {
            let ao = a.as_object().unwrap();
            let bo = b.as_object().unwrap();
            json_i64(bo, "views")
                .cmp(&json_i64(ao, "views"))
                .then_with(|| {
                    json_f64(bo, "views_per_day")
                        .unwrap_or(0.0)
                        .total_cmp(&json_f64(ao, "views_per_day").unwrap_or(0.0))
                })
        }),
        "newest" => survivors.sort_by(|a, b| {
            let ao = a.as_object().unwrap();
            let bo = b.as_object().unwrap();
            json_str(bo, "upload_date")
                .cmp(&json_str(ao, "upload_date"))
                .then_with(|| {
                    json_f64(bo, "views_per_day")
                        .unwrap_or(0.0)
                        .total_cmp(&json_f64(ao, "views_per_day").unwrap_or(0.0))
                })
        }),
        "velocity" => survivors.sort_by(|a, b| {
            let ao = a.as_object().unwrap();
            let bo = b.as_object().unwrap();
            json_f64(bo, "views_per_day")
                .unwrap_or(0.0)
                .total_cmp(&json_f64(ao, "views_per_day").unwrap_or(0.0))
                .then_with(|| {
                    json_f64(bo, "clip_score")
                        .unwrap_or(0.0)
                        .total_cmp(&json_f64(ao, "clip_score").unwrap_or(0.0))
                })
                .then_with(|| {
                    json_f64(bo, "outlier_ratio")
                        .unwrap_or(0.0)
                        .total_cmp(&json_f64(ao, "outlier_ratio").unwrap_or(0.0))
                })
        }),
        _ => survivors.sort_by(|a, b| {
            let ao = a.as_object().unwrap();
            let bo = b.as_object().unwrap();
            json_f64(bo, "clip_score")
                .unwrap_or(0.0)
                .total_cmp(&json_f64(ao, "clip_score").unwrap_or(0.0))
                .then_with(|| {
                    json_f64(bo, "views_per_day")
                        .unwrap_or(0.0)
                        .total_cmp(&json_f64(ao, "views_per_day").unwrap_or(0.0))
                })
                .then_with(|| {
                    json_f64(bo, "outlier_ratio")
                        .unwrap_or(0.0)
                        .total_cmp(&json_f64(ao, "outlier_ratio").unwrap_or(0.0))
                })
        }),
    }

    survivors.truncate(req.max_results);
    ScoreLeadsResponse {
        results: survivors,
        rejected,
    }
}
