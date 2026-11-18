"""Reads amount, tenor, bank and count out of a plain-English question. Strict: a value is used only if it is clearly written."""
import re
from typing import Dict, List, Optional

_WORDS = {"one": 1, "two": 2, "three": 3, "four": 4, "five": 5, "six": 6, "seven": 7, "eight": 8, "nine": 9, "ten": 10, "twelve": 12}
_NUM = r"(\d+(?:\.\d+)?|" + "|".join(_WORDS) + r")"
MONTH_DAYS = {1: 30, 2: 60, 3: 90, 4: 120, 5: 150, 6: 180, 7: 210, 8: 240, 9: 270, 10: 300, 11: 330, 12: 365}


def _n(s: str) -> float:
    return float(_WORDS.get(s.lower(), s)) if not s.replace(".", "").isdigit() else float(s)


def amount(q: str) -> Optional[float]:
    m = re.search(_NUM + r"\s*(?:cr|crs|crore|crores)\b", q, re.I)
    v = _n(m.group(1)) if m else None
    return v if v and 0 < v <= 10000 else None


def tenor(q: str) -> Optional[int]:
    m = re.search(_NUM + r"\s*[- ]?\s*(years?|yrs?|y)\b", q, re.I)
    if m:
        d = int(round(_n(m.group(1)) * 365))
        return d if 0 < d <= 3650 else None
    m = re.search(_NUM + r"\s*[- ]?\s*(months?|mos?|m)\b", q, re.I)
    if m:
        k = _n(m.group(1))
        return MONTH_DAYS.get(int(k)) if k == int(k) else None
    m = re.search(_NUM + r"\s*[- ]?\s*(days?|d)\b", q, re.I)
    if m and _n(m.group(1)) == int(_n(m.group(1))) and 0 < _n(m.group(1)) <= 3650:
        return int(_n(m.group(1)))
    return None


def count(q: str) -> Optional[int]:
    m = re.search(r"\b(?:top|first|best|worst|lowest|highest)\s+" + _NUM, q, re.I)
    return max(1, min(50, int(_n(m.group(1))))) if m else None


def bank(q: str, banks: List[str]) -> Optional[str]:
    """Longest bank name (or its short form without 'Bank') that appears as whole words. Sberbank itself is never a 'bank' parameter."""
    low, best = q.lower(), None
    for b in banks:
        if b.lower().startswith("sber"):
            continue
        for key in {b.lower(), re.sub(r"\s*bank\b", "", b.lower()).strip(), re.sub(r"[^a-z ]", "", b.lower()).strip()}:
            if key and re.search(r"(?<![a-z0-9])" + re.escape(key) + r"(?![a-z0-9])", low) and (best is None or len(key) > best[0]):
                best = (len(key), b)
    return best[1] if best else None


def extract(q: str, banks: List[str]) -> Dict[str, object]:
    out = dict(amount=amount(q), tenor=tenor(q), n=count(q), bank=bank(q, banks))
    return {k: v for k, v in out.items() if v is not None}
