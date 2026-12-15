"""Human-readable and JSON output formatters for CLI reports."""

from __future__ import annotations

import json

from .models import AuditReport, DocumentStats, FixSummary, SubtitleFormat
from .timestamps import format_timestamp


def format_audit_report(report: AuditReport, as_json: bool = False) -> str:
    """Format an :class:`AuditReport` as text or JSON."""
    if as_json:
        return json.dumps(report.to_dict(), indent=2) + "\n"

    target = report.source_path or "<stdin>"
    status = "PASS" if report.passed else "FAIL"
    lines: list[str] = [
        f"[{status}] {target} ({report.format.value.upper()}, {report.cue_count} cues)",
        f"Errors: {report.error_count} | Warnings: {report.warning_count}",
    ]

    if report.diagnostics:
        lines.append("")
        for diag in report.diagnostics:
            loc_parts: list[str] = []
            if diag.cue_index is not None:
                loc_parts.append(f"cue #{diag.cue_index}")
            if diag.line_number is not None:
                loc_parts.append(f"line {diag.line_number}")
            if diag.start_ms is not None and diag.end_ms is not None:
                ts_start = format_timestamp(diag.start_ms, report.format)
                ts_end = format_timestamp(diag.end_ms, report.format)
                loc_parts.append(f"{ts_start} -> {ts_end}")

            location = f" ({', '.join(loc_parts)})" if loc_parts else ""
            lines.append(
                f"  {diag.severity.value.upper():7s} {diag.code:18s}{location}: {diag.message}"
            )
    else:
        lines.append("No issues detected.")

    return "\n".join(lines) + "\n"


def format_fix_summary(
    summary: FixSummary,
    output_path: str | None = None,
    as_json: bool = False,
) -> str:
    """Format a :class:`FixSummary` as text or JSON."""
    if as_json:
        payload = summary.to_dict()
        if output_path is not None:
            payload["output_path"] = output_path
        return json.dumps(payload, indent=2) + "\n"

    dest = output_path or "<stdout>"
    lines = [
        f"Repaired subtitles -> {dest}",
        f"  Cues: {summary.initial_cues} -> {summary.final_cues}",
        f"  Empty cues dropped: {summary.empty_dropped}",
        f"  Negative timestamps clamped: {summary.negative_clamped}",
        f"  Inverted timestamps swapped: {summary.inverted_swapped}",
        f"  Zero-duration cues expanded: {summary.zero_duration_expanded}",
        f"  Cues reordered: {'yes' if summary.reordered else 'no'}",
        f"  Overlaps fixed: {summary.overlaps_fixed}",
        f"  High-CPS cues extended: {summary.cps_extended}",
        f"  Cues line-wrapped: {summary.lines_wrapped}",
        f"  Renumbered: {'yes' if summary.renumbered else 'no'}",
    ]
    return "\n".join(lines) + "\n"


def format_stats(
    stats: DocumentStats,
    source_path: str | None = None,
    as_json: bool = False,
) -> str:
    """Format :class:`DocumentStats` as text or JSON."""
    if as_json:
        payload = stats.to_dict()
        if source_path is not None:
            payload["source_path"] = source_path
        return json.dumps(payload, indent=2) + "\n"

    target = source_path or "<stdin>"
    fmt = SubtitleFormat.VTT if stats.format == SubtitleFormat.VTT else SubtitleFormat.SRT
    lines = [
        f"Subtitle stats: {target} ({stats.format.value.upper()})",
        f"  Cues:            {stats.cue_count}",
        f"  Total span:      {format_timestamp(stats.total_duration_ms, fmt)}",
        f"  Speech duration: {format_timestamp(stats.speech_duration_ms, fmt)}",
        f"  Visible chars:   {stats.total_characters}",
        f"  Average CPS:     {stats.avg_cps:.2f}",
        f"  Peak CPS:        {stats.max_cps:.2f}",
        f"  Max line length: {stats.max_line_length}",
        f"  Empty cues:      {stats.empty_cues}",
        f"  Overlaps:        {stats.overlap_count}",
    ]
    if stats.speakers:
        lines.append("  Speakers:")
        for name, count in sorted(stats.speakers.items(), key=lambda item: (-item[1], item[0])):
            lines.append(f"    - {name}: {count} cues")

    return "\n".join(lines) + "\n"
