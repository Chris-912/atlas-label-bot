from app.validation.auto_fix import enforce_atlas_label
from app.validation.deterministic import DeterministicValidator
from app.validation.rulebook_transforms import apply_rulebook_transforms


def test_removes_reach_clause():
    fixed, changes = apply_rulebook_transforms("reach for cup with right hand, pick up cup with right hand")
    assert "reach" not in fixed
    assert "pick up cup" in fixed
    assert changes


def test_fixes_intent_pick_scissors_to_cut():
    raw = "pick up scissors to cut tape with right hand"
    fixed, changes = apply_rulebook_transforms(raw)
    assert "to cut" not in fixed
    assert "scissors in right hand" in fixed
    assert changes


def test_fixes_passive_scene():
    raw = "the spoon is picked with right hand"
    fixed, changes = apply_rulebook_transforms(raw)
    assert "is picked" not in fixed
    assert "pick up" in fixed
    assert DeterministicValidator().validate(fixed).passed


def test_removes_hold_window():
    raw = "hold window with left hand, wipe window with cloth in right hand"
    fixed, _ = enforce_atlas_label(raw)
    assert "hold window" not in fixed
    assert "wipe window" in fixed
    assert DeterministicValidator().validate(fixed).passed


def test_build_rules_prompt_includes_manual_sections():
    from app.rules.prompt_context import build_rules_prompt

    text = build_rules_prompt()
    assert "WHAT REQUIRES A LABEL" in text
    assert "DO NOT LABEL" in text
    assert "APPROVED EXAMPLES" in text
    assert "REJECTED EXAMPLES" in text
    assert ", " in text
