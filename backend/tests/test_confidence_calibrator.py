from app.validation.confidence_calibrator import calibrate_confidence


def test_calibrate_boosts_when_validation_passes():
    assert calibrate_confidence(0.45, validation_passed=True, source="vision", label_changed=True) >= 0.78
    assert calibrate_confidence(0.55, validation_passed=True, source="vision", label_changed=False) >= 0.85


def test_calibrate_caps_when_validation_fails():
    assert calibrate_confidence(0.9, validation_passed=False, source="vision", label_changed=True) <= 0.68
