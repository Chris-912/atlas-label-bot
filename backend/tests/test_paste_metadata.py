from app.services.paste_corrector import PasteCorrector


def test_correct_preserves_word_count_and_duration():
    text = """6
0:24.6
→
0:29.5
(4.9s)
25w
51%
hold scissors with right hand, hold blister pack with right hand, peel blister pack with left hand, place blister pack on table with left hand"""
    result = PasteCorrector().correct(text)
    lines = result.corrected_text.splitlines()
    assert "(4.9s)" in lines
    assert "25w" in lines
    assert "51%" in lines
    assert "place blister pack on table" not in result.corrected_text
