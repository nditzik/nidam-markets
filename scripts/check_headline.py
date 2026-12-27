#!/usr/bin/env python3
"""
check_headline.py — בדיקת כותרת לפני כתיבה (26.12.2026). הכללים: scripts/prompts/_language.md, "איך כותבים כותרת".

  python3 scripts/check_headline.py "הכותרת" [--macro]
  python3 scripts/check_headline.py --home        # השדה home בכל הכותרות השמורות (מבנה הכותרת הראשית)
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
JARGON = re.compile(r"(?<![א-ת])[הובלמש]{0,2}(?:דובי|שורי)(?:ת|ים|ות)?(?![א-ת])|\b(?:SPY|QQQ|SPX|RSP)\b")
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


HOME = {"what": (60, 280), "also": (30, 150), "market": (40, 190), "next": (15, 130)}


def check_home(h):
    err = []
    for k, (lo, hi) in HOME.items():
        v = h.get(k) if isinstance(h, dict) else None
        if not isinstance(v, str) or not lo <= len(v.strip()) <= hi:
            err.append("home.%s: צריך %d–%d תווים (עכשיו %s)" % (k, lo, hi, len(v) if isinstance(v, str) else "חסר"))
        elif SIGNED.search(v):
            err.append("home.%s: מספר עם סימן מתהפך בעברית — לכתוב במילים" % k)
        elif JARGON.search(v):
            err.append("home.%s: '%s' — לקורא רגיל: 'נוטות לירידות' / 'נוטות לעליות', ו-S&P 500 במקום SPY" % (k, JARGON.search(v).group()))
        elif k != "market" and TECH.search(v):
            err.append("home.%s: מונח טכני — מקומו ב-market" % k)
    if isinstance(h, dict) and "%" not in str(h.get("market")):
        err.append("home.market: חסר שינוי המדד באחוזים")
    return err


def homes(root=ROOT):
    """כל הבלוקים השמורים: (שם, home או None)."""
    out = []
    for f, get in (("weekly.json", lambda d: [("סיכום השבוע", d.get("narrative") or {})]),
                   ("claude_analysis.json", lambda d: [("ניתוח הבוקר", d)] + (
                       [("עדכון " + d["eventUpdate"]["kind"], d["eventUpdate"])]
                       if (d.get("eventUpdate") or {}).get("kind") and not d["eventUpdate"].get("forecast") else []))):
        try:
            with open(os.path.join(root, "data", f), encoding="utf-8") as fh:
                out += [(n, x.get("home")) for n, x in get(json.load(fh))]
        except (OSError, ValueError):
            pass
    return out


if __name__ == "__main__":
    if "--home" in sys.argv:
        bad = 0
        for name, h in homes():
            e = check_home(h) if h else ["אין שדה home"]
            bad += bool(e)
            print("%s: %s" % (name, "OK" if not e else "\n  · " + "\n  · ".join(e)))
        sys.exit(3 if bad else 0)
    args = [a for a in sys.argv[1:] if a != "--macro"]
    if not args:
        print(__doc__)
        sys.exit(1)
    e = check(args[0].strip(), recent(), "--macro" in sys.argv)
    print("OK" if not e else "\n".join("· " + x for x in e))
    sys.exit(3 if e else 0)
