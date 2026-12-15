"""Speaker-merged Markdown and plain text transcript exporter."""

from __future__ import annotations

from dataclasses import dataclass

from .auditor import extract_cue_speaker, visible_cue_text
from .models import SubtitleDocument
from .timestamps import format_clock


@dataclass
class TranscriptSegment:
    """One merged paragraph in an exported transcript."""

    speaker: str | None
    start_ms: int
    end_ms: int
    text: str


def build_transcript_segments(
    doc: SubtitleDocument,
    merge_speakers: bool = True,
    merge_gap_ms: int = 2000,
) -> list[TranscriptSegment]:
    """Group subtitle cues into speaker-merged transcript segments."""
    segments: list[TranscriptSegment] = []

    for cue in doc.cues:
        speaker, cleaned_text = extract_cue_speaker(cue)
        if not cleaned_text:
            cleaned_text = visible_cue_text(cue)
        if not cleaned_text:
            continue

        if (
            merge_speakers
            and segments
            and segments[-1].speaker == speaker
            and (cue.start_ms - segments[-1].end_ms) <= merge_gap_ms
        ):
            prev = segments[-1]
            prev.text = _join_text(prev.text, cleaned_text)
            prev.end_ms = max(prev.end_ms, cue.end_ms)
        else:
            segments.append(
                TranscriptSegment(
                    speaker=speaker,
                    start_ms=cue.start_ms,
                    end_ms=cue.end_ms,
                    text=cleaned_text,
                )
            )

    return segments


def _join_text(left: str, right: str) -> str:
    """Join two dialogue fragments cleanly without duplicate spaces."""
    left_s = left.rstrip()
    right_s = right.lstrip()
    if not left_s:
        return right_s
    if not right_s:
        return left_s
    if left_s.endswith("-"):
        return f"{left_s}{right_s}"
    return f"{left_s} {right_s}"


def export_transcript(
    doc: SubtitleDocument,
    fmt: str = "md",
    *,
    timestamps: bool = False,
    merge_speakers: bool = True,
    merge_gap_ms: int = 2000,
    title: str | None = None,
) -> str:
    """Export a subtitle document as a clean Markdown or plain text transcript."""
    normalized_fmt = fmt.lower().strip()
    if normalized_fmt in {"markdown", "md"}:
        normalized_fmt = "md"
    elif normalized_fmt in {"text", "txt"}:
        normalized_fmt = "txt"
    else:
        raise ValueError(f"Unsupported export format {fmt!r}. Choose 'md' or 'txt'.")

    segments = build_transcript_segments(
        doc,
        merge_speakers=merge_speakers,
        merge_gap_ms=merge_gap_ms,
    )

    blocks: list[str] = []
    if title:
        if normalized_fmt == "md":
            blocks.append(f"# {title.strip()}")
        else:
            blocks.append(title.strip())

    for seg in segments:
        ts_prefix = f"[{format_clock(seg.start_ms)}]" if timestamps else ""
        if normalized_fmt == "md":
            if seg.speaker and ts_prefix:
                blocks.append(f"**{seg.speaker}** `{ts_prefix}`\n{seg.text}")
            elif seg.speaker:
                blocks.append(f"**{seg.speaker}:** {seg.text}")
            elif ts_prefix:
                blocks.append(f"`{ts_prefix}` {seg.text}")
            else:
                blocks.append(seg.text)
        else:
            if seg.speaker and ts_prefix:
                blocks.append(f"{ts_prefix} {seg.speaker}: {seg.text}")
            elif seg.speaker:
                blocks.append(f"{seg.speaker}: {seg.text}")
            elif ts_prefix:
                blocks.append(f"{ts_prefix} {seg.text}")
            else:
                blocks.append(seg.text)

    if not blocks:
        return ""
    return "\n\n".join(blocks) + "\n"
