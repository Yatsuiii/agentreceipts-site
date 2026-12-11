from common3 import parse_judgment, deterministic, gold_alternatives, sign_test, wilson, questions, subset36
def test_parse():
    assert parse_judgment("Yes.") is True and parse_judgment("no") is False and parse_judgment("  YES, because") is True
    assert parse_judgment("") is None and parse_judgment("maybe") is None
def test_alternatives():
    assert "25 minutes and 50 seconds" in gold_alternatives("25 minutes and 50 seconds (or 25:50)")
    assert "2550" not in gold_alternatives("25:50")
def test_deterministic():
    assert deterministic("Your best time was 25:50.", "25 minutes and 50 seconds (or 25:50)")
    assert deterministic("It was 25 minutes and 50 seconds.", "25 minutes and 50 seconds (or 25:50)")
    assert not deterministic("It was 27 minutes and 45 seconds.", "25 minutes and 50 seconds (or 25:50)")
    assert deterministic("Yes, she does.", "Yes") and not deterministic("Yesterday it rained", "Yes")
    assert deterministic("You caught 7 largemouth bass.", "7") and not deterministic("You caught 17.", "7")
def test_sign_and_wilson():
    assert sign_test(0, 0) == 1.0 and sign_test(10, 0) < 0.01 and sign_test(5, 5) == 1.0
    lo, hi = wilson(72, 72); assert hi == 1.0 and lo > 0.94
def test_questions():
    qs = questions(); assert len(qs) == 72 and all(len(q["haystack_sessions"]) == 2 for q in qs)
    s = subset36(qs); assert len(s) == 36 and subset36(qs) == s
def test_integer_gold_answers_are_strings():
    assert all(isinstance(q["answer"], str) for q in questions())
