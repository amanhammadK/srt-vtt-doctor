"""Command-line interface for srt-vtt-doctor."""

from __future__ import annotations

import argparse
import json
import sys
from collections.abc import Sequence
from pathlib import Path

from . import __version__
from .auditor import audit_document, compute_stats
from .exporter import export_transcript
from .fixer import convert_document, fix_document, shift_document
from .models import AuditConfig, FixConfig, SubtitleFormat
from .parser import load_subtitle, parse_subtitle, save_subtitle, serialize_subtitle
from .reporter import format_audit_report, format_fix_summary, format_stats
from .timestamps import parse_offset


def _resolve_input_format(raw: str | None) -> SubtitleFormat | None:
    if raw is None:
        return None
    return SubtitleFormat(raw.lower())


def _load_input(path_arg: str, fmt_arg: str | None = None):
    fmt = _resolve_input_format(fmt_arg)
    if path_arg == "-":
        text = sys.stdin.read()
        return parse_subtitle(text, fmt=fmt, source_path="<stdin>")
    return load_subtitle(path_arg, fmt=fmt)


def _infer_target_format(
    output_path: str | None, explicit_to: str | None, source_fmt: SubtitleFormat
) -> SubtitleFormat:
    if explicit_to:
        return SubtitleFormat(explicit_to.lower())
    if output_path:
        suffix = Path(output_path).suffix.lower()
        if suffix == ".srt":
            return SubtitleFormat.SRT
        if suffix == ".vtt":
            return SubtitleFormat.VTT
    return SubtitleFormat.VTT if source_fmt == SubtitleFormat.SRT else SubtitleFormat.SRT


def _cmd_audit(args: argparse.Namespace) -> int:
    doc = _load_input(args.input, args.input_format)
    config = AuditConfig(
        max_cps=args.max_cps,
        max_line_length=args.max_line_length,
        max_lines=args.max_lines,
        min_duration_ms=args.min_duration_ms,
        max_duration_ms=args.max_duration_ms,
    )
    report = audit_document(doc, config=config)
    sys.stdout.write(format_audit_report(report, as_json=args.json))

    if report.error_count > 0:
        return 1
    if args.strict and report.warning_count > 0:
        return 1
    return 0


def _cmd_fix(args: argparse.Namespace) -> int:
    if args.in_place and args.input == "-":
        raise ValueError("--in-place cannot be used when reading from stdin ('-').")
    if args.in_place and args.output:
        raise ValueError("Specify either --output or --in-place, not both.")

    doc = _load_input(args.input, args.input_format)
    config = FixConfig(
        drop_empty=not args.keep_empty,
        fix_inverted=True,
        sort_cues=not args.no_sort,
        fix_overlaps=not args.no_fix_overlaps,
        overlap_gap_ms=args.gap_ms,
        min_duration_ms=args.min_duration_ms,
        max_duration_ms=args.max_duration_ms,
        max_cps=args.max_cps,
        extend_high_cps=not args.no_extend_cps,
        wrap_lines=not args.no_wrap,
        max_line_length=args.max_line_length,
        max_lines=args.max_lines,
        renumber=True,
    )
    fixed_doc, summary = fix_document(doc, config=config)

    target_fmt = _resolve_input_format(args.target_format) or fixed_doc.format
    if target_fmt != fixed_doc.format:
        fixed_doc = convert_document(fixed_doc, target_fmt)

    output_path: str | None = args.input if args.in_place else args.output
    if output_path:
        save_subtitle(fixed_doc, output_path, target_format=target_fmt)
        if not args.quiet:
            sys.stdout.write(
                format_fix_summary(summary, output_path=output_path, as_json=args.json)
            )
    else:
        sys.stdout.write(serialize_subtitle(fixed_doc, target_format=target_fmt))
        if not args.quiet:
            sys.stderr.write(format_fix_summary(summary, output_path=None, as_json=args.json))

    return 0


