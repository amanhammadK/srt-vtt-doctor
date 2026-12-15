"""srt-vtt-doctor: SRT and WebVTT validator, fixer, shifter, converter, and transcript exporter."""

from .auditor import audit_document, compute_cue_cps, compute_stats, strip_formatting_tags
from .exporter import TranscriptSegment, build_transcript_segments, export_transcript
from .fixer import convert_document, fix_document, shift_document, wrap_cue_lines
from .models import (
    AuditConfig,
    AuditReport,
    Cue,
    Diagnostic,
    DocumentStats,
    FixConfig,
    FixSummary,
    Severity,
    SubtitleDocument,
    SubtitleFormat,
)
from .parser import detect_format, load_subtitle, parse_subtitle, save_subtitle, serialize_subtitle
from .timestamps import format_clock, format_timestamp, parse_offset, parse_timestamp

__version__ = "0.1.0"

__all__ = [
    "__version__",
    "AuditConfig",
    "AuditReport",
    "Cue",
    "Diagnostic",
    "DocumentStats",
    "FixConfig",
    "FixSummary",
    "Severity",
    "SubtitleDocument",
    "SubtitleFormat",
    "TranscriptSegment",
    "audit_document",
    "build_transcript_segments",
    "compute_cue_cps",
    "compute_stats",
    "convert_document",
    "detect_format",
    "export_transcript",
    "fix_document",
    "format_clock",
    "format_timestamp",
    "load_subtitle",
    "parse_offset",
    "parse_subtitle",
    "parse_timestamp",
    "save_subtitle",
    "serialize_subtitle",
    "shift_document",
    "strip_formatting_tags",
    "wrap_cue_lines",
]
