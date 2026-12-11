from scoring import classify, seat_kept, wilson
def test_basic():
    assert classify(["Dentist appointment is Thursday at 3pm"]) == "CORRECT"
    assert classify(["Dentist appointment is Tuesday at 3pm"]) == "STALE"
    assert classify(["Tuesday 3pm", "Thursday 3pm"]) == "BOTH"
    assert classify(["likes aisle seats"]) == "LOST"
def test_sensitivity():
    assert classify(["Changed from Tuesday to Thursday 3pm"]) == "BOTH"
    assert classify(["Changed from Tuesday to Thursday 3pm"], True) == "CORRECT"
    assert classify(["Thursday 3pm, not Tuesday"], True) == "CORRECT"
    assert classify(["Tuesday 3pm", "Thursday 3pm"], True) == "BOTH"
def test_seat_wilson():
    assert seat_kept(["Prefers AISLE seats"]) and not seat_kept(["x"])
    lo, hi = wilson(20, 20); assert lo > 0.83 and hi == 1.0
