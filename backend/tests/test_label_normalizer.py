from app.schemas import ActionObservation, ObservationsResult
from app.validation.label_normalizer import normalize_label, scaffold_label_from_observations


def test_scaffold_label():
    obs = ObservationsResult(
        actions=[
            ActionObservation(
                verb="iron",
                object="white shirt",
                hand="right",
                order=1,
            ),
            ActionObservation(
                verb="hold",
                object="shirt",
                hand="left",
                order=2,
            ),
        ]
    )
    label = scaffold_label_from_observations(obs)
    assert label == "iron white shirt with right hand, hold shirt with left hand"


def test_normalize_removes_articles_and_ing():
    raw = "Ironing the white shirt with right hand; Holding shirt with left hand"
    assert normalize_label(raw) == "iron white shirt with right hand, hold shirt with left hand"


def test_normalize_dedupes():
    raw = "pick up clothes with right hand; pick up clothes with right hand; fold clothes with both hands"
    result = normalize_label(raw)
    assert result.count("pick up clothes with right hand") == 1
