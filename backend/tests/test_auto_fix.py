from app.services.paste_corrector import PasteCorrector
from app.validation.auto_fix import enforce_atlas_label, word_count
from app.validation.deterministic import DeterministicValidator


def test_enforce_drops_fourth_action():
    raw = (
        "hold scissors with right hand, hold blister pack with right hand, "
        "peel blister pack with left hand, place blister pack on table with left hand"
    )
    fixed, changes = enforce_atlas_label(raw)
    assert "place blister pack on table" not in fixed
    assert len(fixed.split(",")) == 3
    assert DeterministicValidator().validate(fixed).passed


def test_enforce_passes_validation():
    raw = (
        "hold scissors with right hand, hold blister pack with right hand, "
        "peel blister pack with left hand, place blister pack on table with left hand"
    )
    fixed, _ = enforce_atlas_label(raw)
    assert DeterministicValidator().validate(fixed).passed
    assert word_count(fixed) <= 20


def test_paste_corrector_auto_fixes_segment():
    text = """6
0:24.6
→
0:29.5
(4.9s)
25w
51%
hold scissors with right hand, hold blister pack with right hand, peel blister pack with left hand, place blister pack on table with left hand"""
    result = PasteCorrector().correct(text)
    label = result.blocks[0].corrected_label
    assert "place blister pack on table" not in label
    assert result.blocks[0].validation.passed
