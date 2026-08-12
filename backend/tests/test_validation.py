from app.validation.deterministic import DeterministicValidator


def test_empty_label_fails():
    result = DeterministicValidator().validate("")
    assert not result.passed
    assert any("empty" in e.message.lower() for e in result.errors)


def test_forbidden_term_detected():
    result = DeterministicValidator().validate("User seems to pick up cup")
    assert not result.passed


def test_valid_imperative_label_passes():
    result = DeterministicValidator().validate("pick up red cup with right hand")
    assert result.passed


def test_article_rejected():
    result = DeterministicValidator().validate("iron the white shirt with right hand")
    assert not result.passed
    assert any("article" in e.message.lower() for e in result.errors)


def test_pronoun_rejected():
    result = DeterministicValidator().validate("move it with right hand")
    assert not result.passed
    assert any("pronoun" in e.message.lower() for e in result.errors)


def test_ing_form_rejected():
    result = DeterministicValidator().validate("ironing shirt with right hand")
    assert not result.passed
    assert any("-ing" in e.message.lower() for e in result.errors)


def test_transfer_rejected():
    result = DeterministicValidator().validate("transfer cup in right hand to left hand")
    assert not result.passed


def test_standalone_pick_rejected():
    result = DeterministicValidator().validate("pick cup with right hand")
    assert not result.passed


def test_too_many_words_rejected():
    label = " ".join(["word"] * 21)
    result = DeterministicValidator().validate(label)
    assert not result.passed
    assert any("20 words" in e.message for e in result.errors)


def test_bare_digit_rejected():
    result = DeterministicValidator().validate("pick up 3 knives with right hand")
    assert not result.passed
