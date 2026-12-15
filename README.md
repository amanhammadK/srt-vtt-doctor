# srt-vtt-doctor

Pure-Python CLI and library for validating, repairing, time-shifting, converting, and exporting `.srt` and `.vtt` (WebVTT) subtitle files. Runs on Python 3.10+ with zero third-party runtime dependencies.

## Features

- **Subtitle validation (`audit`):** Detects overlapping cue timestamps, inverted start/end times, zero-duration cues, negative timestamps, out-of-order cues, high reading speed (`CPS > 20`), overlong lines (`> 42` visible chars), multi-line overflows (`> 2` lines), empty cues, and broken SRT numbering. Inline HTML, WebVTT (`<v Speaker>`, `<i>`), and ASS/SSA tags are ignored when calculating visible line length and reading speed.
- **Automated repair (`fix`):** Drops empty cues, clamps negative timestamps, swaps inverted start/end times, sorts out-of-order cues, trims overlapping cues with an optional minimum gap (`--gap-ms`), extends high-CPS cues into available silence gaps, wraps overlong lines with balanced two-line splits, and renumbers cues sequentially.
- **Millisecond time-shifting (`shift`):** Shifts all cue timestamps by signed offsets (`+1500ms`, `-500ms`, `+1.5s`, `-00:00:02.250`) with clamping at `00:00:00` or optional dropping of cues pushed before zero (`--drop-negative`).
- **Lossless format conversion (`convert`):** Converts between SubRip (`.srt`) and WebVTT (`.vtt`) while preserving millisecond timestamps, multi-line layout, and inline formatting (or strips tags with `--strip-tags`).
- **Speaker-merged transcript export (`export`):** Extracts speakers from WebVTT `<v Speaker>` tags and SRT `Speaker:` / `[Speaker]` prefixes, merges consecutive same-speaker cues across short pauses (`--merge-gap`), and writes clean Markdown or plain text transcripts with optional `[HH:MM:SS]` timestamps.
- **Metrics (`stats`):** Reports cue count, span, speech duration, average/peak CPS, max line length, overlaps, and per-speaker cue counts in text or JSON.

## Architecture

```text
  .srt / .vtt / stdin
          |
          v
    +-----------+     detect_format, BOM/CRLF normalization,
    |  parser   |     WebVTT header/STYLE/NOTE preservation
    +-----------+
          |
          v
  SubtitleDocument
    |     |      |       \
    v     v      v        v
 auditor fixer shifter  exporter
  (CPS,  (wrap, (+ms/    (speaker-merged
  bounds, trim,  -ms)     MD / TXT)
  order) sort)
    |     |      |        |
    v     v      v        v
  reporter / serializer / file or stdout
```

## Installation

Install directly from GitHub:

```bash
pip install git+https://github.com/amanhammadK/srt-vtt-doctor.git
```

Or install locally in editable mode for development:

```bash
git clone https://github.com/amanhammadK/srt-vtt-doctor.git
cd srt-vtt-doctor
pip install -e ".[dev]"
```

## Quick Start

### 1. Audit a subtitle file

```bash
srt-vtt-doctor audit talk.srt --max-cps 20 --max-line-length 42
```

Sample output:

```text
[FAIL] talk.srt (SRT, 4 cues)
Errors: 2 | Warnings: 3

  ERROR   INVERTED_TIMESTAMP (cue #1, line 1, 00:00:05,000 -> 00:00:02,000): Cue 1 ends before it starts (5000ms > 2000ms).
  WARNING BROKEN_NUMBERING   (cue #2, line 5, 00:00:04,000 -> 00:00:04,500): Cue 2 has sequence number '5' (expected 2).
  WARNING HIGH_CPS           (cue #2, line 5, 00:00:04,000 -> 00:00:04,500): Cue 2 reading speed is 34.0 CPS (limit 20.0 CPS, 17 chars in 500ms).
  ERROR   OVERLAP            (cue #3, line 9, 00:00:04,200 -> 00:00:06,000): Cue 3 overlaps previous cue 2 by 300ms.
  WARNING EMPTY_CUE          (cue #4, line 13, 00:00:07,000 -> 00:00:08,000): Cue 4 has no visible text.
```

Exit codes: `0` when no errors are found (or warnings only without `--strict`), `1` when errors are detected (or any warning under `--strict`), and `2` on I/O or invalid CLI arguments.

### 2. Repair detected issues

```bash
srt-vtt-doctor fix talk.srt -o talk.fixed.srt --gap-ms 50
```

Sample output:

```text
Repaired subtitles -> talk.fixed.srt
  Cues: 4 -> 3
  Empty cues dropped: 1
  Negative timestamps clamped: 0
  Inverted timestamps swapped: 1
  Zero-duration cues expanded: 0
  Cues reordered: yes
  Overlaps fixed: 1
  High-CPS cues extended: 1
  Cues line-wrapped: 1
  Renumbered: yes
```

### 3. Shift timestamps

```bash
srt-vtt-doctor shift talk.fixed.srt --offset +1500ms -o talk.synced.srt
srt-vtt-doctor shift talk.fixed.srt --offset -500ms --drop-negative -o talk.trimmed.srt
```

### 4. Convert between SRT and WebVTT

```bash
srt-vtt-doctor convert talk.fixed.srt -o talk.vtt
srt-vtt-doctor convert talk.vtt -o talk.srt --strip-tags
```

### 5. Export a clean speaker-merged transcript

```bash
srt-vtt-doctor export interview.vtt --format md --timestamps --title "Engineering Sync" -o transcript.md
```

Sample output:

```markdown
# Engineering Sync

**Alice** `[00:00:01]`
Hello everyone. Thanks for joining today.

**Bob** `[00:00:12]`
Glad to be here.
```

## CLI Reference

| Command | Key Flags | Description |
| --- | --- | --- |
| `audit <input>` (alias `check`) | `--max-cps`, `--max-line-length`, `--max-lines`, `--min-duration-ms`, `--max-duration-ms`, `--strict`, `--json` | Validate structure, timing, reading speed, and line lengths. |
| `fix <input>` | `-o`, `--in-place`, `--format`, `--gap-ms`, `--max-cps`, `--max-line-length`, `--no-wrap`, `--no-extend-cps`, `--no-fix-overlaps`, `--keep-empty`, `--json` | Repair timing, ordering, overlaps, high CPS, overlong lines, and numbering. |
| `shift <input>` | `--offset <delta>`, `-o`, `--in-place`, `--drop-negative`, `--json` | Shift all cues by a signed offset (`+1500ms`, `-2.5s`, `+00:01:00.000`). |
| `convert <input>` | `-o`, `--to srt\|vtt`, `--strip-tags` | Convert between `.srt` and `.vtt` formats. |
| `export <input>` | `-o`, `--format md\|txt`, `--timestamps`, `--merge-gap`, `--no-merge-speakers`, `--title` | Export a clean speaker-merged Markdown or plain text transcript. |
| `stats <input>` | `--json` | Print cue count, duration, CPS, line-length, and speaker statistics. |

All subcommands accept `-` as `<input>` to read from `stdin` (use `--input-format srt|vtt` to force a format when reading from `stdin`).

## Development and Testing

```bash
ruff format --check src tests
ruff check src tests
pytest -q
python -m srt_vtt_doctor --help
```

## License

MIT License. See [LICENSE](LICENSE).
