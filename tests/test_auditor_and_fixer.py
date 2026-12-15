"""Tests for subtitle auditing, automatic fixing, time-shifting, and conversion."""

from __future__ import annotations

from srt_vtt_doctor import (
    AuditConfig,
    FixConfig,
    SubtitleFormat,
    audit_document,
    compute_cue_cps,
    convert_document,
    fix_document,
    parse_subtitle,
    serialize_subtitle,
    shift_document,
    wrap_cue_lines,
)


def test_audit_detects_all_major_defects() -> None:
    broken_srt = (
        "1\n"
        "00:00:05,000 --> 00:00:02,000\n"
        "Inverted timestamps.\n\n"
        "5\n"
        "00:00:04,000 --> 00:00:04,500\n"
        "Way too many characters packed inside half a second for comfortable reading.\n\n"
        "6\n"
        "00:00:04,200 --> 00:00:06,000\n"
        "Overlapping previous cue and line one\n"
        "Line two\n"
        "Line three\n\n"
        "7\n"
        "00:00:07,000 --> 00:00:08,000\n"
        "   <i>   </i>   \n\n"
        "8\n"
        "00:00:09,000 --> 00:00:09,000\n"
        "Zero duration cue\n"
    )
    doc = parse_subtitle(broken_srt)
    report = audit_document(doc, config=AuditConfig(max_cps=20.0, max_line_length=42, max_lines=2))
    codes = {d.code for d in report.diagnostics}

    assert not report.passed
    assert "INVERTED_TIMESTAMP" in codes
    assert "BROKEN_NUMBERING" in codes
    assert "HIGH_CPS" in codes
    assert "OVERLONG_LINE" in codes
    assert "OVERLAP" in codes
    assert "TOO_MANY_LINES" in codes
    assert "EMPTY_CUE" in codes
    assert "ZERO_DURATION" in codes


def test_audit_ignores_inline_tags_for_cps_and_line_length() -> None:
    vtt = (
        "WEBVTT\n\n00:00:01.000 --> 00:00:03.000\n<v Alice><i><b>Short visible line.</b></i></v>\n"
    )
    doc = parse_subtitle(vtt)
    cue = doc.cues[0]
    assert compute_cue_cps(cue) == len("Short visible line.") / 2.0

    report = audit_document(doc)
    assert report.passed
    assert report.warning_count == 0


def test_fix_document_repairs_defects_and_passes_reaudit() -> None:
    broken_srt = (
        "10\n"
        "00:00:06,000 --> 00:00:08,000\n"
        "Out of order cue placed first.\n\n"
        "2\n"
        "00:00:03,000 --> 00:00:01,000\n"
        "Inverted start and end timestamps.\n\n"
        "3\n"
        "00:00:02,500 --> 00:00:03,200\n"
        "This single line is intentionally longer than forty two characters and needs wrapping.\n\n"
        "4\n"
        "00:00:04,000 --> 00:00:04,500\n"
        "   \n"
    )
    doc = parse_subtitle(broken_srt)
    fixed, summary = fix_document(
        doc,
        config=FixConfig(
            overlap_gap_ms=50,
            max_cps=20.0,
            max_line_length=42,
            max_lines=2,
        ),
    )

    assert summary.initial_cues == 4
    assert summary.final_cues == 3
    assert summary.empty_dropped == 1
    assert summary.inverted_swapped == 1
    assert summary.reordered is True
    assert summary.overlaps_fixed >= 1
    assert summary.lines_wrapped == 1
    assert summary.renumbered is True

    # Verify strict chronological order with no overlaps
    for idx in range(len(fixed.cues) - 1):
        assert fixed.cues[idx].start_ms < fixed.cues[idx].end_ms
        assert fixed.cues[idx].end_ms <= fixed.cues[idx + 1].start_ms

    # Re-audit must have zero errors
    reaudit = audit_document(fixed)
    assert reaudit.error_count == 0
    assert all(d.code != "BROKEN_NUMBERING" for d in reaudit.diagnostics)
    assert all(d.code != "OVERLONG_LINE" for d in reaudit.diagnostics)


