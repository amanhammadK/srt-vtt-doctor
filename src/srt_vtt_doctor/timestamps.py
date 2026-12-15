"""Timestamp and offset parsing and formatting utilities."""

from __future__ import annotations

import re

from .models import SubtitleFormat

# Matches optional '-', optional HH:, MM:SS, and optional .mmm or ,mmm
_TIMESTAMP_RE = re.compile(
    r"^\s*(?P<sign>-)?(?:(?P<hours>\d{1,3}):)?(?P<minutes>\d{2}):(?P<seconds>\d{2})"
    r"(?:[.,](?P<millis>\d{1,3}))?\s*$"
)

# Matches signed offset in ms, s, m, or bare integer milliseconds
_OFFSET_UNIT_RE = re.compile(
    r"^\s*(?P<sign>[+-])?(?P<value>\d+(?:\.\d+)?)\s*(?P<unit>ms|s|sec|secs|m|min|mins)?\s*$",
    re.IGNORECASE,
)

_OFFSET_CLOCK_RE = re.compile(
    r"^\s*(?P<sign>[+-])?(?:(?P<hours>\d{1,3}):)?(?P<minutes>\d{2}):(?P<seconds>\d{2})"
    r"(?:[.,](?P<millis>\d{1,3}))?\s*$"
)


def parse_timestamp(value: str) -> int:
    """Parse an SRT or WebVTT timestamp into milliseconds.

    Supports ``HH:MM:SS,mmm``, ``HH:MM:SS.mmm``, and WebVTT short form
    ``MM:SS.mmm``. Negative timestamps are parsed into negative integer
    milliseconds so callers can diagnose them explicitly.
    """
    match = _TIMESTAMP_RE.match(value)
    if not match:
        raise ValueError(f"Invalid subtitle timestamp: {value!r}")

    sign = -1 if match.group("sign") == "-" else 1
    hours = int(match.group("hours")) if match.group("hours") is not None else 0
    minutes = int(match.group("minutes"))
    seconds = int(match.group("seconds"))
    millis_raw = match.group("millis") or "0"
    millis = int(millis_raw.ljust(3, "0"))

    if minutes >= 60 or seconds >= 60:
        raise ValueError(f"Timestamp minutes/seconds out of range: {value!r}")

    total_ms = ((hours * 3600) + (minutes * 60) + seconds) * 1000 + millis
    return sign * total_ms


def format_timestamp(ms: int, fmt: SubtitleFormat) -> str:
    """Format milliseconds into an SRT (comma) or WebVTT (dot) timestamp."""
    sign = "-" if ms < 0 else ""
    abs_ms = abs(ms)
    hours, rem = divmod(abs_ms, 3_600_000)
    minutes, rem = divmod(rem, 60_000)
    seconds, millis = divmod(rem, 1000)
    sep = "," if fmt == SubtitleFormat.SRT else "."
    return f"{sign}{hours:02d}:{minutes:02d}:{seconds:02d}{sep}{millis:03d}"


def format_clock(ms: int) -> str:
    """Format milliseconds as ``HH:MM:SS`` for readable transcript timestamps."""
    clamped = max(0, ms)
    hours, rem = divmod(clamped, 3_600_000)
    minutes, rem = divmod(rem, 60_000)
    seconds = rem // 1000
    return f"{hours:02d}:{minutes:02d}:{seconds:02d}"


def parse_offset(spec: str) -> int:
    """Parse a signed time shift offset into integer milliseconds.

    Accepted formats:
    - Milliseconds: ``+1500ms``, ``-500ms``, ``250ms``, ``+1500``
    - Seconds: ``+1.5s``, ``-2s``, ``0.75sec``
    - Minutes: ``+1.5m``, ``-2min``
    - Clock notation: ``+00:01:02.500``, ``-00:00:01,250``, ``+01:30.000``
    """
    text = spec.strip()
    if not text:
        raise ValueError("Offset specification cannot be empty.")

    clock_match = _OFFSET_CLOCK_RE.match(text)
    if clock_match:
        sign = -1 if clock_match.group("sign") == "-" else 1
        hours = int(clock_match.group("hours")) if clock_match.group("hours") is not None else 0
        minutes = int(clock_match.group("minutes"))
        seconds = int(clock_match.group("seconds"))
        millis_raw = clock_match.group("millis") or "0"
        millis = int(millis_raw.ljust(3, "0"))
        if minutes >= 60 or seconds >= 60:
            raise ValueError(f"Offset clock minutes/seconds out of range: {spec!r}")
        return sign * (((hours * 3600) + (minutes * 60) + seconds) * 1000 + millis)

    unit_match = _OFFSET_UNIT_RE.match(text)
    if unit_match:
        sign = -1 if unit_match.group("sign") == "-" else 1
        value = float(unit_match.group("value"))
        unit = (unit_match.group("unit") or "ms").lower()
        if unit == "ms":
            ms = round(value)
        elif unit in ("s", "sec", "secs"):
            ms = round(value * 1000.0)
        elif unit in ("m", "min", "mins"):
            ms = round(value * 60_000.0)
        else:
            raise ValueError(f"Unsupported offset unit: {unit!r}")
        return sign * ms

    raise ValueError(
        f"Invalid offset {spec!r}. Use formats like +1500ms, -500ms, +1.5s, or -00:00:02.500."
    )
