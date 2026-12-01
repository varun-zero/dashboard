"""Pre-render Anti-AI-Slop, Fact-Check, Safe-Zone, and SFX Linter for EditSpec."""
from __future__ import annotations

import re
from dataclasses import dataclass, field
from pathlib import Path

from editor.pipeline.audio_mixer import SFX_ROOT, validate_audio_mix
from editor.pipeline.spec_schema import EditSpec

BANNED_SLOP_PHRASES: tuple[str, ...] = (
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
)

BANNED_PATTERNS: list[tuple[str, re.Pattern[str]]] = [
    (phrase, re.compile(rf"(?<!\w){re.escape(phrase)}(?!\w)", re.IGNORECASE))
    for phrase in BANNED_SLOP_PHRASES
]

NUMERIC_CLAIM_RE = re.compile(
    r"(?:\$\s?\d+(?:[.,]\d+)?(?:\s?[kmbKMB])?|\b\d+(?:[.,]\d+)?\s?(?:%|x\b|GB\b|TB\b|MB\b|ms\b|M\b|B\b|K\b))",
    re.IGNORECASE,
)

MAX_HOOK_WORDS = 9
MIN_HOOK_DURATION_ERROR_SEC = 1.8
MIN_HOOK_DURATION_RECOMMENDED_SEC = 2.2
MAX_HOOK_DURATION_RECOMMENDED_SEC = 3.5
MIN_CALLOUT_DWELL_SEC = 1.2


@dataclass
class LintIssue:
    code: str
    severity: str  # "warning" | "error"
    field: str
    message: str


@dataclass
class LintReport:
    ok: bool
    strict: bool
    errors: list[LintIssue] = field(default_factory=list)
    warnings: list[LintIssue] = field(default_factory=list)
    unbacked_claims: list[str] = field(default_factory=list)

    def to_dict(self) -> dict:
        return {
            "ok": self.ok,
            "strict": self.strict,
            "errors": [vars(e) for e in self.errors],
            "warnings": [vars(w) for w in self.warnings],
            "unbacked_claims": list(self.unbacked_claims),
        }

    def format_summary(self) -> str:
        lines: list[str] = []
        for item in self.errors:
            lines.append(f"[ERROR:{item.code}] ({item.field}) {item.message}")
        for item in self.warnings:
            lines.append(f"[WARN:{item.code}] ({item.field}) {item.message}")
        if not lines:
            return "[lint] PASS (0 errors, 0 warnings)"
        return "\n".join(lines)


def _scan_slop(text: str, field_name: str, warnings: list[LintIssue]) -> None:
    if not text:
        return
    if "—" in text:
        warnings.append(
            LintIssue(
                code="AI_SLOP_EM_DASH",
                severity="warning",
                field=field_name,
                message="Em-dash ('—') detected; rewrite with crisp short clauses.",
            )
        )
    for phrase, pattern in BANNED_PATTERNS:
        if pattern.search(text):
            warnings.append(
                LintIssue(
                    code="AI_SLOP_PHRASE",
                    severity="warning",
                    field=field_name,
                    message=f"Banned AI-slop term '{phrase}' detected.",
                )
            )


def _try_rust_lint_spec(payload: dict) -> dict | None:
    try:
        from backend.app.services.rust_bridge import call_rust
    except ImportError:
        try:
            from app.services.rust_bridge import call_rust  # type: ignore[no-redef]
        except ImportError:
            return None
    return call_rust("lint_spec", payload)


