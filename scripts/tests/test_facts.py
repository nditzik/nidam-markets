"""python3 scripts/tests/test_facts.py — בלי רשת."""
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
from align_sectors import align  # noqa: E402
from check_facts import check  # noqa: E402

D = {"IT": -.13, "FIN": -.18, "HC": -.07, "CD": -.42, "COM": -.89, "IND": 0.0, "CS": .29, "ENE": .35, "MAT": .3, "UTL": -.14, "RE": .02}
srs = {"days": [{"date": "2026-12-28", "d1": {k: [v, 0] for k, v in D.items()}, "rs": {k: [1, 1] if k in ("COM", "IND") else [1, -1] for k in D}}]}
srs["days"][0]["rs"]["COM"] = [1, 2]
hist = {"days": [{"date": "2026-12-24", "vix": 14.82}, {"date": "2026-12-28", "vix": 15.43}]}
old = "היום הובילו: צריכה בסיסית +0.4%. פיגרו: אנרגיה -0.6%."
ind = {"date": "2026-12-28", "aiSummary": {"blocks": [{"lines": [old, "אחר"]}], "paragraphs": [old, "מנהיגות מתמשכת (RS): אנרגיה."]},
       "rotation": {"sectorRs": {"ENE": {}}}, "conclusion": {"conclusion": "מנהיגות מצטמצמת (אנרגיה · נדל\"ן) · אופציות"}}
assert align(ind, srs) and not align(ind, srs)
assert ind["aiSummary"]["paragraphs"][0].startswith("היום הובילו: אנרגיה +0.35%") and "פיגרו: תקשורת -0.89%" in ind["aiSummary"]["blocks"][0]["lines"][0]
assert ind["aiSummary"]["blocks"][0]["lines"][1] == "אחר" and "(תקשורת · תעשייה)" in ind["conclusion"]["conclusion"]
other = {"date": "2026-12-29", "aiSummary": {"paragraphs": [old]}}
assert not align(other, srs) and other["aiSummary"]["paragraphs"] == [old]      # תאריך אחר — לא נוגעים


def n(market, date="2026-12-28"):
    return len(check({"date": date, "home": {"market": market}}, hist, srs))


assert n("ה-VIX ירד ל-15.4.") == 1 and n("ה-VIX עלה ל-15.4.") == 0 and n("המדד ירד, וה-VIX מתחת לממוצע.") == 0
assert n("האנרגיה פיגרה.") == 1 and n("האנרגיה הובילה.") == 0 and n("התקשורת הובילה.") == 1 and n("התקשורת פיגרה.") == 0
assert n("ה-VIX ירד, האנרגיה פיגרה.", "2026-12-29") == 0
print("OK")
