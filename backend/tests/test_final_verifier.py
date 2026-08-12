from app.ai.final_verifier import _parse_confidence
from app.validation.atlas_segments import format_final_verified_output, parse_atlas_segments


def test_parse_confidence_percent_and_fraction():
    assert _parse_confidence(0.95) == 0.95
    assert _parse_confidence(95) == 0.95
    assert _parse_confidence("87%") == 0.87


def test_format_final_verified_output():
    segments = parse_atlas_segments(
        """1
0:00.0
→
0:04.9
(4.9s)
19w
35%
place blister in packet with left hand"""
    )
    out = format_final_verified_output(
        segments,
        ["place blister in packet with left hand, hold scissors with right hand"],
        [0.95],
    )
    lines = out.splitlines()
    assert lines[0] == "1"
    assert "0:00.0→0:04.9(4.9s)" in lines[1]
    assert "hold scissors" in lines[2]
    assert lines[3] == "CONFIDENCE: 95%"
