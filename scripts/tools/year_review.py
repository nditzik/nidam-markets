#!/usr/bin/env python3
"""
year_review.py — המספרים של גיליון "2026 במספרים" מנתוני האתר (26.12.2026). מדפיס JSON, לא כותב קבצים.
מדדים וסקטורים: היסטוריה רשמית של S&P מ-Barchart (data/rotation/<D>/hist_*.csv) — מדד המחיר, בלי דיבידנד, לא תעודות סל.
חוזי הסחורות (CL*/GC*) הם חוזה בודד ולא מחיר הנפט או הזהב לאורך השנה, ולכן לא נכללים. שורות של ימי חג נזרקות.
המשך אחרי הקובץ האחרון: history.json (S&P ו-VIX בלבד). הרצה: python3 scripts/tools/year_review.py [2026]
"""
import csv
import glob
import json
import os
import sys
from datetime import date

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
from nyse_days import is_trading  # noqa: E402

R = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", "data")
SEC = {"SRIT": "טכנולוגיה", "SRTS": "תקשורת", "SRCD": "צריכה מחזורית", "SRCS": "צריכה בסיסית", "SREN": "אנרגיה", "SRFI": "פיננסים",
       "SRHC": "בריאות", "SRIN": "תעשייה", "SRMA": "חומרים", "SRRE": "נדל\"ן", "SRUT": "תשתיות"}


def load(f):
    with open(os.path.join(R, f), encoding="utf-8") as h:
        return json.load(h)


def hist(path):
    with open(path, encoding="utf-8-sig") as h:
        return sorted((r["Time"], float(r["Latest"].replace(",", ""))) for r in csv.DictReader(h) if (r.get("Time") or "")[:2] == "20" and r.get("Latest"))


def main(year="2026"):
    d = sorted(x for x in glob.glob(os.path.join(R, "rotation", "20*")) if glob.glob(x + "/hist_*.csv"))[-1]
    out = {"source": os.path.basename(d), "index": {}, "sectors": [], "other": {}}
    for f in sorted(glob.glob(d + "/hist_*.csv")):
        s, h = os.path.basename(f)[5:-4], hist(f)
        if s == "SPX":
            h += [(x["date"], x["spx"]) for x in load("history.json")["days"] if x["date"] > h[-1][0] and x.get("spx")]
        if s[:2] in ("CL", "GC"):
            continue
        h = [(t, c) for t, c in h if t[:4] != year or is_trading(date.fromisoformat(t))]
        base = [c for t, c in h if t < year + "-01-01"]
        yr = [(t, c) for t, c in h if t[:4] == year]
        if not base or not yr:
            continue
        row = {"from": base[-1], "to": yr[-1][1], "asOf": yr[-1][0], "pct": round((yr[-1][1] / base[-1] - 1) * 100, 1)}
        if s == "SPX":
            ch = [(t, round((c / p - 1) * 100, 2)) for (t, c), p in zip(yr, [base[-1]] + [c for _, c in yr])]
            peak, falls = (year + "-01-01", base[-1]), {}     # הירידה העמוקה מכל שיא
            for t, c in yr:
                if c > peak[1]:
                    peak = (t, c)
                falls[peak] = min(falls.get(peak, (0, t)), (round((c / peak[1] - 1) * 100, 1), t))
            falls = sorted(([v[0], k[0], v[1]] for k, v in falls.items()))[:3]
            q, last = {}, base[-1]
            for k, ms in (("Q1", "03"), ("Q2", "06"), ("Q3", "09"), ("Q4", "12")):
                e = [c for t, c in yr if t[5:7] <= ms]
                q[k] = round((e[-1] / last - 1) * 100, 1)
                last = e[-1]
            row.update(high=max(yr, key=lambda x: x[1]), low=min(yr, key=lambda x: x[1]), best=max(ch, key=lambda x: x[1]), worst=min(ch, key=lambda x: x[1]),
                       up=sum(c > 0 for _, c in ch), days=len(ch), falls=falls, records=sum(c > max([v for _, v in h if _ < t]) for t, c in yr), quarters=q)
            out["index"] = row
        elif s in SEC:
            out["sectors"].append([SEC[s], row["pct"]])
        else:
            out["other"][s] = row
    out["sectors"].sort(key=lambda x: -x[1])
    fc = [x for x in load("forecasts.json")["items"] if x.get("result") and x["weekOf"][:4] == year]
    side = [c for x in fc for c in x["result"].get("claims", {}).values() if c.get("hit") is not None]
    out["forecast"] = {"from": fc[0]["weekOf"], "n": len(fc), "hits": sum(x["result"]["hit"] for x in fc), "inRange": sum(x["result"]["inRange"] for x in fc),
                       "side": [sum(c["hit"] for c in side), len(side)],
                       "weeks": [[x["weekOf"], x["direction"], x["label"], x["claim"], x["result"]["actual"], x["result"]["hit"], x["result"]["inRange"]] for x in fc]}
    acc, tot = [], {"נכון": 0, "חלקית": 0, "פספוס": 0, "אחר": 0}
    for f in sorted(glob.glob(os.path.join(R, "rotation", year + "*", "narrative.json"))):
        a = load(os.path.relpath(f, R)).get("accountability")
        for row in a or []:
            m = str(row[-1])
            tot["פספוס" if "✘" in m else "חלקית" if "חלקית" in m else "נכון" if "נכון" in m else "אחר"] += 1
        acc.append([f.split(os.sep)[-2], len(a or [])])
    out["sectorReports"] = {"total": tot, "reports": acc}
    return out


if __name__ == "__main__":
    print(json.dumps(main(*sys.argv[1:2]), ensure_ascii=False, indent=1))
