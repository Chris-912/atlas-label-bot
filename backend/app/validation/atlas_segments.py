"""Atlas multi-segment list parsing and compact output formatting."""

from __future__ import annotations

import re
from dataclasses import dataclass, field

from app.validation.atlas_time import format_atlas_timestamp, format_duration, parse_atlas_timestamp, parse_duration
from app.validation.segment_text import (
    _ATLAS_SHORT_TS,
    _CONFIDENCE,
    _DURATION,
    _SEGMENT_NUM,
    _WORD_COUNT,
    parse_segment_text,
)

_COMPACT_TIMESTAMP = re.compile(
    r"^(?P<start>\d{1,2}:\d{2}\.\d)→(?P<end>\d{1,2}:\d{2}\.\d)(?P<duration>\([\d.]+s\))$"
)
_COMPACT_INLINE = re.compile(
    r"\d{1,2}:\d{2}\.\d→\d{1,2}:\d{2}\.\d\([\d.]+s\)"
)


@dataclass
class AtlasSegmentEntry:
    number: int
    start: str
    end: str
    duration: str
    candidate_label: str
    word_count: str | None = None
    confidence: str | None = None
    output_style: str | None = field(default=None, repr=False)

    @property
    def start_sec(self) -> float:
        return parse_atlas_timestamp(self.start)

    @property
    def end_sec(self) -> float:
        return parse_atlas_timestamp(self.end)

    @property
    def duration_sec(self) -> float:
        return max(0.0, self.end_sec - self.start_sec)

    def computed_duration(self) -> str:
        """Duration derived from start/end — always reflects actual segment span."""
        return format_duration(self.duration_sec)

    def display_duration(self) -> str:
        """Use pasted duration when available; otherwise compute from timestamps."""
        return self.duration or self.computed_duration()

    def compact_timestamp_line(self) -> str:
        return f"{self.start}→{self.end}{self.display_duration()}"


def detect_output_format(text: str) -> str:
    """Infer output format from pasted input (compact vs full Atlas UI)."""
    raw = text.replace("\r\n", "\n").replace("\r", "\n")
    if _COMPACT_INLINE.search(raw):
        return "compact"
    lines = [line.strip() for line in raw.split("\n") if line.strip()]
    has_numbered = any(_SEGMENT_NUM.match(line) for line in lines)
    has_short_ts = any(_ATLAS_SHORT_TS.match(line) for line in lines)
    has_arrow_line = any(line in ("→", "->") for line in lines)
    if has_numbered and has_short_ts and has_arrow_line:
        return "atlas_ui"
    if has_short_ts and _COMPACT_INLINE.search(raw):
        return "compact"
    return "compact"


def word_count_label(label: str) -> str:
    count = len([part for part in re.split(r"[\s,;]+", label.strip()) if part])
    return f"{count}w"


def format_confidence_pct(confidence: float | None, fallback: str | None = None) -> str | None:
    if confidence is None:
        return fallback
    pct = int(round(max(0.0, min(1.0, confidence)) * 100))
    if pct < 75:
        return f"⚠ {pct}%"
    return f"{pct}%"


def _entry_from_header_block(number: int, header_lines: list[str], label: str) -> AtlasSegmentEntry | None:
    timestamps = [line.strip() for line in header_lines if _ATLAS_SHORT_TS.match(line.strip())]
    if len(timestamps) < 2:
        return None

    pasted_duration = next((line.strip() for line in header_lines if _DURATION.match(line.strip())), "")
    duration = pasted_duration or format_duration(
        parse_atlas_timestamp(timestamps[1]) - parse_atlas_timestamp(timestamps[0])
    )

    word_count = next((line.strip() for line in header_lines if _WORD_COUNT.match(line.strip())), None)
    confidence = next((line.strip() for line in header_lines if _CONFIDENCE.match(line.strip())), None)

    return AtlasSegmentEntry(
        number=number,
        start=timestamps[0],
        end=timestamps[1],
        duration=duration,
        word_count=word_count,
        confidence=confidence,
        candidate_label=label,
        output_style="atlas_ui",
    )


def parse_atlas_segments(text: str) -> list[AtlasSegmentEntry]:
    """Parse Atlas UI paste or compact segment list."""
    raw = text.replace("\r\n", "\n").replace("\r", "\n").strip()
    if not raw:
        return []

    compact = _parse_compact_segments(raw)
    if compact:
        return compact

    entries: list[AtlasSegmentEntry] = []
    for block in parse_segment_text(text):
        if not block.header_lines or not _SEGMENT_NUM.match(block.header_lines[0].strip()):
            continue
        entry = _entry_from_header_block(int(block.header_lines[0].strip()), block.header_lines, block.original_label)
        if entry:
            entries.append(entry)

    return entries


