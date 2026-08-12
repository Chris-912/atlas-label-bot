from app.schemas import ActionObservation, ObservationsResult
from app.validation.atlas_standards import (
    build_action_clause,
    check_hold_and_exchange,
    check_missing_separators,
    filter_observations,
)
from app.validation.deterministic import DeterministicValidator
from app.validation.label_normalizer import normalize_label, scaffold_label_from_observations
from app.labeling.local_generator import LocalLabelGenerator


def test_filter_observations_drops_reach():
    obs = ObservationsResult(
        actions=[
            ActionObservation(verb="reach", object="cup", hand="right", completion="started", order=1),
            ActionObservation(verb="pick up", object="cup", hand="right", order=2),
        ]
    )
    filtered = filter_observations(obs)
    assert len(filtered.actions) == 1
    assert filtered.actions[0].verb == "pick up"


def test_build_action_clause_tool_in_hand():
    action = ActionObservation(verb="cut", object="blister pack", hand="right", descriptor="scissors", order=1)
    clause = build_action_clause(action)
    assert "with scissors in right hand" in clause


def test_build_action_clause_hand_exchange():
    action = ActionObservation(verb="pass", object="cup", hand="right", order=1)
    clause = build_action_clause(action)
    assert "pass cup in right hand to left hand" == clause


def test_hold_stationary_rejected():
    errors = check_hold_and_exchange("hold table with left hand")
    assert any("stationary" in e.message.lower() for e in errors)


def test_hand_exchange_give_rejected():
    errors = check_hold_and_exchange("give cup in right hand to left hand")
    assert errors


def test_missing_separator_detected():
    errors = check_missing_separators(
        "pick up cup place cup on table",
        "pick up cup place cup on table",
    )
    assert errors


def test_normalize_fixes_transfer_and_intent():
    label = normalize_label("transfer cup in right hand to left hand, pick up cup to cut")
    assert "transfer" not in label
    assert "to cut" not in label
    assert "pass" in label


def test_scaffold_caps_at_three_actions():
    actions = [
        ActionObservation(verb="pick up", object="cup", hand="right", order=i)
        for i in range(1, 5)
    ]
    obs = ObservationsResult(actions=actions)
    label = scaffold_label_from_observations(obs)
    assert len([c for c in label.split(",") if c.strip()]) <= 3


def test_generator_filters_idle():
    obs = ObservationsResult(
        actions=[
            ActionObservation(verb="walk", object="room", hand="unknown", order=1),
            ActionObservation(verb="place", object="cup", hand="left", order=2),
        ]
    )
    result = LocalLabelGenerator().generate(obs)
    assert "walk" not in result.label
    assert "place" in result.label


def test_deterministic_rejects_hold_table():
    result = DeterministicValidator().validate("hold table with left hand")
    assert not result.passed
