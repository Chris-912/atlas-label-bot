from app.services.paste_corrector import PasteCorrector
from app.validation.segment_text import format_segment_text, parse_segment_text

SAMPLE_ATLAS_BLOCK = """1
0:00.0
→
0:04.9
(4.9s)
19w
⚠ 35%
place blister in packet with left hand, hold scissors with right hand, pick up blister pack with left hand"""

SAMPLE_ATLAS_MULTI = """1
0:00.0
→
0:04.9
(4.9s)
19w
⚠ 35%
place blister in packet with left hand, hold scissors with right hand, pick up blister pack with left hand
2
0:04.9
→
0:09.8
(4.9s)
14w
⚠ 25%
hold blister pack with left hand, cut blister pack with scissors in right hand"""


def test_parse_timestamp_then_label():
    text = """00:00:01.000 - 00:00:05.500
Ironing the white shirt with right hand

00:00:05.500 - 00:00:10.000
Hold shirt with left hand"""

    blocks = parse_segment_text(text)
    assert len(blocks) == 2
    assert blocks[0].timestamp_line == "00:00:01.000 - 00:00:05.500"
    assert blocks[0].original_label == "Ironing the white shirt with right hand"
    assert blocks[1].original_label == "Hold shirt with left hand"


def test_parse_inline_timestamp_label():
    text = "00:00:01 - 00:00:05: pick up the red cup with right hand"
    blocks = parse_segment_text(text)
    assert len(blocks) == 1
    assert blocks[0].original_label == "pick up the red cup with right hand"


def test_parse_atlas_ui_format():
    blocks = parse_segment_text(SAMPLE_ATLAS_BLOCK)
    assert len(blocks) == 1
    assert blocks[0].timestamp_line == "0:00.0 → 0:04.9"
    assert blocks[0].header_lines == [
        "1",
        "0:00.0",
        "→",
        "0:04.9",
        "(4.9s)",
        "19w",
        "⚠ 35%",
    ]
    assert "place blister in packet" in blocks[0].original_label


def test_format_atlas_ui_preserves_structure():
    blocks = parse_segment_text(SAMPLE_ATLAS_BLOCK)
    out = format_segment_text(blocks, ["place blister in packet with left hand"])
    assert out.splitlines() == [
        "1",
        "0:00.0",
        "→",
        "0:04.9",
        "(4.9s)",
        "19w",
        "⚠ 35%",
        "place blister in packet with left hand",
    ]


def test_correct_atlas_ui_multi_segment():
    result = PasteCorrector().correct(SAMPLE_ATLAS_MULTI)
    assert len(result.blocks) == 2
    assert result.blocks[0].timestamp_line == "0:00.0 → 0:04.9"
    assert result.blocks[1].timestamp_line == "0:04.9 → 0:09.8"
    assert "→" in result.corrected_text
    assert "(4.9s)" in result.corrected_text
    assert "⚠ 35%" in result.corrected_text
    assert result.corrected_text.index("2\n") > 0


def test_correct_preserves_timestamps():
    text = """00:00:01.000 - 00:00:05.500
Ironing the white shirt with right hand"""

    result = PasteCorrector().correct(text)
    assert "00:00:01.000 - 00:00:05.500" in result.corrected_text
    assert result.blocks[0].corrected_label == "iron white shirt with right hand"
    assert result.blocks[0].changed is True


def test_format_multiple_blocks():
    blocks = parse_segment_text(
        "00:00:00 - 00:00:03\nIron the shirt\n\n00:00:03 - 00:00:06\nHold shirt"
    )
    out = format_segment_text(blocks, ["iron shirt", "hold shirt"])
    assert "00:00:00 - 00:00:03" in out
    assert "iron shirt" in out
    assert "00:00:03 - 00:00:06" in out
    assert "hold shirt" in out


def test_label_only_paste():
    raw = "Picking up the red cup with right hand"
    result = PasteCorrector().correct(raw)
    assert result.corrected_text == "pick up red cup with right hand"
    assert len(result.blocks) == 1
