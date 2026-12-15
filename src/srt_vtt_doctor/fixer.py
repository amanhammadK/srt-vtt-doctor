"""Subtitle repair, time-shifting, line wrapping, and format conversion."""

from __future__ import annotations

import math
import re

from .auditor import strip_formatting_tags, visible_cue_text, visible_line_length
from .models import Cue, FixConfig, FixSummary, SubtitleDocument, SubtitleFormat

_OUTER_VOICE_TAG_RE = re.compile(
    r"^(?P<open><v(?:\.[^>\s]+)*\s+[^>]+>)(?P<body>.*?)(?P<close></v>)?$",
    re.DOTALL | re.IGNORECASE,
)
_OUTER_STYLE_TAG_RE = re.compile(
    r"^(?P<open><(?P<tag>i|b|u)>)(?P<body>.*?)(?P<close></(?P=tag)>)$",
    re.DOTALL | re.IGNORECASE,
)


def _visible_len(text: str) -> int:
    return len(strip_formatting_tags(text))


def _tokenize_preserving_tags(text: str) -> list[str]:
    """Split text into whitespace-delimited tokens without breaking inside HTML/VTT tags."""
    tokens: list[str] = []
    buf: list[str] = []
    in_tag = False

    for ch in text:
        if ch == "<":
            in_tag = True
            buf.append(ch)
        elif ch == ">":
            in_tag = False
            buf.append(ch)
        elif ch.isspace() and not in_tag:
            if buf:
                tokens.append("".join(buf))
                buf = []
        else:
            buf.append(ch)

    if buf:
        tokens.append("".join(buf))
    return tokens


def _balance_two_lines(tokens: list[str], max_line_length: int) -> list[str] | None:
    """Try to split tokens into two balanced lines each <= max_line_length."""
    if len(tokens) < 2:
        return None

    best_split: tuple[int, list[str]] | None = None
    for split_idx in range(1, len(tokens)):
        left = " ".join(tokens[:split_idx])
        right = " ".join(tokens[split_idx:])
        left_len = _visible_len(left)
        right_len = _visible_len(right)
        if left_len <= max_line_length and right_len <= max_line_length:
            diff = abs(left_len - right_len)
            if best_split is None or diff < best_split[0]:
                best_split = (diff, [left, right])

    return best_split[1] if best_split is not None else None


def wrap_cue_lines(lines: list[str], max_line_length: int = 42, max_lines: int = 2) -> list[str]:
    """Wrap cue lines to respect max_line_length with balanced two-line splits."""
    non_empty = [line.strip() for line in lines if line.strip()]
    if not non_empty:
        return list(lines)

    already_ok = len(non_empty) <= max_lines and all(
        visible_line_length(line) <= max_line_length for line in non_empty
    )
    if already_ok:
        return list(lines)

    joined = " ".join(non_empty)
    prefix = ""
    suffix = ""

    voice_match = _OUTER_VOICE_TAG_RE.match(joined)
    if voice_match:
        prefix = voice_match.group("open")
        suffix = voice_match.group("close") or ""
        joined = voice_match.group("body").strip()
    else:
        style_match = _OUTER_STYLE_TAG_RE.match(joined)
        if style_match:
            prefix = style_match.group("open")
            suffix = style_match.group("close")
            joined = style_match.group("body").strip()

    tokens = _tokenize_preserving_tags(joined)
    if not tokens:
        return list(lines)

    # First try fitting onto a single line
    single = " ".join(tokens)
    if _visible_len(single) <= max_line_length:
        return [f"{prefix}{single}{suffix}"]

    # Next prefer a visually balanced two-line split
    if max_lines >= 2:
        balanced = _balance_two_lines(tokens, max_line_length)
        if balanced is not None:
            balanced[0] = f"{prefix}{balanced[0]}"
            balanced[-1] = f"{balanced[-1]}{suffix}"
            return balanced

    # Fallback: greedy word wrap respecting visible length
    wrapped: list[str] = []
    current_tokens: list[str] = []
    current_len = 0

    for tok in tokens:
        tok_len = _visible_len(tok)
        if not current_tokens:
            current_tokens.append(tok)
            current_len = tok_len
        elif current_len + 1 + tok_len <= max_line_length:
            current_tokens.append(tok)
            current_len += 1 + tok_len
        else:
            wrapped.append(" ".join(current_tokens))
            current_tokens = [tok]
            current_len = tok_len

    if current_tokens:
        wrapped.append(" ".join(current_tokens))

    wrapped[0] = f"{prefix}{wrapped[0]}"
    wrapped[-1] = f"{wrapped[-1]}{suffix}"
    return wrapped


