"""Parse and format Atlas short timestamps (0:04.9, 1:03.9)."""

from __future__ import annotations

import re

_ATLAS_SHORT_TS = re.compile(r"^(?P<m>\d+):(?P<s>\d{1,2})\.(?P<t>\d)$")
_DURATION = re.compile(r"^\((?P<sec>[\d.]+)s\)$")


def parse_atlas_timestamp(value: str) -> float:
    """Convert Atlas timestamp like 0:04.9 or 1:03.9 to seconds."""
    match = _ATLAS_SHORT_TS.match(value.strip())
    if not match:
        raise ValueError(f"Invalid Atlas timestamp: {value!r}")
    minutes = int(match.group("m"))
    seconds = int(match.group("s"))
    tenths = int(match.group("t"))
    return minutes * 60 + seconds + tenths / 10.0


def format_atlas_timestamp(seconds: float) -> str:
    """Format seconds as Atlas timestamp M:SS.s (one decimal)."""
    seconds = max(0.0, seconds)
    minutes = int(seconds // 60)
    remainder = seconds - minutes * 60
    whole = int(remainder)
    tenths = int(round((remainder - whole) * 10))
    if tenths == 10:
        whole += 1
        tenths = 0
    if whole >= 60:
        minutes += whole // 60
        whole = whole % 60
    return f"{minutes}:{whole:02d}.{tenths}"


def format_duration(seconds: float) -> str:
    """Format segment span; uses one decimal for >=0.1s, more precision when needed."""
    seconds = max(0.0, seconds)
    if seconds >= 10:
        return f"({seconds:.1f}s)"
    rounded = round(seconds, 1)
    if abs(seconds - rounded) < 0.05:
        return f"({rounded:.1f}s)"
    return f"({seconds:.2f}s)"


def parse_duration(value: str) -> float | None:
    match = _DURATION.match(value.strip())
    if not match:
        return None
    return float(match.group("sec"))
