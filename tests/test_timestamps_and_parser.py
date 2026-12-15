"""Tests for timestamp parsing, offset parsing, and SRT/WebVTT parsing & serialization."""

from __future__ import annotations

import pytest

from srt_vtt_doctor import (
    SubtitleFormat,
    detect_format,
    format_clock,
    format_timestamp,
    parse_offset,
    parse_subtitle,
    parse_timestamp,
    serialize_subtitle,
)


def test_parse_and_format_timestamps() -> None:
    assert parse_timestamp("00:01:02,345") == 62_345
    assert parse_timestamp("01:02:03.450") == 3_723_450
    assert parse_timestamp("02:05.5") == 125_500
    assert parse_timestamp("-00:00:01,250") == -1_250

    assert format_timestamp(62_345, SubtitleFormat.SRT) == "00:01:02,345"
    assert format_timestamp(62_345, SubtitleFormat.VTT) == "00:01:02.345"
    assert format_clock(3_723_450) == "01:02:03"


def test_parse_timestamp_invalid_values() -> None:
    with pytest.raises(ValueError):
        parse_timestamp("00:75:00,000")
    with pytest.raises(ValueError):
        parse_timestamp("not-a-timestamp")


def test_parse_offset_variants() -> None:
    assert parse_offset("+1500ms") == 1500
    assert parse_offset("-500ms") == -500
    assert parse_offset("250") == 250
    assert parse_offset("+1.5s") == 1500
    assert parse_offset("-2.25sec") == -2250
    assert parse_offset("+1.5m") == 90_000
    assert parse_offset("+00:01:02.500") == 62_500
    assert parse_offset("-00:00:01,200") == -1200

    with pytest.raises(ValueError):
        parse_offset("")
    with pytest.raises(ValueError):
        parse_offset("about 2 seconds")


def test_parse_srt_with_bom_crlf_and_malformed_block() -> None:
    raw = (
        "\ufeff1\r\n"
        "00:00:01,000 --> 00:00:03,000\r\n"
        "First line\r\n"
        "Second line\r\n"
        "\r\n"
        "broken stray text block\r\n"
        "\r\n"
        "00:00:04,000 --> 00:00:06,000\r\n"
        "Missing sequence number\r\n"
    )
    doc = parse_subtitle(raw)
    assert doc.format == SubtitleFormat.SRT
    assert len(doc.cues) == 2
    assert doc.cues[0].raw_number == "1"
    assert doc.cues[0].lines == ["First line", "Second line"]
    assert doc.cues[1].raw_number is None
    assert len(doc.parse_issues) == 1
    assert doc.parse_issues[0].code == "PARSE_WARNING"


def test_parse_and_serialize_webvtt_lossless_roundtrip() -> None:
    raw_vtt = (
        "WEBVTT - Demo Track\n\n"
        "STYLE\n"
        "::cue { color: white; }\n\n"
        "NOTE Generated for unit tests\n\n"
        "intro-1\n"
        "00:00:01.000 --> 00:00:03.500 align:start line:90%\n"
        "<v Alice>Welcome to the demo.</v>\n\n"
        "00:00:04.000 --> 00:00:06.250\n"
        "<i>Let us check every cue.</i>\n"
    )
    assert detect_format(raw_vtt) == SubtitleFormat.VTT
    doc = parse_subtitle(raw_vtt)
    assert doc.format == SubtitleFormat.VTT
    assert doc.header_text == "- Demo Track"
    assert len(doc.preamble_blocks) == 2
    assert len(doc.cues) == 2
    assert doc.cues[0].identifier == "intro-1"
    assert doc.cues[0].settings == "align:start line:90%"

    re_serialized = serialize_subtitle(doc)
    reparsed = parse_subtitle(re_serialized, fmt=SubtitleFormat.VTT)
    assert reparsed.header_text == doc.header_text
    assert reparsed.preamble_blocks == doc.preamble_blocks
    assert [(c.start_ms, c.end_ms, c.lines, c.identifier, c.settings) for c in reparsed.cues] == [
        (c.start_ms, c.end_ms, c.lines, c.identifier, c.settings) for c in doc.cues
    ]