def fix_document(
    doc: SubtitleDocument,
    config: FixConfig | None = None,
) -> tuple[SubtitleDocument, FixSummary]:
    """Repair timing, ordering, overlap, CPS, wrapping, and numbering issues."""
    cfg = config or FixConfig()
    fixed = doc.clone()
    summary = FixSummary(initial_cues=len(fixed.cues))

    # 1. Drop empty cues
    if cfg.drop_empty:
        kept: list[Cue] = []
        for cue in fixed.cues:
            if visible_cue_text(cue):
                kept.append(cue)
            else:
                summary.empty_dropped += 1
        fixed.cues = kept

    # 2. Clamp negative timestamps, swap inverted timestamps, expand zero-duration cues
    for cue in fixed.cues:
        if cue.start_ms < 0 or cue.end_ms < 0:
            cue.start_ms = max(0, cue.start_ms)
            cue.end_ms = max(0, cue.end_ms)
            summary.negative_clamped += 1

        if cfg.fix_inverted and cue.end_ms < cue.start_ms:
            cue.start_ms, cue.end_ms = cue.end_ms, cue.start_ms
            summary.inverted_swapped += 1

        if cue.end_ms == cue.start_ms:
            cue.end_ms = cue.start_ms + max(1, cfg.min_duration_ms)
            summary.zero_duration_expanded += 1

    # 3. Sort cues chronologically if out of order
    if cfg.sort_cues and len(fixed.cues) > 1:
        original_order = [id(c) for c in fixed.cues]
        fixed.cues.sort(key=lambda c: (c.start_ms, c.end_ms))
        if [id(c) for c in fixed.cues] != original_order:
            summary.reordered = True

    # 4. Resolve overlapping cues
    if cfg.fix_overlaps and len(fixed.cues) > 1:
        gap = max(0, cfg.overlap_gap_ms)
        for idx in range(len(fixed.cues) - 1):
            prev = fixed.cues[idx]
            curr = fixed.cues[idx + 1]
            if prev.end_ms > curr.start_ms - gap:
                target_end = curr.start_ms - gap
                if target_end > prev.start_ms:
                    prev.end_ms = target_end
                    summary.overlaps_fixed += 1
                elif curr.start_ms > prev.start_ms:
                    prev.end_ms = curr.start_ms
                    summary.overlaps_fixed += 1
                else:
                    # Identical start timestamps: split the shared interval cleanly
                    upper = max(prev.end_ms, curr.end_ms)
                    span = upper - prev.start_ms
                    if span >= 2:
                        midpoint = prev.start_ms + (span // 2)
                        prev.end_ms = max(prev.start_ms + 1, midpoint - gap)
                        curr.start_ms = max(prev.end_ms + gap, midpoint)
                        if curr.end_ms <= curr.start_ms:
                            curr.end_ms = curr.start_ms + max(1, cfg.min_duration_ms)
                    else:
                        prev.end_ms = prev.start_ms + 1
                        curr.start_ms = prev.end_ms + gap
                        curr.end_ms = curr.start_ms + max(1, cfg.min_duration_ms)
                    summary.overlaps_fixed += 1

    # 5. Extend high-CPS cues into available silence gap before next cue
    if cfg.extend_high_cps and cfg.max_cps > 0:
        gap = max(0, cfg.overlap_gap_ms)
        for idx, cue in enumerate(fixed.cues):
            visible = visible_cue_text(cue)
            if not visible or cue.duration_ms <= 0:
                continue
            cps = len(visible) / (cue.duration_ms / 1000.0)
            if cps > cfg.max_cps:
                needed_ms = math.ceil((len(visible) / cfg.max_cps) * 1000.0)
                capped_duration = min(needed_ms, cfg.max_duration_ms)
                desired_end = cue.start_ms + capped_duration
                if idx + 1 < len(fixed.cues):
                    max_end = fixed.cues[idx + 1].start_ms - gap
                    new_end = min(desired_end, max_end)
                else:
                    new_end = desired_end
                if new_end > cue.end_ms:
                    cue.end_ms = new_end
                    summary.cps_extended += 1

    # 6. Wrap overlong lines
    if cfg.wrap_lines:
        for cue in fixed.cues:
            wrapped = wrap_cue_lines(
                cue.lines,
                max_line_length=cfg.max_line_length,
                max_lines=cfg.max_lines,
            )
            if wrapped != cue.lines:
                cue.lines = wrapped
                summary.lines_wrapped += 1

    # 7. Renumber sequentially
    if cfg.renumber:
        changed_numbering = False
        for seq, cue in enumerate(fixed.cues, start=1):
            if cue.index != seq or (
                fixed.format == SubtitleFormat.SRT and cue.raw_number != str(seq)
            ):
                changed_numbering = True
            cue.index = seq
            if fixed.format == SubtitleFormat.SRT:
                cue.raw_number = str(seq)
        summary.renumbered = changed_numbering

    fixed.parse_issues = []
    summary.final_cues = len(fixed.cues)
    return fixed, summary


def shift_document(
    doc: SubtitleDocument,
    offset_ms: int,
    drop_negative: bool = False,
) -> tuple[SubtitleDocument, int, int, int]:
    """Shift all cue timestamps by ``offset_ms`` milliseconds.

    Returns ``(shifted_doc, shifted_count, clamped_count, dropped_count)``.
    """
    shifted = doc.clone()
    kept_cues: list[Cue] = []
    shifted_count = 0
    clamped_count = 0
    dropped_count = 0

    for cue in shifted.cues:
        new_start = cue.start_ms + offset_ms
        new_end = cue.end_ms + offset_ms
        shifted_count += 1

        if new_end <= 0:
            if drop_negative:
                dropped_count += 1
                continue
            duration = max(1, cue.duration_ms)
            cue.start_ms = 0
            cue.end_ms = duration
            clamped_count += 1
        elif new_start < 0:
            cue.start_ms = 0
            cue.end_ms = max(1, new_end)
            clamped_count += 1
        else:
            cue.start_ms = new_start
            cue.end_ms = new_end

        kept_cues.append(cue)

    for seq, cue in enumerate(kept_cues, start=1):
        cue.index = seq
        if shifted.format == SubtitleFormat.SRT:
            cue.raw_number = str(seq)

    shifted.cues = kept_cues
    return shifted, shifted_count, clamped_count, dropped_count


def convert_document(
    doc: SubtitleDocument,
    target_format: SubtitleFormat,
    strip_tags: bool = False,
) -> SubtitleDocument:
    """Convert a subtitle document losslessly between SRT and WebVTT."""
    converted = doc.clone()
    converted.format = target_format

    for seq, cue in enumerate(converted.cues, start=1):
        cue.index = seq
        if strip_tags:
            cue.lines = [strip_formatting_tags(line) for line in cue.lines]

        if target_format == SubtitleFormat.SRT:
            cue.raw_number = str(seq)
            cue.settings = ""
        else:
            cue.raw_number = None

    return converted
