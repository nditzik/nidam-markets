#!/usr/bin/env python3
"""שלושת הממצאים של 1.1.2027: שעות הבורסות ביום שישי, פוזיציות חדשות באופציות, הימורים לשנה הנוכחית."""
import os, sys
from datetime import datetime
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
import fetch_world as W, fetch_bets as B, strip_advice as S

fri, mon = datetime(2027, 1, 1, 15), datetime(2027, 1, 4, 15)
for key, _, _, _, _, h, d in W.MARKETS:
    il = key.startswith("ta")
    assert W.effective_hours(h, d, fri) == ((h[0], 14.0) if il else h), key
    assert W.effective_hours(h, d, mon) == h, key
L = "הכסף <b>שורי</b>. פוזיציות חדשות (ToOpen) נוטות דובי — מדגם קטן. Flow 73"
x = {"date": "D", "flow": {"openLabel": "שורי", "openP": 44192600}, "aiSummary": {"date": "D", "blocks": [{"lines": [L]}], "paragraphs": [L]}}
S.strip_indices(x)
assert x["aiSummary"]["paragraphs"][0] == x["aiSummary"]["blocks"][0]["lines"][0] == "הכסף <b>שורי</b>. פוזיציות חדשות ($44M) נוטות לשורי. Flow 73"
ev = lambda s, c=False: {"slug": s, "title": "US recession by end of 2027?", "closed": c}
assert B.year_event("a-", "t", "2027", get=lambda s: ev(s))["slug"] == "a-2027"
full = {"us-r-2027-99": ev("us-r-2027-99")}
find = lambda evs: B.year_event("us-r-", "us recession by end of", "2027", get=full.get, fetch=lambda p: {"events": evs})
assert find([{"slug": "z", "title": "Dem sweep & US recession by end of 2027?"}, ev("us-r-2027-99")])["slug"] == "us-r-2027-99"
assert find([ev("old", True)]) is None and find([]) is None
print("ok")