def lint_spec(
    spec: EditSpec,
    *,
    strict: bool = False,
    sfx_root: Path = SFX_ROOT,
) -> LintReport:
    """Validate an EditSpec against editorial craft, fact-backing, readability, and SFX rules."""
    errors: list[LintIssue] = []
    warnings: list[LintIssue] = []
    unbacked_claims: list[str] = []

    caption_text = " ".join(w.word for w in spec.captions if w.word).strip()
    text_surfaces = [
        {"field": "hook.headline", "text": spec.hook.headline or ""},
        {"field": "hook.subtext", "text": spec.hook.subtext or ""},
        *({"field": f"callouts[{idx}].text", "text": c.text or ""} for idx, c in enumerate(spec.callouts)),
        {"field": "captions", "text": caption_text},
    ]
    claim_surfaces = [
        {"field": "hook.headline", "text": spec.hook.headline or ""},
        {"field": "hook.subtext", "text": spec.hook.subtext or ""},
        *({"field": f"callouts[{i}].text", "text": c.text or ""} for i, c in enumerate(spec.callouts)),
    ]
    backed_urls = [fs for fs in spec.fact_sources if fs.source_url.strip()]

    # 1 & 3. Anti-AI-Slop & bytecutsfm Fact-Backing Check (Rust-accelerated when available)
    rust_lint = _try_rust_lint_spec(
        {
            "texts": text_surfaces,
            "claim_surfaces": claim_surfaces,
            "channel_slug": spec.channel_slug or "",
            "has_fact_sources": bool(backed_urls),
        }
    )
    if rust_lint is not None and isinstance(rust_lint.get("warnings"), list):
        for item in rust_lint["warnings"]:
            warnings.append(
                LintIssue(
                    code=str(item.get("code") or "LINT_WARN"),
                    severity=str(item.get("severity") or "warning"),
                    field=str(item.get("field") or ""),
                    message=str(item.get("message") or ""),
                )
            )
        unbacked_claims.extend(str(c) for c in (rust_lint.get("unbacked_claims") or []))
    else:
        for item in text_surfaces:
            _scan_slop(item["text"], item["field"], warnings)

        if (spec.channel_slug or "").strip().lower() == "bytecutsfm":
            seen_tokens: set[str] = set()
            for item in claim_surfaces:
                content = item["text"]
                if not content:
                    continue
                for match in NUMERIC_CLAIM_RE.finditer(content):
                    token = match.group(0).strip()
                    if not backed_urls and token.lower() not in seen_tokens:
                        seen_tokens.add(token.lower())
                        msg = f"UNBACKED_CLAIM: Metric '{token}' in {item['field']} has no fact_sources entry."
                        unbacked_claims.append(msg)
                        warnings.append(
                            LintIssue(
                                code="UNBACKED_CLAIM",
                                severity="warning",
                                field=item["field"],
                                message=msg,
                            )
                        )

    # Callout dwell checks
    for idx, callout in enumerate(spec.callouts):
        if callout.duration_sec < MIN_CALLOUT_DWELL_SEC:
            warnings.append(
                LintIssue(
                    code="CALLOUT_SHORT_DWELL",
                    severity="warning",
                    field=f"callouts[{idx}].duration_sec",
                    message=(
                        f"Callout dwell {callout.duration_sec:.2f}s is below minimum "
                        f"{MIN_CALLOUT_DWELL_SEC:.1f}s settled readability hold."
                    ),
                )
            )

    # 2. Safe-zone & hook readability checks (hard errors)
    headline = (spec.hook.headline or "").strip()
    if headline:
        word_count = len([tok for tok in headline.split() if tok])
        if word_count > MAX_HOOK_WORDS:
            errors.append(
                LintIssue(
                    code="HOOK_TOO_LONG",
                    severity="error",
                    field="hook.headline",
                    message=f"Hook headline has {word_count} words (max {MAX_HOOK_WORDS} for 1080x1920 safe zone).",
                )
            )
        if spec.hook.duration_sec < MIN_HOOK_DURATION_ERROR_SEC:
            errors.append(
                LintIssue(
                    code="HOOK_DURATION_TOO_SHORT",
                    severity="error",
                    field="hook.duration_sec",
                    message=(
                        f"Hook duration {spec.hook.duration_sec:.2f}s is below minimum "
                        f"{MIN_HOOK_DURATION_ERROR_SEC:.1f}s readability gate."
                    ),
                )
            )
        elif (
            spec.hook.duration_sec < MIN_HOOK_DURATION_RECOMMENDED_SEC
            or spec.hook.duration_sec > MAX_HOOK_DURATION_RECOMMENDED_SEC
        ):
            warnings.append(
                LintIssue(
                    code="HOOK_DWELL_RANGE",
                    severity="warning",
                    field="hook.duration_sec",
                    message=(
                        f"Hook duration {spec.hook.duration_sec:.2f}s is outside recommended "
                        f"{MIN_HOOK_DURATION_RECOMMENDED_SEC:.1f}s-{MAX_HOOK_DURATION_RECOMMENDED_SEC:.1f}s hold."
                    ),
                )
            )

    # 4. Temporal smoothness & pacing checks (prevent micro-cut stutter and zoom whiplash)
    for idx, cut in enumerate(spec.cuts):
        seg_dur = float(cut.end_sec) - float(cut.start_sec)
        if len(spec.cuts) > 1 and seg_dur < 1.5:
            warnings.append(
                LintIssue(
                    code="CUT_TOO_SHORT_STUTTER",
                    severity="warning",
                    field=f"cuts[{idx}]",
                    message=(
                        f"Cut segment {idx} is only {seg_dur:.2f}s (< 1.5s min); "
                        "merge short micro-cuts via a predefined template to avoid choppy playback."
                    ),
                )
            )
        if float(cut.zoom or 1.0) > 1.12:
            warnings.append(
                LintIssue(
                    code="ZOOM_TOO_AGGRESSIVE",
                    severity="warning",
                    field=f"cuts[{idx}].zoom",
                    message=(
                        f"Zoom {cut.zoom:.2f}x exceeds smooth Shorts limit (1.12x) and causes visual jump pops."
                    ),
                )
            )

    # 5. Audio mix & SFX guardrails
    audio_check = validate_audio_mix(spec, sfx_root=sfx_root)
    for err in audio_check.errors:
        errors.append(
            LintIssue(code=err.code, severity="error", field="audio_mix", message=err.message)
        )
    for warn in audio_check.warnings:
        warnings.append(
            LintIssue(code=warn.code, severity="warning", field="audio_mix", message=warn.message)
        )

    ok = len(errors) == 0 and (not strict or len(warnings) == 0)
    return LintReport(
        ok=ok,
        strict=strict,
        errors=errors,
        warnings=warnings,
        unbacked_claims=unbacked_claims,
    )


def main() -> int:
    """CLI: python -m editor.pipeline.spec_linter <spec.json> [--strict]"""
    import argparse
    import json

    parser = argparse.ArgumentParser(description="Lint an EditSpec JSON")
    parser.add_argument("spec", help="Path to EditSpec JSON")
    parser.add_argument("--strict", action="store_true", help="Treat warnings as failures")
    args = parser.parse_args()

    from editor.pipeline.spec_schema import EditSpec

    path = Path(args.spec)
    try:
        spec = EditSpec.model_validate_json(path.read_text(encoding="utf-8-sig"))
    except (OSError, ValueError, UnicodeError) as exc:
        print(f"[lint] INVALID SPEC: {exc}")
        return 2
    report = lint_spec(spec, strict=args.strict)
    print(report.format_summary())
    return 0 if report.ok else 1


if __name__ == "__main__":
    raise SystemExit(main())
