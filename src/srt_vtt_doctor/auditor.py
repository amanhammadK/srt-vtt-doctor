"""Subtitle validation, CPS auditing, and statistics engine."""

from __future__ import annotations

import re

from .models import (
    AuditConfig,
    AuditReport,
    Cue,
    Diagnostic,
    DocumentStats,
    Severity,
    SubtitleDocument,
    SubtitleFormat,
)

# Matches WebVTT / SRT inline tags like <i>, </b>, <v Alice>, <c.yellow>, <00:01:02.000>
_HTML_TAG_RE = re.compile(r"</?[^>]+>")
# Matches ASS/SSA override tags like {\an8} or {\pos(100,200)}
_ASS_TAG_RE = re.compile(r"\{\\[^}]+\}")
# Matches WebVTT voice spans: <v Speaker Name> or <v.class Speaker Name>
_VTT_VOICE_RE = re.compile(r"<v(?:\.[^>\s]+)*\s+([^>]+)>", re.IGNORECASE)
# Matches SRT-style speaker prefixes: "Alice: Hello" or "[Alice] Hello"
_COLON_SPEAKER_RE = re.compile(r"^([A-Za-z][A-Za-z0-9 ._-]{0,30}):\s+(.+)$")
_BRACKET_SPEAKER_RE = re.compile(r"^\[([A-Za-z][A-Za-z0-9 ._-]{0,30})\]\s+(.+)$")


def strip_formatting_tags(text: str) -> str:
    """Remove HTML, WebVTT, and SSA/ASS inline tags to obtain visible text."""
    without_html = _HTML_TAG_RE.sub("", text)
    without_ass = _ASS_TAG_RE.sub("", without_html)
    return without_ass


def visible_line_length(line: str) -> int:
    """Count visible characters in a single subtitle line."""
    return len(strip_formatting_tags(line).strip())


def visible_cue_text(cue: Cue) -> str:
    """Return normalized visible text for a cue across all its lines."""
    cleaned_lines = [strip_formatting_tags(line).strip() for line in cue.lines]
    non_empty = [line for line in cleaned_lines if line]
    return " ".join(non_empty)


def compute_cue_cps(cue: Cue) -> float:
    """Compute characters per second (CPS) for a cue.

    Returns ``0.0`` when text is empty, and ``float('inf')`` when non-empty
    text has non-positive duration.
    """
    visible = visible_cue_text(cue)
    if not visible:
        return 0.0
    if cue.duration_ms <= 0:
        return float("inf")
    return len(visible) / (cue.duration_ms / 1000.0)


def extract_cue_speaker(cue: Cue) -> tuple[str | None, str]:
    """Extract an optional speaker label and cleaned dialogue text from a cue."""
    raw_joined = " ".join(line.strip() for line in cue.lines if line.strip()).strip()
    if not raw_joined:
        return None, ""

    voice_match = _VTT_VOICE_RE.search(raw_joined)
    if voice_match:
        speaker = voice_match.group(1).strip()
        cleaned = strip_formatting_tags(raw_joined)
        cleaned = re.sub(r"\s+", " ", cleaned).strip()
        return speaker, cleaned

    cleaned = strip_formatting_tags(raw_joined)
    cleaned = re.sub(r"\s+", " ", cleaned).strip()

    bracket_match = _BRACKET_SPEAKER_RE.match(cleaned)
    if bracket_match:
        return bracket_match.group(1).strip(), bracket_match.group(2).strip()

    colon_match = _COLON_SPEAKER_RE.match(cleaned)
    if colon_match:
        candidate = colon_match.group(1).strip()
        # Avoid false positives on URLs (http/https) or overly long clauses
        if candidate.lower() not in {"http", "https", "ftp", "mailto", "note"}:
            return candidate, colon_match.group(2).strip()

    return None, cleaned


def compute_stats(doc: SubtitleDocument) -> DocumentStats:
    """Compute summary metrics for a subtitle document."""
    cue_count = len(doc.cues)
    if cue_count == 0:
        return DocumentStats(
            format=doc.format,
            cue_count=0,
            total_duration_ms=0,
            speech_duration_ms=0,
            total_characters=0,
            avg_cps=0.0,
            max_cps=0.0,
            max_line_length=0,
            empty_cues=0,
            overlap_count=0,
            speakers={},
        )

    valid_starts = [c.start_ms for c in doc.cues if c.start_ms >= 0]
    valid_ends = [c.end_ms for c in doc.cues if c.end_ms >= 0]
    total_duration_ms = (max(valid_ends) - min(valid_starts)) if valid_starts and valid_ends else 0

    speech_duration_ms = 0
    total_chars = 0
    max_cps = 0.0
    max_line_len = 0
    empty_cues = 0
    overlap_count = 0
    speakers: dict[str, int] = {}

    for idx, cue in enumerate(doc.cues):
        visible = visible_cue_text(cue)
        if not visible:
            empty_cues += 1
        else:
            total_chars += len(visible)
            if cue.duration_ms > 0:
                speech_duration_ms += cue.duration_ms
                cps = len(visible) / (cue.duration_ms / 1000.0)
                if cps > max_cps:
                    max_cps = cps

        for line in cue.lines:
            line_len = visible_line_length(line)
            if line_len > max_line_len:
                max_line_len = line_len

        speaker, _ = extract_cue_speaker(cue)
        if speaker:
            speakers[speaker] = speakers.get(speaker, 0) + 1

        if idx > 0:
            prev = doc.cues[idx - 1]
            if cue.start_ms < prev.end_ms:
                overlap_count += 1

    avg_cps = (total_chars / (speech_duration_ms / 1000.0)) if speech_duration_ms > 0 else 0.0

    return DocumentStats(
        format=doc.format,
        cue_count=cue_count,
        total_duration_ms=max(0, total_duration_ms),
        speech_duration_ms=speech_duration_ms,
        total_characters=total_chars,
        avg_cps=avg_cps,
        max_cps=max_cps,
        max_line_length=max_line_len,
        empty_cues=empty_cues,
        overlap_count=overlap_count,
        speakers=speakers,
    )


