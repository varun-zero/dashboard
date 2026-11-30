use serde::{Deserialize, Serialize};
use std::collections::HashSet;

#[derive(Debug, Clone, Deserialize)]
pub struct LintTextItem {
    pub field: String,
    pub text: String,
}

#[derive(Debug, Clone, Deserialize)]
pub struct LintSpecRequest {
    #[serde(default)]
    pub texts: Vec<LintTextItem>,
    #[serde(default)]
    pub claim_surfaces: Vec<LintTextItem>,
    #[serde(default)]
    pub channel_slug: String,
    #[serde(default)]
    pub has_fact_sources: bool,
}

#[derive(Debug, Clone, Serialize)]
pub struct LintIssue {
    pub code: String,
    pub severity: String,
    pub field: String,
    pub message: String,
}

#[derive(Debug, Clone, Serialize)]
pub struct LintSpecResponse {
    pub warnings: Vec<LintIssue>,
    pub unbacked_claims: Vec<String>,
}

const BANNED_SLOP_PHRASES: &[&str] = &[
    "delve",
    "tapestry",
    "landscape",
    "game-changer",
    "game changer",
    "unlock",
    "unleash",
    "revolutionize",
    "transformative",
    "cutting-edge",
    "cutting edge",
    "ever-evolving",
    "ever evolving",
    "in today's fast-paced world",
    "it's not just",
    "here's the kicker",
    "let's dive in",
    "buckle up",
    "mind-blowing",
    "mind blowing",
    "insane",
    "crazy",
    "you won't believe",
    "wait for it",
    "at the end of the day",
    "needless to say",
    "seamlessly",
    "leverage",
];

fn is_word_char(b: u8) -> bool {
    b.is_ascii_alphanumeric() || b == b'_'
}

fn contains_word_phrase(haystack_lower: &str, phrase_lower: &str) -> bool {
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

/// Extract numeric claim tokens matching `spec_linter.py`'s `NUMERIC_CLAIM_RE`:
/// `$100k`, `42%`, `3x`, `16GB`, `500ms`, `2.5M`, etc.
fn extract_numeric_claims(text: &str) -> Vec<String> {
    let mut out: Vec<String> = Vec::new();
    let bytes = text.as_bytes();
    let n = bytes.len();
    let mut i = 0;

    while i < n {
        if bytes[i] == b'$' {
            let start = i;
            let mut j = i + 1;
            if j < n && bytes[j] == b' ' {
                j += 1;
            }
            let num_start = j;
            while j < n && bytes[j].is_ascii_digit() {
                j += 1;
            }
            if j > num_start {
                if j + 1 < n && (bytes[j] == b'.' || bytes[j] == b',') && bytes[j + 1].is_ascii_digit() {
                    j += 1;
                    while j < n && bytes[j].is_ascii_digit() {
                        j += 1;
                    }
                }
                let mut k = j;
                if k < n && bytes[k] == b' ' {
                    k += 1;
                }
                if k < n && matches!(bytes[k], b'k' | b'K' | b'm' | b'M' | b'b' | b'B') {
                    j = k + 1;
                }
                out.push(text[start..j].trim().to_string());
                i = j;
                continue;
            }
        }

        if bytes[i].is_ascii_digit() && (i == 0 || !is_word_char(bytes[i - 1])) {
            let start = i;
            let mut j = i;
            while j < n && bytes[j].is_ascii_digit() {
                j += 1;
            }
            if j + 1 < n && (bytes[j] == b'.' || bytes[j] == b',') && bytes[j + 1].is_ascii_digit() {
                j += 1;
                while j < n && bytes[j].is_ascii_digit() {
                    j += 1;
                }
            }
            let mut u = j;
            if u < n && bytes[u] == b' ' {
                u += 1;
            }
            let rem = &text[u..];
            let rem_lower = rem.to_ascii_lowercase();
            let unit_len = if rem.starts_with('%') {
                Some(1)
            } else {
                let candidates = ["gb", "tb", "mb", "ms", "x", "m", "b", "k"];
                candidates.iter().find_map(|unit| {
                    if rem_lower.starts_with(unit) {
                        let end_pos = u + unit.len();
                        if end_pos == n || !is_word_char(bytes[end_pos]) {
                            return Some(unit.len());
                        }
                    }
                    None
                })
            };
            if let Some(ulen) = unit_len {
                let end = u + ulen;
                out.push(text[start..end].trim().to_string());
                i = end;
                continue;
            }
            i = j;
            continue;
        }
        i += 1;
    }

    out
}

pub fn lint_spec_text(req: LintSpecRequest) -> LintSpecResponse {
    let mut warnings: Vec<LintIssue> = Vec::new();
    let mut unbacked_claims: Vec<String> = Vec::new();

    for item in &req.texts {
        if item.text.is_empty() {
            continue;
        }
        if item.text.contains('—') {
            warnings.push(LintIssue {
                code: "AI_SLOP_EM_DASH".to_string(),
                severity: "warning".to_string(),
                field: item.field.clone(),
                message: "Em-dash ('—') detected; rewrite with crisp short clauses.".to_string(),
            });
        }
        let lower = item.text.to_lowercase();
        for phrase in BANNED_SLOP_PHRASES {
            if contains_word_phrase(&lower, phrase) {
                warnings.push(LintIssue {
                    code: "AI_SLOP_PHRASE".to_string(),
                    severity: "warning".to_string(),
                    field: item.field.clone(),
                    message: format!("Banned AI-slop term '{}' detected.", phrase),
                });
            }
        }
    }

    if req.channel_slug.trim().eq_ignore_ascii_case("bytecutsfm") && !req.has_fact_sources {
        let mut seen: HashSet<String> = HashSet::new();
        for item in &req.claim_surfaces {
            if item.text.is_empty() {
                continue;
            }
            for token in extract_numeric_claims(&item.text) {
                let key = token.to_lowercase();
                if seen.insert(key) {
                    let msg = format!(
                        "UNBACKED_CLAIM: Metric '{}' in {} has no fact_sources entry.",
                        token, item.field
                    );
                    unbacked_claims.push(msg.clone());
                    warnings.push(LintIssue {
                        code: "UNBACKED_CLAIM".to_string(),
                        severity: "warning".to_string(),
                        field: item.field.clone(),
                        message: msg,
                    });
                }
            }
        }
    }

    LintSpecResponse {
        warnings,
        unbacked_claims,
    }
}
