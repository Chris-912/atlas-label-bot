from app.validation.atlas_segments import (
    detect_output_format,
    format_compact_output,
    format_corrected_output,
    parse_atlas_segments,
)
from app.validation.atlas_time import format_atlas_timestamp, parse_atlas_timestamp


SAMPLE = """1
0:00.0
→
0:04.9
(4.9s)
19w
⚠ 35%
place blister in packet with left hand, hold scissors with right hand
2
0:04.9
→
0:09.8
(4.9s)
14w
⚠ 25%
hold blister pack with left hand, cut blister pack with scissors in right hand"""


def test_parse_atlas_timestamp():
    assert parse_atlas_timestamp("0:00.0") == 0.0
    assert parse_atlas_timestamp("0:04.9") == 4.9
    assert parse_atlas_timestamp("1:03.9") == 63.9
    assert format_atlas_timestamp(4.9) == "0:04.9"


def test_parse_atlas_ui_segments():
    segments = parse_atlas_segments(SAMPLE)
    assert len(segments) == 2
    assert segments[0].number == 1
    assert segments[0].start == "0:00.0"
    assert segments[0].end == "0:04.9"
    assert segments[0].duration == "(4.9s)"
    assert segments[0].word_count == "19w"
    assert segments[0].confidence == "⚠ 35%"
    assert segments[1].number == 2


def test_format_compact_output():
    segments = parse_atlas_segments(SAMPLE)
    out = format_compact_output(segments, ["label one", "label two"])
    assert out.splitlines()[1] == "0:00.0→0:04.9(4.9s)"
    assert out.splitlines()[4] == "0:04.9→0:09.8(4.9s)"


def test_dynamic_duration_per_segment():
    text = """1
0:00.0
→
0:03.2
(3.2s)
10w
hold cup with left hand
2
0:03.2
→
0:12.1
(8.9s)
8w
place cup on table"""
    segments = parse_atlas_segments(text)
    out = format_compact_output(segments, ["hold cup with left hand", "place cup on table"])
    assert "(3.2s)" in out
    assert "(8.9s)" in out
    assert "0:03.2→0:12.1(8.9s)" in out


def test_detect_output_format():
    assert detect_output_format(SAMPLE) == "atlas_ui"
    compact = "1\n0:00.0→0:04.9(4.9s)\nlabel"
    assert detect_output_format(compact) == "compact"


def test_format_corrected_auto_atlas_ui():
    segments = parse_atlas_segments(SAMPLE)
    out = format_corrected_output(segments, ["label one", "label two"])
    assert "→" in out
    assert "(4.9s)" in out


def test_format_atlas_ui_output():
    segments = parse_atlas_segments(SAMPLE)
    out = format_corrected_output(
        segments,
        ["label one word", "label two"],
        output_format="atlas_ui",
        preserve_metadata=False,
    )
    assert "→" in out
    assert "3w" in out  # dynamic word count when metadata not preserved
    assert out.endswith("label two")


def test_format_atlas_ui_preserves_pasted_metadata():
    segments = parse_atlas_segments(SAMPLE)
    out = format_corrected_output(segments, ["new label here", "label two"], output_format="atlas_ui")
    assert "19w" in out
    assert "⚠ 35%" in out
    assert "(4.9s)" in out
    assert "new label here" in out


def test_parse_compact_input():
    text = """1
0:00.0→0:04.9(4.9s)
place blister in packet with left hand
2
0:04.9→0:09.8(4.9s)
hold blister pack with left hand"""
    segments = parse_atlas_segments(text)
    assert len(segments) == 2
    assert segments[0].compact_timestamp_line() == "0:00.0→0:04.9(4.9s)"
