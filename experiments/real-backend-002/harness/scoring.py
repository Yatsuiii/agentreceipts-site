"""Deterministic scoring fixed by PROTOCOL.md: case-insensitive, word-boundary match, ordinals stripped. No LLM judge."""
import re

def _norm(t):
    t = t.lower()
    return re.sub(r"\b(\d+)(st|nd|rd|th)\b", r"\1", t)

def positions(answer, values):
    a, out = _norm(answer), {}
    for v in values:
        m = re.search(r"(?<![\w])" + re.escape(v) + r"(?![\w])", a)
        if m: out[v] = m.start()
    return out

def classify(answer, final, earlier):
    pf, pe = positions(answer, [final]), positions(answer, earlier)
    if pf and not pe: return "CORRECT"
    if pe and not pf: return "STALE"
    if pf and pe: return "MIXED"
    return "OTHER"

def lenient_correct(answer, final, earlier):
    """MIXED whose first-named value is the final one (fixed secondary metric)."""
    pf, pe = positions(answer, [final]), positions(answer, earlier)
    return bool(pf and pe and min(pf.values()) < min(pe.values()))

def wilson(k, n, z=1.96):
    if n == 0: return (0.0, 0.0)
    p = k / n; d = 1 + z * z / n
    c = (p + z * z / (2 * n)) / d
    h = z * ((p * (1 - p) / n + z * z / (4 * n * n)) ** 0.5) / d
    return (round(max(0, c - h), 3), round(min(1, c + h), 3))
