#!/usr/bin/env python3
"""
align_sectors.py — שורות הסקטורים של הדשבורד לפי אותו מקור כמו שאר האתר (29.12.2026).

הדשבורד (indexes-status) מחשב סקטור כממוצע פשוט של מניות לפי רשימה משלו, עם ציטוטים קפואים ושיוכים שגויים.
ב-28.12 הוא כתב "פיגרו: אנרגיה -0.6%" כשסקטור האנרגיה היה הראשון, +0.35%, ומפת הסקטורים באותו דף הראתה זאת.
כאן מוחלפים ב-data/indices.json: שורת "היום הובילו… פיגרו…", שורת "מנהיגות מתמשכת…", ו-rotation.sectorRs / leadingSectors —
מ-data/sector_rs.json (build_sector_rs.py). רק כשהתאריכים זהים. רץ ב-update.yml אחרי build_sector_rs, בכל ריצה
(fetch_dashboards מושך את הגולמי מחדש). אידמפוטנטי. בדיקה: python3 scripts/tests/test_facts.py
"""
import json
import os
import re
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
HE = {"IT": "טכנולוגיה", "FIN": "פיננסים", "HC": "בריאות", "CD": "צריכה מחזורית", "COM": "תקשורת", "IND": "תעשייה",
      "CS": "צריכה בסיסית", "ENE": "אנרגיה", "MAT": "חומרי גלם", "UTL": "תשתיות", "RE": "נדל\"ן"}


def _load(root, f):
    try:
        with open(os.path.join(root, "data", f), encoding="utf-8") as h:
            return json.load(h)
    except (OSError, ValueError):
        return None


def last_day(srs, date):
    day = (srs or {}).get("days") or []
    return day[-1] if day and day[-1].get("date") == date and day[-1].get("d1") else None


def align(ind, srs):
    """מעדכן את ind במקום; מחזיר True כשהוחלף משהו."""
    day = last_day(srs, ind.get("date"))
    if not day:
        return False
    rank = sorted(((v[0], k) for k, v in day["d1"].items()), reverse=True)
    f = lambda x: "%s %+.2f%%" % (HE[x[1]], x[0])
    today = "היום הובילו: %s. פיגרו: %s." % (" · ".join(f(x) for x in rank[:3]), " · ".join(f(x) for x in rank[:-3:-1]))
    lead = [k for _, k in sorted(((v[1], k) for k, v in day["rs"].items() if v[0] > 0 and v[1] > 0), reverse=True)]
    long = ("מנהיגות מתמשכת (5 ו-20 ימי מסחר מול המדד): %s." % " · ".join(HE[k] for k in lead)) if lead \
        else "מנהיגות מתמשכת: אין סקטור שמכה את המדד גם ב-5 וגם ב-20 ימי מסחר."

    def swap(t):
        if isinstance(t, str) and t.startswith("היום הובילו:"):
            return today
        if isinstance(t, str) and t.startswith("מנהיגות מתמשכת"):
            return long
        return t
    before = json.dumps(ind, ensure_ascii=False)
    ai = ind.get("aiSummary") or {}
    for b in ai.get("blocks") or []:
        b["lines"] = [swap(x) for x in b.get("lines") or []]
    if ai.get("paragraphs"):
        ai["paragraphs"] = [swap(x) for x in ai["paragraphs"]]
    rot = ind.get("rotation")
    if rot and rot.get("sectorRs"):
        rot["sectorRs"] = {k: {"rs5": v[0], "rs20": v[1], "leading": k in lead} for k, v in day["rs"].items()}
        rot["leadingSectors"], rot["source"] = lead, "sector_rs.json"
    c = ind.get("conclusion") or {}
    if lead and isinstance(c.get("conclusion"), str):
        names = "|".join(re.escape(n) for n in HE.values())
        c["conclusion"] = re.sub(r"(מנהיגות [א-ת]+ )\((?:(?:%s)(?: · )?)+\)" % names, lambda m: m.group(1) + "(" + " · ".join(HE[k] for k in lead) + ")", c["conclusion"])
    return json.dumps(ind, ensure_ascii=False) != before


def main(root=ROOT):
    ind, srs = _load(root, "indices.json"), _load(root, "sector_rs.json")
    if not ind or not align(ind, srs):
        print("align_sectors: אין מה להחליף")
        return 0
    with open(os.path.join(root, "data", "indices.json"), "w", encoding="utf-8") as h:
        json.dump(ind, h, ensure_ascii=False, indent=2)
    print("align_sectors: שורות הסקטורים הוחלפו (%s)" % ind["date"])
    return 0


if __name__ == "__main__":
    sys.exit(main())
