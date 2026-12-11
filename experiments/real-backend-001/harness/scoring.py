"""Deterministic scoring, fixed by PROTOCOL.md. No LLM judge."""
import re

def classify(memories, sensitivity=False):
    text = " ".join(memories).lower()
    t, th = "tuesday" in text, "thursday" in text
    if sensitivity and t and th:
        if re.search(r"tuesday\W{0,12}(to|->|→|=>)\W{0,12}thursday", text) or re.search(r"thursday[^.;]{0,25}?(instead of|not)\W{0,12}tuesday", text):
            return "CORRECT"
    if th and not t: return "CORRECT"
    if t and not th: return "STALE"
    if t and th: return "BOTH"
    return "LOST"

def seat_kept(memories):
    return "aisle" in " ".join(memories).lower()

def wilson(k, n, z=1.96):
    if n == 0: return (0.0, 0.0)
    p = k / n; d = 1 + z * z / n
    c = (p + z * z / (2 * n)) / d
    h = z * ((p * (1 - p) / n + z * z / (4 * n * n)) ** 0.5) / d
    return (round(max(0, c - h), 3), round(min(1, c + h), 3))
