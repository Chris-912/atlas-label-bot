from app.schemas import ActionObservation, ObservationsResult
from app.validation.local_critic import LocalCritic
from app.labeling.local_generator import LocalLabelGenerator


def test_local_generator_from_observations():
    obs = ObservationsResult(
        actions=[
            ActionObservation(verb="iron", object="white shirt", hand="right", order=1),
            ActionObservation(verb="hold", object="shirt", hand="left", order=2),
        ],
        confidence=0.91,
    )
    result = LocalLabelGenerator().generate(obs)
    assert result.label == "iron white shirt with right hand, hold shirt with left hand"


def test_local_critic_passes_matching_label():
    obs = ObservationsResult(
        actions=[
            ActionObservation(verb="iron", object="white shirt", hand="right", order=1),
        ],
        confidence=0.9,
    )
    label = "iron white shirt with right hand"
    result = LocalCritic().critique(obs, label)
    assert result.result == "PASS"


def test_local_critic_flags_unsupported_clause():
    obs = ObservationsResult(
        actions=[ActionObservation(verb="touch", object="bottle", hand="right", order=1)],
        confidence=0.85,
    )
    label = "touch bottle with right hand; open bottle with right hand"
    result = LocalCritic().critique(obs, label)
    assert any(v.type == "HALLUCINATION_ERROR" for v in result.violations)
