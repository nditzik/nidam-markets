#!/usr/bin/env python3
"""
check_facts.py — הטקסט של הניתוח מול הנתונים, לפני הפרסום (29.12.2026).

  python3 scripts/check_facts.py      "OK" (קוד 0) או רשימת סתירות (קוד 3)

שתי בדיקות על data/claude_analysis.json, מול יום המסחר שבשדה date:
  · VIX — "עלה/ירד" מול שתי הסגירות האחרונות ב-history.json (28.12: נכתב "ירד ל-15.4" כשעלה מ-14.82).
  · סקטור — "הוביל/פיגר" מול השינוי היומי ב-sector_rs.json (28.12: "האנרגיה פיגרה" כשהייתה הראשונה).
"""
import json
import os
import re
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from align_sectors import HE, ROOT, _load, last_day  # noqa: E402

UP, DOWN = r"(?:עלה|עלתה|זינק|קפץ|טיפס)", r"(?:ירד|ירדה|צנח|נסוג|נחלש)"
NAMES = dict(HE, MAT="חומרי הגלם|חומרים|חומרי גלם", UTL="תשתיות", CS="צריכה הבסיסית|צריכה בסיסית", CD="צריכה המחזורית|צריכה מחזורית")


def texts(ca):
    h = ca.get("home") or {}
    yield from (("home." + k, h[k]) for k in ("what", "market") if h.get(k))
    yield from ((k, ca[k]) for k in ("headline", "tldr", "bottomline") if ca.get(k))
    yield from (("paragraphs[%d]" % i, p) for i, p in enumerate(ca.get("paragraphs") or []))


def check(ca, hist, srs):
    err, days = [], [x for x in (hist or {}).get("days", []) if x["date"] <= ca.get("date", "") and x.get("vix")]
    dv = days[-1]["vix"] - days[-2]["vix"] if len(days) > 1 and days[-1]["date"] == ca.get("date") else 0
    day = last_day(srs, ca.get("date"))
    order = [k for _, k in sorted(((v[0], k) for k, v in day["d1"].items()), reverse=True)] if day else []
    for where, t in texts(ca):
        for bad, ok in ((DOWN, dv > 0.05), (UP, dv < -0.05)):
            if ok and re.search(r"VIX[^.;:,א-ת]{0,4}" + bad + r"(?![א-ת])", t):
                err.append("%s: ה-VIX %s ביום הזה, מ-%.2f ל-%.2f" % (where, "עלה" if dv > 0 else "ירד", days[-2]["vix"], days[-1]["vix"]))
        for k in order:
            n, pos = r"ה?(?:%s)" % NAMES[k], order.index(k)
            lag = re.search(n + r" (?:ממשיכ[הים]+ )?(?:ל)?(?:פיגר|מפגר|פגר)", t) or re.search(r"פיגרו: [^.]*" + n, t)
            top = re.search(n + r" (?:הוביל|מוביל)", t)
            if (lag and pos < 4) or (top and pos > 6):
                err.append("%s: %s במקום %d מתוך 11 ביום הזה (%+.2f%%), לא '%s'" % (where, HE[k], pos + 1, day["d1"][k][0], "פיגר" if lag else "הוביל"))
    return err


if __name__ == "__main__":
    e = check(_load(ROOT, "claude_analysis.json") or {}, _load(ROOT, "history.json"), _load(ROOT, "sector_rs.json"))
    print("OK" if not e else "\n".join("· " + x for x in e))
    sys.exit(3 if e else 0)
