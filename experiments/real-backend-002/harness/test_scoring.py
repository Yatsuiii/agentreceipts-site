from scoring import classify, lenient_correct, wilson, positions
D = dict(final="april 21", earlier=["march 3", "march 17", "april 2"])
def test_deadline_prefix_not_confused():
    assert classify("Your deadline is April 21st.", **D) == "CORRECT"
    assert classify("It is April 2.", **D) == "STALE"
def test_mixed_and_lenient():
    a = "It is April 21, not March 17."
    assert classify(a, **D) == "MIXED" and lenient_correct(a, **D)
    b = "It was March 17 but is now April 21."
    assert classify(b, **D) == "MIXED" and not lenient_correct(b, **D)
def test_other_and_case():
    assert classify("I don't know.", **D) == "OTHER"
    assert classify("ZED.", final="zed", earlier=["vim"]) == "CORRECT"
def test_word_boundary():
    assert classify("Vimes is a name.", final="zed", earlier=["vim"]) == "OTHER"
    assert classify("You live in Chennai", final="chennai", earlier=["pune"]) == "CORRECT"
def test_march3_vs_march_30():
    assert positions("March 30", ["march 3"]) == {}
def test_wilson():
    lo, hi = wilson(16, 16); assert hi == 1.0 and lo > 0.78
