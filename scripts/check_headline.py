#!/usr/bin/env python3
"""
check_headline.py — בדיקת כותרת לפני כתיבה (26.12.2026). הכללים: scripts/prompts/_language.md, "איך כותבים כותרת".

  python3 scripts/check_headline.py "הכותרת" [--macro]
"OK" (קוד 0) או רשימת בעיות (קוד 3). --macro = עדכון על נתון שפורסם עכשיו: מותר לפתוח בשם הנתון ובמספר.
הבדיקה עוזרת לכותב ואינה חוסמת: כשהאופציות, הרוחב או ה-VIX הם באמת הסיפור של היום — מותר להשאיר.
"""
import json
import os
import re
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
MAX = 60
INDEX_OPEN = re.compile(r"^\W*(?:S&P|SPY|QQQ|Nasdaq|נאסד|חוז[הי]|המדד|מדד S&P)", re.I)
TECH = re.compile(r"אופציות|הרוחב|רוחב (?:צר|רחב|חלש)|VIX|ממוצע \d|הכסף הגדול|דובי|שורי|רמזור", re.I)
SIGNED = re.compile(r"(?:^|[\s(])[+−-]\d")


def recent(root=ROOT, n=5):
    out = []
    for f, get in (("history.json", lambda d: [x.get("headline") for x in d.get("days", [])]),
                   ("claude_analysis.json", lambda d: [d.get("headline"), (d.get("eventUpdate") or {}).get("headline")]),
                   ("weekly.json", lambda d: [(d.get("narrative") or {}).get("headline")])):
        try:
            with open(os.path.join(root, "data", f), encoding="utf-8") as fh:
                out += [h for h in get(json.load(fh))[-n:] if h]
        except (OSError, ValueError):
            pass
    return out


def words(t):
    return [w.strip(".,:;·—–\"'") for w in t.split() if w.strip(".,:;·—–\"'")]


def check(h, prev=(), macro=False):
    err = []
    if len(h) > MAX:
        err.append("ארוכה: %d תווים, המקסימום %d" % (len(h), MAX))
    if INDEX_OPEN.search(h) and not macro:
        err.append("נפתחת במדד או בחוזה — לפתוח בסיפור; האחוז עובר למשפט הראשון של הטקסט")
    if TECH.search(h):
        err.append("מונח טכני בכותרת (אופציות / רוחב / VIX) — להעביר לטקסט, אלא אם זה הסיפור של היום")
    if SIGNED.search(h):
        err.append("מספר עם סימן מתהפך בעברית — לכתוב במילים (עלה / ירד)")
    if len(re.findall(r"\d[\d.,]*%", h)) > 1:
        err.append("יותר מאחוז אחד בכותרת")
    if h.count("·") or h.count(";"):
        err.append("שני סיפורים בכותרת — להשאיר אחד")
    first = words(h)[:2]
    for p in prev:
        if p != h and first and words(p)[:2] == first:
            err.append("נפתחת כמו כותרת קודמת: " + p)
            break
    return err


if __name__ == "__main__":
    args = [a for a in sys.argv[1:] if a != "--macro"]
    if not args:
        print(__doc__)
        sys.exit(1)
    e = check(args[0].strip(), recent(), "--macro" in sys.argv)
    print("OK" if not e else "\n".join("· " + x for x in e))
    sys.exit(3 if e else 0)
