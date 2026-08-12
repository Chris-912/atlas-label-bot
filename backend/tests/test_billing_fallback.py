from app.ai.billing_fallback import candidate_label_to_observations, is_billing_error


def test_candidate_label_to_observations():
    label = (
        "place blister in packet with left hand, hold scissors with right hand, "
        "pick up blister pack with left hand"
    )
    obs = candidate_label_to_observations(label)
    assert len(obs.actions) == 3
    assert obs.actions[0].verb == "place"
    assert obs.actions[0].hand == "left"
    assert obs.actions[1].hand == "right"


def test_is_billing_error():
    assert is_billing_error(RuntimeError("AI provider error (402): payment required"))
    assert not is_billing_error(RuntimeError("AI provider error (500): server error"))