def _cmd_shift(args: argparse.Namespace) -> int:
    if args.in_place and args.input == "-":
        raise ValueError("--in-place cannot be used when reading from stdin ('-').")
    if args.in_place and args.output:
        raise ValueError("Specify either --output or --in-place, not both.")

    offset_ms = parse_offset(args.offset)
    doc = _load_input(args.input, args.input_format)
    shifted_doc, shifted_count, clamped_count, dropped_count = shift_document(
        doc,
        offset_ms=offset_ms,
        drop_negative=args.drop_negative,
    )

    output_path: str | None = args.input if args.in_place else args.output
    payload = {
        "offset_ms": offset_ms,
        "shifted_cues": shifted_count,
        "clamped_cues": clamped_count,
        "dropped_cues": dropped_count,
        "final_cues": len(shifted_doc.cues),
        "output_path": output_path or "<stdout>",
    }

    if output_path:
        save_subtitle(shifted_doc, output_path)
        if not args.quiet:
            if args.json:
                sys.stdout.write(json.dumps(payload, indent=2) + "\n")
            else:
                sys.stdout.write(
                    f"Shifted {shifted_count} cues by {offset_ms:+d}ms -> {output_path} "
                    f"(clamped: {clamped_count}, dropped: {dropped_count})\n"
                )
    else:
        sys.stdout.write(serialize_subtitle(shifted_doc))
        if not args.quiet:
            if args.json:
                sys.stderr.write(json.dumps(payload, indent=2) + "\n")
            else:
                sys.stderr.write(
                    f"Shifted {shifted_count} cues by {offset_ms:+d}ms "
                    f"(clamped: {clamped_count}, dropped: {dropped_count})\n"
                )

    return 0


def _cmd_convert(args: argparse.Namespace) -> int:
    doc = _load_input(args.input, args.input_format)
    target_fmt = _infer_target_format(args.output, args.to, doc.format)
    converted = convert_document(doc, target_format=target_fmt, strip_tags=args.strip_tags)

    if args.output:
        save_subtitle(converted, args.output, target_format=target_fmt)
        if not args.quiet:
            sys.stdout.write(
                f"Converted {doc.format.value.upper()} -> {target_fmt.value.upper()} "
                f"({len(converted.cues)} cues) -> {args.output}\n"
            )
    else:
        sys.stdout.write(serialize_subtitle(converted, target_format=target_fmt))

    return 0


def _cmd_export(args: argparse.Namespace) -> int:
    doc = _load_input(args.input, args.input_format)
    merge_gap_ms = parse_offset(args.merge_gap)
    if merge_gap_ms < 0:
        raise ValueError("--merge-gap must be non-negative.")

    fmt = args.format
    if fmt is None and args.output:
        suffix = Path(args.output).suffix.lower()
        fmt = "txt" if suffix == ".txt" else "md"
    fmt = fmt or "md"

    transcript = export_transcript(
        doc,
        fmt=fmt,
        timestamps=args.timestamps,
        merge_speakers=not args.no_merge_speakers,
        merge_gap_ms=merge_gap_ms,
        title=args.title,
    )

    if args.output:
        Path(args.output).write_text(transcript, encoding="utf-8")
        if not args.quiet:
            sys.stdout.write(f"Exported {fmt.upper()} transcript -> {args.output}\n")
    else:
        sys.stdout.write(transcript)

    return 0


def _cmd_stats(args: argparse.Namespace) -> int:
    doc = _load_input(args.input, args.input_format)
    stats = compute_stats(doc)
    sys.stdout.write(format_stats(stats, source_path=doc.source_path, as_json=args.json))
    return 0