def test_fix_identical_start_timestamp_overlap() -> None:
    srt = (
        "1\n"
        "00:00:01,000 --> 00:00:04,000\n"
        "First simultaneous cue.\n\n"
        "2\n"
        "00:00:01,000 --> 00:00:05,000\n"
        "Second simultaneous cue.\n"
    )
    doc = parse_subtitle(srt)
    fixed, summary = fix_document(doc, config=FixConfig(overlap_gap_ms=10))
    assert summary.overlaps_fixed == 1
    assert fixed.cues[0].start_ms < fixed.cues[0].end_ms
    assert fixed.cues[0].end_ms <= fixed.cues[1].start_ms
    assert fixed.cues[1].start_ms < fixed.cues[1].end_ms


def test_fix_extends_high_cps_into_silence_gap() -> None:
    srt = (
        "1\n"
        "00:00:01,000 --> 00:00:02,000\n"
        "Forty characters in one single second!!.\n\n"
        "2\n"
        "00:00:06,000 --> 00:00:08,000\n"
        "Later cue.\n"
    )
    doc = parse_subtitle(srt)
    fixed, summary = fix_document(doc, config=FixConfig(max_cps=20.0, overlap_gap_ms=100))
    assert summary.cps_extended == 1
    assert fixed.cues[0].end_ms >= 3000
    assert fixed.cues[0].end_ms <= fixed.cues[1].start_ms - 100
    assert compute_cue_cps(fixed.cues[0]) <= 20.0


def test_wrap_cue_lines_balances_and_preserves_voice_tag() -> None:
    lines = ["<v Speaker>This subtitle sentence should split cleanly into two balanced lines.</v>"]
    wrapped = wrap_cue_lines(lines, max_line_length=42, max_lines=2)
    assert len(wrapped) == 2
    assert wrapped[0].startswith("<v Speaker>")
    assert wrapped[-1].endswith("</v>")
    assert abs(len(wrapped[0]) - len("<v Speaker>") - (len(wrapped[1]) - len("</v>"))) <= 12


def test_shift_document_positive_negative_and_drop() -> None:
    srt = (
        "1\n"
        "00:00:01,000 --> 00:00:02,000\n"
        "Opening line.\n\n"
        "2\n"
        "00:00:05,000 --> 00:00:07,000\n"
        "Second line.\n"
    )
    doc = parse_subtitle(srt)

    plus_doc, shifted, clamped, dropped = shift_document(doc, offset_ms=1500)
    assert (shifted, clamped, dropped) == (2, 0, 0)
    assert plus_doc.cues[0].start_ms == 2500
    assert plus_doc.cues[0].end_ms == 3500
    assert plus_doc.cues[1].start_ms == 6500

    clamped_doc, _, clamped_cnt, dropped_cnt = shift_document(
        doc, offset_ms=-3000, drop_negative=False
    )
    assert clamped_cnt == 1
    assert dropped_cnt == 0
    assert clamped_doc.cues[0].start_ms == 0
    assert clamped_doc.cues[0].end_ms == 1000
    assert clamped_doc.cues[1].start_ms == 2000

    dropped_doc, _, _, dropped_cnt2 = shift_document(doc, offset_ms=-3000, drop_negative=True)
    assert dropped_cnt2 == 1
    assert len(dropped_doc.cues) == 1
    assert dropped_doc.cues[0].raw_number == "1"
    assert dropped_doc.cues[0].start_ms == 2000


def test_convert_srt_vtt_lossless_and_strip_tags() -> None:
    srt = "1\n00:00:01,250 --> 00:00:03,750\n<i>Hello world</i>\nLine two\n"
    srt_doc = parse_subtitle(srt)
    vtt_doc = convert_document(srt_doc, SubtitleFormat.VTT)
    vtt_text = serialize_subtitle(vtt_doc)
    assert vtt_text.startswith("WEBVTT\n\n")
    assert "00:00:01.250 --> 00:00:03.750" in vtt_text

    back_to_srt = convert_document(parse_subtitle(vtt_text), SubtitleFormat.SRT)
    assert serialize_subtitle(back_to_srt) == srt

    stripped = convert_document(vtt_doc, SubtitleFormat.SRT, strip_tags=True)
    assert stripped.cues[0].lines == ["Hello world", "Line two"]
