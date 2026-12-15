"""SRT and WebVTT parser and lossless serializer."""

from __future__ import annotations

import re
from pathlib import Path

from .models import Cue, Diagnostic, Severity, SubtitleDocument, SubtitleFormat
from .timestamps import format_timestamp, parse_timestamp

_TIMING_ARROW = "-->"
_VTT_HEADER_RE = re.compile(r"^WEBVTT(?:[ \t]+(?P<desc>.*))?$")
_VTT_BLOCK_PREFIXES = ("NOTE", "STYLE", "REGION")


def detect_format(text: str, path: str | Path | None = None) -> SubtitleFormat:
    """Infer whether subtitle content is WebVTT or SRT."""
    if path is not None:
        suffix = Path(path).suffix.lower()
        if suffix == ".vtt":
            return SubtitleFormat.VTT
        if suffix == ".srt":
            return SubtitleFormat.SRT

    cleaned = text.lstrip("\ufeff").lstrip()
    if cleaned.startswith("WEBVTT"):
        return SubtitleFormat.VTT
    return SubtitleFormat.SRT


def _split_blocks(normalized_text: str) -> list[tuple[int, list[str]]]:
    """Split normalized LF text into (start_line_number, lines) blocks."""
    lines = normalized_text.split("\n")
    blocks: list[tuple[int, list[str]]] = []
    current: list[str] = []
    start_line = 1

    for idx, line in enumerate(lines, start=1):
        if line.strip() == "":
            if current:
                blocks.append((start_line, current))
                current = []
        else:
            if not current:
                start_line = idx
            current.append(line)

    if current:
        blocks.append((start_line, current))

    return blocks


def _parse_timing_line(line: str) -> tuple[int, int, str]:
    """Parse ``start --> end [settings]`` into (start_ms, end_ms, settings)."""
    parts = line.split(_TIMING_ARROW, maxsplit=1)
    if len(parts) != 2:
        raise ValueError(f"Missing '-->' separator in timing line: {line!r}")

    left = parts[0].strip()
    right_tokens = parts[1].strip().split(None, maxsplit=1)
    if not right_tokens:
        raise ValueError(f"Missing end timestamp in timing line: {line!r}")

    start_ms = parse_timestamp(left)
    end_ms = parse_timestamp(right_tokens[0])
    settings = right_tokens[1].strip() if len(right_tokens) > 1 else ""
    return start_ms, end_ms, settings