def _parse_compact_segments(raw: str) -> list[AtlasSegmentEntry]:
    lines = [line.strip() for line in raw.split("\n")]
    entries: list[AtlasSegmentEntry] = []
    i = 0
    while i < len(lines):
        line = lines[i]
        if not line:
            i += 1
            continue

        if not _SEGMENT_NUM.match(line):
            i += 1
            continue

        number = int(line)
        if i + 1 >= len(lines):
            break

        ts_match = _COMPACT_TIMESTAMP.match(lines[i + 1])
        if not ts_match:
            i += 1
            continue

        label = lines[i + 2].strip() if i + 2 < len(lines) and lines[i + 2] else ""
        start = ts_match.group("start")
        end = ts_match.group("end")
        entries.append(
            AtlasSegmentEntry(
                number=number,
                start=start,
                end=end,
                duration=format_duration(parse_atlas_timestamp(end) - parse_atlas_timestamp(start)),
                candidate_label=label,
                output_style="compact",
            )
        )
        i += 3

    return entries


def format_final_verified_output(
    segments: list[AtlasSegmentEntry],
    labels: list[str],
    confidences: list[float],
) -> str:
    """Final verification output: number, compact timestamp, label, CONFIDENCE line."""
    parts: list[str] = []
    for segment, label, confidence in zip(segments, labels, confidences, strict=True):
        pct = int(round(max(0.0, min(1.0, confidence)) * 100))
        block = [
            str(segment.number),
            segment.compact_timestamp_line(),
            label,
            f"CONFIDENCE: {pct}%",
        ]
        parts.append("\n".join(block))
    return "\n".join(parts)


def format_corrected_output(
    segments: list[AtlasSegmentEntry],
    labels: list[str],
    *,
    output_format: str | None = None,
    confidences: list[float] | None = None,
    preserve_metadata: bool = True,
) -> str:
    """Format output — auto-detects style unless output_format is set."""
    style = output_format or (segments[0].output_style if segments else None) or "compact"
    if style == "final_verified":
        if not confidences:
            confidences = [0.5] * len(labels)
        return format_final_verified_output(segments, labels, confidences)
    if style == "atlas_ui":
        return format_atlas_ui_output(
            segments,
            labels,
            confidences=confidences,
            preserve_metadata=preserve_metadata,
        )
    return format_compact_output(segments, labels, preserve_metadata=preserve_metadata)


def format_compact_output(
    segments: list[AtlasSegmentEntry],
    labels: list[str],
    *,
    preserve_metadata: bool = True,
) -> str:
    """Format corrected segments in Atlas compact copy format."""
    lines: list[str] = []
    for segment, label in zip(segments, labels, strict=True):
        lines.append(str(segment.number))
        lines.append(segment.compact_timestamp_line())
        lines.append(label)
    return "\n".join(lines)


def format_atlas_ui_output(
    segments: list[AtlasSegmentEntry],
    labels: list[str],
    *,
    confidences: list[float] | None = None,
    preserve_metadata: bool = True,
) -> str:
    """Format corrected segments preserving Atlas UI layout; only label lines change by default."""
    parts: list[str] = []
    for i, (segment, label) in enumerate(zip(segments, labels, strict=True)):
        duration_line = segment.display_duration() if preserve_metadata else segment.computed_duration()
        word_line = (
            segment.word_count
            if preserve_metadata and segment.word_count
            else word_count_label(label)
        )
        if preserve_metadata and segment.confidence:
            confidence_line = segment.confidence
        elif confidences and i < len(confidences) and not preserve_metadata:
            confidence_line = format_confidence_pct(confidences[i], segment.confidence)
        elif segment.confidence:
            confidence_line = segment.confidence
        else:
            confidence_line = format_confidence_pct(
                confidences[i] if confidences and i < len(confidences) else None,
                segment.confidence,
            )

        block = [
            str(segment.number),
            segment.start,
            "→",
            segment.end,
            duration_line,
            word_line,
        ]
        if confidence_line:
            block.append(confidence_line)
        block.append(label)
        parts.append("\n".join(block))
    return "\n".join(parts)
