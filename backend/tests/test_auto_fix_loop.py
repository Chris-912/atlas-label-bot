from app.validation.auto_fix import enforce_atlas_label
from app.validation.deterministic import DeterministicValidator


def test_enforce_loops_until_pass_on_long_label():
    raw = (
        "hold scissors with right hand, hold blister pack with right hand, "
        "peel blister pack with left hand, place blister pack on table with left hand"
    )
    fixed, _ = enforce_atlas_label(raw)
    assert DeterministicValidator().validate(fixed).passed
    assert len(fixed.split(",")) <= 3


def test_enforce_fixes_articles_and_ing():
    raw = "Ironing the white shirt with right hand"
    fixed, _ = enforce_atlas_label(raw)
    det = DeterministicValidator().validate(fixed)
    assert det.passed
    assert "iron" in fixed
    assert "the" not in fixed