def build_parser() -> argparse.ArgumentParser:
    """Build the top-level CLI argument parser."""
    parser = argparse.ArgumentParser(
        prog="srt-vtt-doctor",
        description=(
            "SRT and WebVTT subtitle validator, overlap fixer, reading-speed (CPS) auditor, "
            "time-shifter, format converter, and speaker-merged transcript exporter."
        ),
    )
    parser.add_argument("--version", action="version", version=f"%(prog)s {__version__}")

    subparsers = parser.add_subparsers(dest="command", required=True)

    # audit
    p_audit = subparsers.add_parser(
        "audit",
        aliases=["check"],
        help="Validate subtitle timing, numbering, CPS reading speed, and line lengths.",
    )
    p_audit.add_argument("input", help="Path to .srt or .vtt file (or '-' for stdin).")
    p_audit.add_argument("--input-format", choices=["srt", "vtt"], help="Override input format.")
    p_audit.add_argument(
        "--max-cps", type=float, default=20.0, help="Maximum CPS threshold (default: 20.0)."
    )
    p_audit.add_argument(
        "--max-line-length", type=int, default=42, help="Max visible chars per line (default: 42)."
    )
    p_audit.add_argument("--max-lines", type=int, default=2, help="Max lines per cue (default: 2).")
    p_audit.add_argument(
        "--min-duration-ms", type=int, default=500, help="Min cue duration in ms (default: 500)."
    )
    p_audit.add_argument(
        "--max-duration-ms", type=int, default=7000, help="Max cue duration in ms (default: 7000)."
    )
    p_audit.add_argument(
        "--strict", action="store_true", help="Exit 1 on warnings as well as errors."
    )
    p_audit.add_argument("--json", action="store_true", help="Emit structured JSON report.")
    p_audit.set_defaults(func=_cmd_audit)

    # fix
    p_fix = subparsers.add_parser(
        "fix",
        help=(
            "Repair overlaps, inverted times, empty cues, high CPS, overlong lines, and numbering."
        ),
    )
    p_fix.add_argument("input", help="Path to .srt or .vtt file (or '-' for stdin).")
    p_fix.add_argument("-o", "--output", help="Output subtitle file path (defaults to stdout).")
    p_fix.add_argument("--in-place", action="store_true", help="Overwrite the input file in place.")
    p_fix.add_argument("--input-format", choices=["srt", "vtt"], help="Override input format.")
    p_fix.add_argument(
        "--format", dest="target_format", choices=["srt", "vtt"], help="Output format override."
    )
    p_fix.add_argument(
        "--gap-ms",
        type=int,
        default=0,
        help="Minimum gap in ms between adjacent cues (default: 0).",
    )
    p_fix.add_argument(
        "--max-cps",
        type=float,
        default=20.0,
        help="Target max CPS when extending cues (default: 20.0).",
    )
    p_fix.add_argument(
        "--max-line-length", type=int, default=42, help="Target max chars per line (default: 42)."
    )
    p_fix.add_argument(
        "--max-lines", type=int, default=2, help="Target max lines per cue (default: 2)."
    )
    p_fix.add_argument(
        "--min-duration-ms",
        type=int,
        default=500,
        help="Min cue duration when expanding zero-duration cues.",
    )
    p_fix.add_argument(
        "--max-duration-ms",
        type=int,
        default=7000,
        help="Max cue duration when extending high-CPS cues.",
    )
    p_fix.add_argument(
        "--keep-empty", action="store_true", help="Preserve empty cues instead of dropping them."
    )
    p_fix.add_argument("--no-sort", action="store_true", help="Do not reorder out-of-order cues.")
    p_fix.add_argument(
        "--no-fix-overlaps", action="store_true", help="Do not trim overlapping cues."
    )
    p_fix.add_argument(
        "--no-extend-cps",
        action="store_true",
        help="Do not extend high-CPS cues into silence gaps.",
    )
    p_fix.add_argument("--no-wrap", action="store_true", help="Do not wrap overlong lines.")
    p_fix.add_argument("--json", action="store_true", help="Emit repair summary as JSON.")
    p_fix.add_argument("-q", "--quiet", action="store_true", help="Suppress summary output.")
    p_fix.set_defaults(func=_cmd_fix)

    # shift
    p_shift = subparsers.add_parser(
        "shift",
        help="Shift all subtitle timestamps by a signed offset (e.g. +1500ms, -2.5s).",
    )
    p_shift.add_argument("input", help="Path to .srt or .vtt file (or '-' for stdin).")
    p_shift.add_argument(
        "--offset",
        required=True,
        help="Signed shift offset (e.g. +1500ms, -500ms, +1.5s, -00:00:02.000).",
    )
    p_shift.add_argument("-o", "--output", help="Output subtitle file path (defaults to stdout).")
    p_shift.add_argument(
        "--in-place", action="store_true", help="Overwrite the input file in place."
    )
    p_shift.add_argument("--input-format", choices=["srt", "vtt"], help="Override input format.")
    p_shift.add_argument(
        "--drop-negative",
        action="store_true",
        help="Drop cues whose shifted end time falls at or below 0ms instead of clamping.",
    )
    p_shift.add_argument("--json", action="store_true", help="Emit shift summary as JSON.")
    p_shift.add_argument("-q", "--quiet", action="store_true", help="Suppress summary output.")
    p_shift.set_defaults(func=_cmd_shift)

    # convert
    p_convert = subparsers.add_parser(
        "convert",
        help="Convert losslessly between SRT and WebVTT formats.",
    )
    p_convert.add_argument("input", help="Path to .srt or .vtt file (or '-' for stdin).")
    p_convert.add_argument("-o", "--output", help="Output file path (defaults to stdout).")
    p_convert.add_argument(
        "--to",
        choices=["srt", "vtt"],
        help="Target format (inferred from output extension if omitted).",
    )
    p_convert.add_argument("--input-format", choices=["srt", "vtt"], help="Override input format.")
    p_convert.add_argument(
        "--strip-tags", action="store_true", help="Strip inline HTML/WebVTT formatting tags."
    )
    p_convert.add_argument("-q", "--quiet", action="store_true", help="Suppress status output.")
    p_convert.set_defaults(func=_cmd_convert)

    # export
    p_export = subparsers.add_parser(
        "export",
        help="Export a speaker-merged Markdown or plain text transcript.",
    )
    p_export.add_argument("input", help="Path to .srt or .vtt file (or '-' for stdin).")
    p_export.add_argument("-o", "--output", help="Output transcript path (defaults to stdout).")
    p_export.add_argument(
        "--format", choices=["md", "txt"], help="Output format: md or txt (default: md)."
    )
    p_export.add_argument("--input-format", choices=["srt", "vtt"], help="Override input format.")
    p_export.add_argument(
        "--timestamps", action="store_true", help="Include [HH:MM:SS] start timestamps per segment."
    )
    p_export.add_argument(
        "--merge-gap",
        default="2000ms",
        help=(
            "Max silence gap between consecutive cues from the same speaker to merge "
            "(default: 2000ms)."
        ),
    )
    p_export.add_argument(
        "--no-merge-speakers",
        action="store_true",
        help="Emit each cue separately without merging consecutive same-speaker cues.",
    )
    p_export.add_argument("--title", help="Optional transcript heading/title.")
    p_export.add_argument("-q", "--quiet", action="store_true", help="Suppress status output.")
    p_export.set_defaults(func=_cmd_export)

    # stats
    p_stats = subparsers.add_parser(
        "stats",
        help="Print cue count, duration, reading-speed (CPS), line-length, and speaker metrics.",
    )
    p_stats.add_argument("input", help="Path to .srt or .vtt file (or '-' for stdin).")
    p_stats.add_argument("--input-format", choices=["srt", "vtt"], help="Override input format.")
    p_stats.add_argument("--json", action="store_true", help="Emit stats as JSON.")
    p_stats.set_defaults(func=_cmd_stats)

    return parser


def _normalize_negative_offset_args(argv: Sequence[str]) -> list[str]:
    """Allow ``--offset -500ms`` without argparse treating ``-500ms`` as a flag."""
    normalized: list[str] = []
    idx = 0
    while idx < len(argv):
        token = argv[idx]
        if token == "--offset" and idx + 1 < len(argv):
            next_tok = argv[idx + 1]
            if (
                len(next_tok) >= 2
                and next_tok[0] == "-"
                and (next_tok[1].isdigit() or next_tok[1] == ".")
            ):
                normalized.append(f"--offset={next_tok}")
                idx += 2
                continue
        normalized.append(token)
        idx += 1
    return normalized


def main(argv: Sequence[str] | None = None) -> int:
    """CLI entrypoint returning an exit code."""
    parser = build_parser()
    raw_argv = list(sys.argv[1:] if argv is None else argv)
    args = parser.parse_args(_normalize_negative_offset_args(raw_argv))
    try:
        return int(args.func(args))
    except (FileNotFoundError, IsADirectoryError, PermissionError, OSError) as exc:
        sys.stderr.write(f"Error: {exc}\n")
        return 2
    except ValueError as exc:
        sys.stderr.write(f"Error: {exc}\n")
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
