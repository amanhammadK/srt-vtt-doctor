"""Tests for transcript exporter and end-to-end CLI subcommands."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from srt_vtt_doctor import export_transcript, parse_subtitle
from srt_vtt_doctor.cli import main


def test_export_transcript_merges_speakers_and_respects_gap() -> None:
    vtt = (
        "WEBVTT\n\n"
        "00:00:01.000 --> 00:00:03.000\n"
        "<v Alice>Hello everyone.</v>\n\n"
        "00:00:03.500 --> 00:00:05.000\n"
        "<v Alice>Thanks for joining today.</v>\n\n"
        "00:00:10.000 --> 00:00:12.000\n"
        "<v Alice>After a long pause, we continue.</v>\n\n"
        "00:00:12.500 --> 00:00:14.000\n"
        "<v Bob>Glad to be here.</v>\n"
    )
    doc = parse_subtitle(vtt)
    md = export_transcript(doc, fmt="md", timestamps=True, merge_gap_ms=2000, title="Sync Notes")

    assert md.startswith("# Sync Notes\n\n")
    assert "**Alice** `[00:00:01]`\nHello everyone. Thanks for joining today." in md
    assert "**Alice** `[00:00:10]`\nAfter a long pause, we continue." in md
    assert "**Bob** `[00:00:12]`\nGlad to be here." in md

    txt = export_transcript(doc, fmt="txt", timestamps=False, merge_gap_ms=2000)
    assert "Alice: Hello everyone. Thanks for joining today." in txt
    assert "Bob: Glad to be here." in txt


def test_export_transcript_srt_speakers_and_url_not_misclassified() -> None:
    srt = (
        "1\n"
        "00:00:01,000 --> 00:00:03,000\n"
        "[Host] Welcome back.\n\n"
        "2\n"
        "00:00:03,500 --> 00:00:05,000\n"
        "Host: Check https://example.com for docs.\n\n"
        "3\n"
        "00:00:06,000 --> 00:00:08,000\n"
        "https://example.com is live now.\n"
    )
    doc = parse_subtitle(srt)
    md = export_transcript(doc, fmt="md")
    assert "**Host:** Welcome back. Check https://example.com for docs." in md
    assert "\n\nhttps://example.com is live now.\n" in md


def test_cli_audit_exit_codes_and_json(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    clean_file = tmp_path / "clean.srt"
    clean_file.write_text(
        "1\n00:00:01,000 --> 00:00:03,000\nClean subtitle line.\n",
        encoding="utf-8",
    )
    assert main(["audit", str(clean_file)]) == 0
    out = capsys.readouterr().out
    assert "[PASS]" in out

    warn_file = tmp_path / "warn.srt"
    warn_file.write_text(
        "1\n00:00:01,000 --> 00:00:01,800\n"
        "This single line has way more than forty two characters inside it.\n",
        encoding="utf-8",
    )
    assert main(["audit", str(warn_file)]) == 0
    capsys.readouterr()
    assert main(["audit", str(warn_file), "--strict", "--json"]) == 1
    payload = json.loads(capsys.readouterr().out)
    assert payload["warning_count"] >= 2
    assert payload["error_count"] == 0

    err_file = tmp_path / "err.srt"
    err_file.write_text(
        "1\n00:00:01,000 --> 00:00:04,000\nFirst.\n\n2\n00:00:03,000 --> 00:00:05,000\nSecond.\n",
        encoding="utf-8",
    )
    assert main(["audit", str(err_file)]) == 1
    assert "OVERLAP" in capsys.readouterr().out

    assert main(["audit", str(tmp_path / "missing.srt")]) == 2
    assert "Error:" in capsys.readouterr().err


def test_cli_fix_shift_convert_export_stats(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    src = tmp_path / "sample.srt"
    src.write_text(
        "3\n"
        "00:00:01,000 --> 00:00:03,500\n"
        "Alice: First line.\n\n"
        "9\n"
        "00:00:03,000 --> 00:00:05,000\n"
        "Alice: Second line overlaps.\n",
        encoding="utf-8",
    )

    # fix
    fixed_path = tmp_path / "fixed.srt"
    assert main(["fix", str(src), "-o", str(fixed_path), "--json"]) == 0
    fix_json = json.loads(capsys.readouterr().out)
    assert fix_json["overlaps_fixed"] == 1
    assert fix_json["renumbered"] is True
    assert main(["audit", str(fixed_path)]) == 0
    capsys.readouterr()

    # shift positive & negative (without '=')
    shifted_path = tmp_path / "shifted.srt"
    assert main(["shift", str(fixed_path), "--offset", "+1500ms", "-o", str(shifted_path)]) == 0
    capsys.readouterr()
    assert "00:00:02,500 --> 00:00:04,500" in shifted_path.read_text(encoding="utf-8")

    back_path = tmp_path / "back.srt"
    assert main(["shift", str(shifted_path), "--offset", "-500ms", "-o", str(back_path)]) == 0
    capsys.readouterr()
    assert "00:00:02,000 --> 00:00:04,000" in back_path.read_text(encoding="utf-8")

    # convert SRT -> VTT
    vtt_path = tmp_path / "converted.vtt"
    assert main(["convert", str(fixed_path), "-o", str(vtt_path)]) == 0
    capsys.readouterr()
    vtt_content = vtt_path.read_text(encoding="utf-8")
    assert vtt_content.startswith("WEBVTT\n\n")
    assert "00:00:01.000 --> 00:00:03.000" in vtt_content

    # export Markdown
    md_path = tmp_path / "transcript.md"
    assert main(["export", str(fixed_path), "-o", str(md_path), "--timestamps"]) == 0
    capsys.readouterr()
    md_content = md_path.read_text(encoding="utf-8")
    assert "**Alice** `[00:00:01]`" in md_content
    assert "First line. Second line overlaps." in md_content

    # stats JSON
    assert main(["stats", str(fixed_path), "--json"]) == 0
    stats_json = json.loads(capsys.readouterr().out)
    assert stats_json["cue_count"] == 2
    assert stats_json["overlap_count"] == 0
    assert stats_json["speakers"] == {"Alice": 2}


def test_cli_in_place_fix_and_shift(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    target = tmp_path / "live.srt"
    target.write_text(
        "9\n00:00:02,000 --> 00:00:01,000\nInverted line.\n",
        encoding="utf-8",
    )
    assert main(["fix", str(target), "--in-place", "--quiet"]) == 0
    assert (
        target.read_text(encoding="utf-8") == "1\n00:00:01,000 --> 00:00:02,000\nInverted line.\n"
    )

    assert main(["shift", str(target), "--offset", "+2.5s", "--in-place", "--quiet"]) == 0
    assert (
        target.read_text(encoding="utf-8") == "1\n00:00:03,500 --> 00:00:04,500\nInverted line.\n"
    )
    capsys.readouterr()


def test_cli_stdin_convert_and_invalid_args(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    import io

    srt_input = "1\n00:00:01,000 --> 00:00:02,500\nFrom stdin.\n"
    monkeypatch.setattr("sys.stdin", io.StringIO(srt_input))
    assert main(["convert", "-", "--input-format", "srt", "--to", "vtt"]) == 0
    out = capsys.readouterr().out
    assert out.startswith("WEBVTT\n\n")
    assert "00:00:01.000 --> 00:00:02.500" in out

    # --in-place with stdin must exit 2
    assert main(["fix", "-", "--in-place"]) == 2
    assert "Error:" in capsys.readouterr().err


def test_empty_and_headerless_vtt_parse_warnings() -> None:
    empty_vtt = parse_subtitle("", fmt=None, source_path="empty.vtt")
    assert len(empty_vtt.cues) == 0
    assert any(issue.code == "PARSE_WARNING" for issue in empty_vtt.parse_issues)

    headerless_vtt = parse_subtitle(
        "00:00:01.000 --> 00:00:02.000\nNo header\n",
        fmt=None,
        source_path="noheader.vtt",
    )
    assert len(headerless_vtt.cues) == 1
    assert any(issue.code == "PARSE_WARNING" for issue in headerless_vtt.parse_issues)
