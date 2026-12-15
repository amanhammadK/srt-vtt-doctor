"""Core data models for srt-vtt-doctor."""

from __future__ import annotations

from dataclasses import dataclass, field
from enum import Enum
from typing import Any


class SubtitleFormat(str, Enum):
    """Supported subtitle container formats."""

    SRT = "srt"
    VTT = "vtt"


class Severity(str, Enum):
    """Severity level for subtitle diagnostics."""

    ERROR = "error"
    WARNING = "warning"


@dataclass
class Cue:
    """Single subtitle cue with timing, text lines, and format metadata."""

    index: int
    start_ms: int
    end_ms: int
    lines: list[str] = field(default_factory=list)
    identifier: str | None = None
    settings: str = ""
    raw_number: str | None = None
    line_number: int | None = None

    @property
    def duration_ms(self) -> int:
        """Cue duration in milliseconds (may be <= 0 on malformed cues)."""
        return self.end_ms - self.start_ms

    @property
    def text(self) -> str:
        """Cue text joined with newline characters."""
        return "\n".join(self.lines)

    def clone(self) -> Cue:
        """Return a deep copy of this cue."""
        return Cue(
            index=self.index,
            start_ms=self.start_ms,
            end_ms=self.end_ms,
            lines=list(self.lines),
            identifier=self.identifier,
            settings=self.settings,
            raw_number=self.raw_number,
            line_number=self.line_number,
        )


@dataclass
class Diagnostic:
    """Single validation finding emitted during parsing or auditing."""

    code: str
    severity: Severity
    message: str
    cue_index: int | None = None
    line_number: int | None = None
    start_ms: int | None = None
    end_ms: int | None = None
    details: dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> dict[str, Any]:
        """Serialize diagnostic to a JSON-friendly dictionary."""
        data: dict[str, Any] = {
            "code": self.code,
            "severity": self.severity.value,
            "message": self.message,
        }
        if self.cue_index is not None:
            data["cue_index"] = self.cue_index
        if self.line_number is not None:
            data["line_number"] = self.line_number
        if self.start_ms is not None:
            data["start_ms"] = self.start_ms
        if self.end_ms is not None:
            data["end_ms"] = self.end_ms
        if self.details:
            data["details"] = self.details
        return data


@dataclass
class SubtitleDocument:
    """In-memory representation of an SRT or WebVTT document."""

    format: SubtitleFormat
    cues: list[Cue] = field(default_factory=list)
    header_text: str = ""
    preamble_blocks: list[str] = field(default_factory=list)
    parse_issues: list[Diagnostic] = field(default_factory=list)
    source_path: str | None = None

    def clone(self) -> SubtitleDocument:
        """Return a deep copy of this document."""
        return SubtitleDocument(
            format=self.format,
            cues=[cue.clone() for cue in self.cues],
            header_text=self.header_text,
            preamble_blocks=list(self.preamble_blocks),
            parse_issues=list(self.parse_issues),
            source_path=self.source_path,
        )


@dataclass
class AuditConfig:
    """Configurable thresholds for subtitle auditing."""

    max_cps: float = 20.0
    max_line_length: int = 42
    max_lines: int = 2
    min_duration_ms: int = 500
    max_duration_ms: int = 7000


@dataclass
class DocumentStats:
    """Summary metrics computed for a subtitle document."""

    format: SubtitleFormat
    cue_count: int
    total_duration_ms: int
    speech_duration_ms: int
    total_characters: int
    avg_cps: float
    max_cps: float
    max_line_length: int
    empty_cues: int
    overlap_count: int
    speakers: dict[str, int] = field(default_factory=dict)

    def to_dict(self) -> dict[str, Any]:
        """Serialize stats to a JSON-friendly dictionary."""
        return {
            "format": self.format.value,
            "cue_count": self.cue_count,
            "total_duration_ms": self.total_duration_ms,
            "speech_duration_ms": self.speech_duration_ms,
            "total_characters": self.total_characters,
            "avg_cps": round(self.avg_cps, 2),
            "max_cps": round(self.max_cps, 2),
            "max_line_length": self.max_line_length,
            "empty_cues": self.empty_cues,
            "overlap_count": self.overlap_count,
            "speakers": dict(self.speakers),
        }


@dataclass
class AuditReport:
    """Complete result of auditing a subtitle document."""

    source_path: str | None
    format: SubtitleFormat
    cue_count: int
    diagnostics: list[Diagnostic] = field(default_factory=list)
    stats: DocumentStats | None = None

    @property
    def error_count(self) -> int:
        return sum(1 for d in self.diagnostics if d.severity == Severity.ERROR)

    @property
    def warning_count(self) -> int:
        return sum(1 for d in self.diagnostics if d.severity == Severity.WARNING)

    @property
    def passed(self) -> bool:
        return self.error_count == 0

    def to_dict(self) -> dict[str, Any]:
        """Serialize report to a JSON-friendly dictionary."""
        return {
            "source_path": self.source_path,
            "format": self.format.value,
            "cue_count": self.cue_count,
            "error_count": self.error_count,
            "warning_count": self.warning_count,
            "passed": self.passed,
            "diagnostics": [d.to_dict() for d in self.diagnostics],
            "stats": self.stats.to_dict() if self.stats is not None else None,
        }


@dataclass
class FixConfig:
    """Configuration controlling automatic subtitle repair behavior."""

    drop_empty: bool = True
    fix_inverted: bool = True
    sort_cues: bool = True
    fix_overlaps: bool = True
    overlap_gap_ms: int = 0
    min_duration_ms: int = 500
    max_duration_ms: int = 7000
    max_cps: float = 20.0
    extend_high_cps: bool = True
    wrap_lines: bool = True
    max_line_length: int = 42
    max_lines: int = 2
    renumber: bool = True


@dataclass
class FixSummary:
    """Counts of repair actions applied to a subtitle document."""

    initial_cues: int = 0
    final_cues: int = 0
    empty_dropped: int = 0
    negative_clamped: int = 0
    inverted_swapped: int = 0
    zero_duration_expanded: int = 0
    reordered: bool = False
    overlaps_fixed: int = 0
    cps_extended: int = 0
    lines_wrapped: int = 0
    renumbered: bool = False

    def to_dict(self) -> dict[str, Any]:
        """Serialize summary to a JSON-friendly dictionary."""
        return {
            "initial_cues": self.initial_cues,
            "final_cues": self.final_cues,
            "empty_dropped": self.empty_dropped,
            "negative_clamped": self.negative_clamped,
            "inverted_swapped": self.inverted_swapped,
            "zero_duration_expanded": self.zero_duration_expanded,
            "reordered": self.reordered,
            "overlaps_fixed": self.overlaps_fixed,
            "cps_extended": self.cps_extended,
            "lines_wrapped": self.lines_wrapped,
            "renumbered": self.renumbered,
        }
