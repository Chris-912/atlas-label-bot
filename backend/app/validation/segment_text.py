"""Parse and reassemble Atlas segment paste text (timestamps + labels)."""

from __future__ import annotations

import re
from dataclasses import dataclass, field

# HH:MM:SS[.ms] or H:MM:SS — legacy / range formats
_TIMESTAMP = r"\d{1,2}:\d{2}:\d{2}(?:[.,]\d{1,3})?"
_TIMESTAMP_RANGE = rf"{_TIMESTAMP}\s*(?:-|–|—|-->|\s+to\s+)\s*{_TIMESTAMP}"
_TIMESTAMP_ONLY = re.compile(rf"^\s*(?P<prefix>{_TIMESTAMP_RANGE}|{_TIMESTAMP})\s*$")
_TIMESTAMP_WITH_LABEL = re.compile(
    rf"^\s*(?P<prefix>{_TIMESTAMP_RANGE}|{_TIMESTAMP})(?:\s{{2,}}|\t|:)\s*(?P<label>.+?)\s*$"
)

# Atlas UI copy format: 0:00.0, 1:03.9
_ATLAS_SHORT_TS = re.compile(r"^\d{1,2}:\d{2}\.\d$")
_SEGMENT_NUM = re.compile(r"^\d+$")
_ARROW = re.compile(r"^(→|->|--?>)$")
_DURATION = re.compile(r"^\([\d.]+s\)$")
_WORD_COUNT = re.compile(r"^\d+w$")
_CONFIDENCE = re.compile(r"^(?:⚠\s*)?\d+%$")


@dataclass
class SegmentTextBlock:
    """One timestamped (or plain) label block from a paste."""

    index: int
    timestamp_line: str | None = None
    label_on_same_line: bool = False
    header_lines: list[str] = field(default_factory=list)
    original_label: str = ""


def _is_timestamp_only(line: str) -> bool:
    return bool(_TIMESTAMP_ONLY.match(line.strip()))


def _split_inline_timestamp(line: str) -> tuple[str, str] | None:
    match = _TIMESTAMP_WITH_LABEL.match(line.strip())
    if not match:
        return None
    return match.group("prefix").strip(), match.group("label").strip()


def _is_metadata_line(line: str) -> bool:
    stripped = line.strip()
    if not stripped:
        return True
    if _SEGMENT_NUM.match(stripped):
        return True
    if _ATLAS_SHORT_TS.match(stripped):
        return True
    if _ARROW.match(stripped):
        return True
    if _DURATION.match(stripped):
        return True
    if _WORD_COUNT.match(stripped):
        return True
    if _CONFIDENCE.match(stripped):
        return True
    if _is_timestamp_only(stripped):
        return True
    if _split_inline_timestamp(stripped) is not None:
        return True
    return False


def _extract_display_timestamp(header_lines: list[str]) -> str | None:
    short = [line.strip() for line in header_lines if _ATLAS_SHORT_TS.match(line.strip())]
    if len(short) >= 2:
        return f"{short[0]} → {short[1]}"
    for line in header_lines:
        stripped = line.strip()
        if _is_timestamp_only(stripped):
            return stripped
    return header_lines[0].strip() if header_lines else None


def _finalize_block(block: SegmentTextBlock, label_lines: list[str]) -> None:
    block.original_label = " ".join(part.strip() for part in label_lines if part.strip()).strip()
    if block.header_lines and not block.label_on_same_line:
        block.timestamp_line = _extract_display_timestamp(block.header_lines)


def parse_segment_text(text: str) -> list[SegmentTextBlock]:
    """Split pasted Atlas text into blocks with timestamps preserved."""
    raw = text.replace("\r\n", "\n").replace("\r", "\n")
    if not raw.strip():
        return []

    lines = raw.split("\n")
    blocks: list[SegmentTextBlock] = []
    current: SegmentTextBlock | None = None
    label_lines: list[str] = []

    def flush() -> None:
        nonlocal current, label_lines
        if current is None:
            return
        _finalize_block(current, label_lines)
        blocks.append(current)
        current = None
        label_lines = []

    for line in lines:
        stripped = line.strip()
        inline = _split_inline_timestamp(stripped) if stripped else None

        if inline is not None:
            flush()
            prefix, inline_label = inline
            current = SegmentTextBlock(
                index=len(blocks),
                timestamp_line=line.rstrip(),
                label_on_same_line=True,
                header_lines=[prefix],
            )
            label_lines = [inline_label]
            continue

        if not stripped:
            flush()
            continue

        if _is_metadata_line(stripped):
            if label_lines:
                flush()
            if current is None:
                current = SegmentTextBlock(index=len(blocks))
            current.header_lines.append(line.rstrip())
            continue

        if current is None:
            current = SegmentTextBlock(index=len(blocks))
        label_lines.append(stripped)

    flush()

    if not blocks:
        blocks.append(SegmentTextBlock(index=0, original_label=raw.strip()))

    return blocks


def format_segment_text(blocks: list[SegmentTextBlock], corrected_labels: list[str]) -> str:
    """Rebuild paste text with corrected labels and original timestamps."""
    parts: list[str] = []

    for block, corrected in zip(blocks, corrected_labels, strict=True):
        if block.timestamp_line and block.label_on_same_line:
            prefix = block.header_lines[0] if block.header_lines else block.timestamp_line
            sep = ": " if ":" in (block.timestamp_line or "") else "  "
            parts.append(f"{prefix}{sep}{corrected}".rstrip())
            continue

        section = list(block.header_lines)
        if corrected:
            section.append(corrected)
        if section:
            parts.append("\n".join(section))

    return "\n".join(parts)