def parse_subtitle(
    text: str,
    fmt: SubtitleFormat | None = None,
    source_path: str | None = None,
) -> SubtitleDocument:
    """Parse SRT or WebVTT text into a :class:`SubtitleDocument`."""
    resolved_fmt = fmt or detect_format(text, source_path)
    normalized = text.lstrip("\ufeff").replace("\r\n", "\n").replace("\r", "\n")
    blocks = _split_blocks(normalized)

    doc = SubtitleDocument(format=resolved_fmt, source_path=source_path)

    if not blocks:
        if resolved_fmt == SubtitleFormat.VTT:
            doc.parse_issues.append(
                Diagnostic(
                    code="PARSE_WARNING",
                    severity=Severity.WARNING,
                    message="WebVTT file is empty and missing required WEBVTT header.",
                    line_number=1,
                )
            )
        return doc

    block_start_idx = 0
    if resolved_fmt == SubtitleFormat.VTT:
        first_line_num, first_lines = blocks[0]
        header_match = _VTT_HEADER_RE.match(first_lines[0].strip())
        if header_match:
            doc.header_text = (header_match.group("desc") or "").strip()
            if len(first_lines) > 1:
                # Preserve any extra header metadata lines attached to the header block
                extra = "\n".join(first_lines[1:]).strip()
                if extra:
                    doc.preamble_blocks.append(extra)
            block_start_idx = 1
        else:
            doc.parse_issues.append(
                Diagnostic(
                    code="PARSE_WARNING",
                    severity=Severity.WARNING,
                    message="WebVTT file does not start with a 'WEBVTT' header line.",
                    line_number=first_line_num,
                )
            )

    cue_counter = 0
    for block_line_num, block_lines in blocks[block_start_idx:]:
        if resolved_fmt == SubtitleFormat.VTT:
            first_stripped = block_lines[0].strip()
            if any(
                first_stripped == prefix or first_stripped.startswith(f"{prefix} ")
                for prefix in _VTT_BLOCK_PREFIXES
            ) and not any(_TIMING_ARROW in ln for ln in block_lines[:2]):
                doc.preamble_blocks.append("\n".join(block_lines))
                continue

        timing_idx: int | None = None
        for idx, candidate in enumerate(block_lines):
            if _TIMING_ARROW in candidate:
                timing_idx = idx
                break

        if timing_idx is None:
            doc.parse_issues.append(
                Diagnostic(
                    code="PARSE_WARNING",
                    severity=Severity.WARNING,
                    message=(
                        f"Skipping malformed block without timing line at line {block_line_num}."
                    ),
                    line_number=block_line_num,
                )
            )
            continue

        raw_number: str | None = None
        identifier: str | None = None

        if timing_idx == 1:
            header_val = block_lines[0].strip()
            if resolved_fmt == SubtitleFormat.SRT:
                raw_number = header_val
            else:
                identifier = header_val
        elif timing_idx > 1:
            doc.parse_issues.append(
                Diagnostic(
                    code="PARSE_WARNING",
                    severity=Severity.WARNING,
                    message=(
                        f"Unexpected extra lines before timestamp at line {block_line_num}; "
                        "using last line before timing."
                    ),
                    line_number=block_line_num,
                )
            )
            header_val = block_lines[timing_idx - 1].strip()
            if resolved_fmt == SubtitleFormat.SRT:
                raw_number = header_val
            else:
                identifier = header_val

        timing_line = block_lines[timing_idx]
        try:
            start_ms, end_ms, settings = _parse_timing_line(timing_line)
        except ValueError as exc:
            doc.parse_issues.append(
                Diagnostic(
                    code="PARSE_WARNING",
                    severity=Severity.WARNING,
                    message=f"Failed to parse timing at line {block_line_num + timing_idx}: {exc}",
                    line_number=block_line_num + timing_idx,
                )
            )
            continue

        cue_counter += 1
        cue_lines = block_lines[timing_idx + 1 :]
        doc.cues.append(
            Cue(
                index=cue_counter,
                start_ms=start_ms,
                end_ms=end_ms,
                lines=cue_lines,
                identifier=identifier,
                settings=settings,
                raw_number=raw_number,
                line_number=block_line_num,
            )
        )

    return doc


def load_subtitle(path: str | Path, fmt: SubtitleFormat | None = None) -> SubtitleDocument:
    """Read and parse a subtitle file from disk."""
    file_path = Path(path)
    text = file_path.read_text(encoding="utf-8")
    return parse_subtitle(text, fmt=fmt, source_path=str(file_path))


def serialize_subtitle(
    doc: SubtitleDocument,
    target_format: SubtitleFormat | None = None,
) -> str:
    """Serialize a :class:`SubtitleDocument` to SRT or WebVTT text."""
    fmt = target_format or doc.format
    chunks: list[str] = []

    if fmt == SubtitleFormat.VTT:
        header = f"WEBVTT {doc.header_text}".rstrip() if doc.header_text else "WEBVTT"
        chunks.append(header)
        for block in doc.preamble_blocks:
            stripped = block.strip()
            if stripped:
                chunks.append(stripped)

    for seq, cue in enumerate(doc.cues, start=1):
        start_str = format_timestamp(cue.start_ms, fmt)
        end_str = format_timestamp(cue.end_ms, fmt)
        cue_lines: list[str] = []

        if fmt == SubtitleFormat.SRT:
            cue_lines.append(str(seq))
            cue_lines.append(f"{start_str} --> {end_str}")
        else:
            if cue.identifier:
                cue_lines.append(cue.identifier)
            timing = f"{start_str} --> {end_str}"
            if cue.settings:
                timing = f"{timing} {cue.settings}"
            cue_lines.append(timing)

        cue_lines.extend(cue.lines)
        chunks.append("\n".join(cue_lines))

    if not chunks:
        return ""
    return "\n\n".join(chunks) + "\n"


def save_subtitle(
    doc: SubtitleDocument,
    path: str | Path,
    target_format: SubtitleFormat | None = None,
) -> None:
    """Serialize and write a subtitle document to disk as UTF-8."""
    file_path = Path(path)
    content = serialize_subtitle(doc, target_format=target_format)
    file_path.write_text(content, encoding="utf-8")