def audit_document(
    doc: SubtitleDocument,
    config: AuditConfig | None = None,
) -> AuditReport:
    """Audit a subtitle document for structural, timing, and readability issues."""
    cfg = config or AuditConfig()
    diagnostics: list[Diagnostic] = list(doc.parse_issues)

    for expected_seq, cue in enumerate(doc.cues, start=1):
        # 1. Broken SRT numbering
        if doc.format == SubtitleFormat.SRT:
            if cue.raw_number is None:
                diagnostics.append(
                    Diagnostic(
                        code="BROKEN_NUMBERING",
                        severity=Severity.WARNING,
                        message=f"Cue {expected_seq} is missing its SRT sequence number.",
                        cue_index=expected_seq,
                        line_number=cue.line_number,
                        start_ms=cue.start_ms,
                        end_ms=cue.end_ms,
                        details={"expected": expected_seq, "actual": None},
                    )
                )
            elif cue.raw_number != str(expected_seq):
                diagnostics.append(
                    Diagnostic(
                        code="BROKEN_NUMBERING",
                        severity=Severity.WARNING,
                        message=(
                            f"Cue {expected_seq} has sequence number {cue.raw_number!r} "
                            f"(expected {expected_seq})."
                        ),
                        cue_index=expected_seq,
                        line_number=cue.line_number,
                        start_ms=cue.start_ms,
                        end_ms=cue.end_ms,
                        details={"expected": expected_seq, "actual": cue.raw_number},
                    )
                )

        # 2. Negative timestamps
        if cue.start_ms < 0 or cue.end_ms < 0:
            diagnostics.append(
                Diagnostic(
                    code="NEGATIVE_TIMESTAMP",
                    severity=Severity.ERROR,
                    message=(
                        f"Cue {expected_seq} has a negative timestamp "
                        f"({cue.start_ms}ms -> {cue.end_ms}ms)."
                    ),
                    cue_index=expected_seq,
                    line_number=cue.line_number,
                    start_ms=cue.start_ms,
                    end_ms=cue.end_ms,
                )
            )

        # 3. Inverted or zero-duration timestamps
        if cue.end_ms < cue.start_ms:
            diagnostics.append(
                Diagnostic(
                    code="INVERTED_TIMESTAMP",
                    severity=Severity.ERROR,
                    message=(
                        f"Cue {expected_seq} ends before it starts "
                        f"({cue.start_ms}ms > {cue.end_ms}ms)."
                    ),
                    cue_index=expected_seq,
                    line_number=cue.line_number,
                    start_ms=cue.start_ms,
                    end_ms=cue.end_ms,
                )
            )
        elif cue.end_ms == cue.start_ms:
            diagnostics.append(
                Diagnostic(
                    code="ZERO_DURATION",
                    severity=Severity.ERROR,
                    message=f"Cue {expected_seq} has zero duration ({cue.start_ms}ms).",
                    cue_index=expected_seq,
                    line_number=cue.line_number,
                    start_ms=cue.start_ms,
                    end_ms=cue.end_ms,
                )
            )

        # 4. Ordering & overlap checks against previous cue
        if expected_seq > 1:
            prev = doc.cues[expected_seq - 2]
            if cue.start_ms < prev.start_ms:
                diagnostics.append(
                    Diagnostic(
                        code="OUT_OF_ORDER",
                        severity=Severity.ERROR,
                        message=(
                            f"Cue {expected_seq} starts at {cue.start_ms}ms, earlier than "
                            f"previous cue {expected_seq - 1} ({prev.start_ms}ms)."
                        ),
                        cue_index=expected_seq,
                        line_number=cue.line_number,
                        start_ms=cue.start_ms,
                        end_ms=cue.end_ms,
                        details={"previous_start_ms": prev.start_ms},
                    )
                )
            elif cue.start_ms < prev.end_ms:
                overlap_ms = prev.end_ms - cue.start_ms
                diagnostics.append(
                    Diagnostic(
                        code="OVERLAP",
                        severity=Severity.ERROR,
                        message=(
                            f"Cue {expected_seq} overlaps previous cue {expected_seq - 1} "
                            f"by {overlap_ms}ms."
                        ),
                        cue_index=expected_seq,
                        line_number=cue.line_number,
                        start_ms=cue.start_ms,
                        end_ms=cue.end_ms,
                        details={"overlap_ms": overlap_ms, "previous_end_ms": prev.end_ms},
                    )
                )

        # 5. Empty cue check
        visible = visible_cue_text(cue)
        if not visible:
            diagnostics.append(
                Diagnostic(
                    code="EMPTY_CUE",
                    severity=Severity.WARNING,
                    message=f"Cue {expected_seq} has no visible text.",
                    cue_index=expected_seq,
                    line_number=cue.line_number,
                    start_ms=cue.start_ms,
                    end_ms=cue.end_ms,
                )
            )
            continue

        # 6. Duration bounds
        if 0 < cue.duration_ms < cfg.min_duration_ms:
            diagnostics.append(
                Diagnostic(
                    code="SHORT_DURATION",
                    severity=Severity.WARNING,
                    message=(
                        f"Cue {expected_seq} duration is {cue.duration_ms}ms "
                        f"(minimum {cfg.min_duration_ms}ms)."
                    ),
                    cue_index=expected_seq,
                    line_number=cue.line_number,
                    start_ms=cue.start_ms,
                    end_ms=cue.end_ms,
                    details={
                        "duration_ms": cue.duration_ms,
                        "min_duration_ms": cfg.min_duration_ms,
                    },
                )
            )
        elif cue.duration_ms > cfg.max_duration_ms:
            diagnostics.append(
                Diagnostic(
                    code="LONG_DURATION",
                    severity=Severity.WARNING,
                    message=(
                        f"Cue {expected_seq} duration is {cue.duration_ms}ms "
                        f"(maximum {cfg.max_duration_ms}ms)."
                    ),
                    cue_index=expected_seq,
                    line_number=cue.line_number,
                    start_ms=cue.start_ms,
                    end_ms=cue.end_ms,
                    details={
                        "duration_ms": cue.duration_ms,
                        "max_duration_ms": cfg.max_duration_ms,
                    },
                )
            )

        # 7. Reading speed (CPS)
        if cue.duration_ms > 0:
            cps = len(visible) / (cue.duration_ms / 1000.0)
            if cps > cfg.max_cps:
                diagnostics.append(
                    Diagnostic(
                        code="HIGH_CPS",
                        severity=Severity.WARNING,
                        message=(
                            f"Cue {expected_seq} reading speed is {cps:.1f} CPS "
                            f"(limit {cfg.max_cps:.1f} CPS, {len(visible)} chars in "
                            f"{cue.duration_ms}ms)."
                        ),
                        cue_index=expected_seq,
                        line_number=cue.line_number,
                        start_ms=cue.start_ms,
                        end_ms=cue.end_ms,
                        details={
                            "cps": round(cps, 2),
                            "max_cps": cfg.max_cps,
                            "characters": len(visible),
                            "duration_ms": cue.duration_ms,
                        },
                    )
                )

        # 8. Line count and line length
        non_empty_lines = [line for line in cue.lines if strip_formatting_tags(line).strip()]
        if len(non_empty_lines) > cfg.max_lines:
            diagnostics.append(
                Diagnostic(
                    code="TOO_MANY_LINES",
                    severity=Severity.WARNING,
                    message=(
                        f"Cue {expected_seq} has {len(non_empty_lines)} lines "
                        f"(maximum {cfg.max_lines})."
                    ),
                    cue_index=expected_seq,
                    line_number=cue.line_number,
                    start_ms=cue.start_ms,
                    end_ms=cue.end_ms,
                    details={"line_count": len(non_empty_lines), "max_lines": cfg.max_lines},
                )
            )

        for line_offset, line in enumerate(cue.lines, start=1):
            line_len = visible_line_length(line)
            if line_len > cfg.max_line_length:
                diagnostics.append(
                    Diagnostic(
                        code="OVERLONG_LINE",
                        severity=Severity.WARNING,
                        message=(
                            f"Cue {expected_seq} line {line_offset} is {line_len} chars "
                            f"(maximum {cfg.max_line_length})."
                        ),
                        cue_index=expected_seq,
                        line_number=cue.line_number,
                        start_ms=cue.start_ms,
                        end_ms=cue.end_ms,
                        details={
                            "line_offset": line_offset,
                            "length": line_len,
                            "max_line_length": cfg.max_line_length,
                        },
                    )
                )

    stats = compute_stats(doc)
    return AuditReport(
        source_path=doc.source_path,
        format=doc.format,
        cue_count=len(doc.cues),
        diagnostics=diagnostics,
        stats=stats,
    )
