#!/usr/bin/env python3
"""probe_bets.py — אילו שוקי "עד סוף השנה" קיימים ב-Polymarket (1.1.2027). רץ על ה-runner; מדפיס בלבד."""
import json, os, sys, urllib.parse
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
from fetch_bets import _gamma, yes_price
Y = sys.argv[1] if len(sys.argv) > 1 else "2027"
seen = set()
def show(e, via):
    if not e.get("slug") or e["slug"] in seen: return
    seen.add(e["slug"])
    ms = e.get("markets") or []
    print(via, "|", e["slug"], "|", e.get("title"), "| end", (e.get("endDate") or "")[:10], "closed", e.get("closed"), "vol", round(float(e.get("volume") or 0)),
          "|", [(m.get("groupItemTitle") or m.get("question"), yes_price(m), m.get("closed")) for m in ms][:14])
for q in ("fed rate cuts in " + Y, "fed rate hike in " + Y, "fed rate hikes " + Y, "recession " + Y, "us recession by end of " + Y, "fed funds rate end of " + Y):
    try:
        for e in (_gamma("public-search?limit_per_type=20&q=" + urllib.parse.quote(q)) or {}).get("events") or []:
            t = (e.get("title") or "").lower()
            if Y in t and ("fed" in t or "recession" in t or "rate" in t): show(e, "search")
    except Exception as x: print("ERR", q, x)
for s in ("how-many-fed-rate-cuts-in-", "how-many-fed-rate-hikes-in-", "fed-rate-hike-in-", "us-recession-by-end-of-", "us-recession-in-", "fed-rate-cut-in-"):
    try:
        for e in _gamma("events?slug=" + s + Y) or []: show(e, "slug")
    except Exception as x: print("ERR", s, x)
for s in ("how-many-fed-rate-cuts-in-2026", "another-fed-rate-hike-in-2026", "us-recession-by-end-of-2026"):
    for e in _gamma("events?slug=" + s) or []: show(e, "old")
