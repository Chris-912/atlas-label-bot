from app.ai.billing_fallback import is_vision_response_error
from app.ai.provider import extract_json


def test_extract_json_salvages_truncated_object():
    raw = """{
  "actions": [
    {
      "verb": "pick up",
      "object": "cup"""
    data = extract_json(raw)
    assert isinstance(data, dict)


def test_is_vision_response_error_detects_unterminated_string():
    assert is_vision_response_error(
        RuntimeError("Unterminated string starting at: line 4 column 7 (char 29)")
    )
