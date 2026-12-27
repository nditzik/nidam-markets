"""python3 scripts/tests/test_stories.py — בלי רשת."""
import json
import os
import sys
import tempfile
from datetime import datetime, timezone
from email.message import EmailMessage

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
import check_headline as ch  # noqa: E402
import stories as st  # noqa: E402

ONE = """
סיפור %d
כותרת: סין מאיימת בצעדי נגד: שלב %d
תחום: העולם
מה קרה: ביום שישי דובר משרד החוץ הזהיר.
משפט שני.
2. הרקע: החוק עבר.
**למה זה חשוב:** שבבים הם נושא רגיש.
הצד השני: לא ידוע מתי יחתום.
סטטוס: דווח בתקשורת
מקורות:
- Al Jazeera: https://a.example/x%d
- ABC: https://b.example/s?id=%d
"""


def mail(n, date, rich=False):
    m = EmailMessage()
    m["Subject"], m["From"], m["Date"], m["Message-ID"] = "Daily Stories – 26.12.2026", "x <nditzik@gmail.com>", date, "<%s>" % date
    body = "Daily Stories\n" + "".join(ONE % (i, i, i, i) for i in range(1, n + 1))
    if rich:
        m.set_content("<div>" + body.replace("\n", "<br>").replace("&", "&amp;") + "</div>", subtype="html")
    else:
        m.set_content(body)
    return m


root = tempfile.mkdtemp()
os.makedirs(root + "/data")
D1, D2 = "Sat, 26 Dec 2026 13:42:15 +0200", "Sat, 26 Dec 2026 23:45:00 +0200"
now = datetime(2026, 12, 27, 5, 0, tzinfo=timezone.utc)
assert st.gate(root, now).startswith("SKIP")
st.relay(root, mail(2, D1)); assert not os.path.exists(root + "/data/stories/inbox.json")
st.relay(root, mail(7, D1))
box = json.load(open(root + "/data/stories/inbox.json"))
a = box["items"][0]
assert len(box["items"]) == 7 and a["what"].endswith("משפט שני.") and a["why"] == "שבבים הם נושא רגיש." and a["background"] == "החוק עבר."
assert a["title"] == "סין מאיימת בצעדי נגד: שלב 1" and [s["url"] for s in a["sources"]] == ["https://a.example/x1", "https://b.example/s?id=1"]
assert a["sources"][0]["name"] == "Al Jazeera"
assert st.gate(root, now) == "WRITE"
item = {"kind": "העולם", "title": "סין מזהירה מפני חוק השבבים", "what": "א" * 60, "why": "ב" * 40, "open": "ג" * 20,
        "status": "דעה", "srcLabel": "Al Jazeera", "url": "https://a.example/x1"}
f = root + "/d.json"


def pub(items):
    json.dump({"items": items}, open(f, "w"))
    return st.publish(f, root, now)


assert pub([item] * 2) == 2 and pub([dict(item, url="https://evil.example")] * 3) == 2 and pub([dict(item, what="המניה ירדה " + "-3% " + "א" * 40)] * 3) == 2
assert not os.path.exists(root + "/data/stories.json")
assert pub([item] * 4) == 0 and st.gate(root, now).startswith("SKIP")
st.relay(root, mail(5, D2, rich=True))          # מייל שני עם אותו תאריך בנושא — נקלט ופותח את השער
box = json.load(open(root + "/data/stories/inbox.json"))
assert len(box["items"]) == 5 and box["items"][1]["sources"][1]["url"] == "https://b.example/s?id=2", box["items"][1]
assert st.gate(root, now) == "WRITE"
st.relay(root, mail(7, D1)); assert len(json.load(open(root + "/data/stories/inbox.json"))["items"]) == 5
assert st.gate(root, datetime(2026, 12, 29, tzinfo=timezone.utc)).startswith("SKIP")
assert ch.check("המיזוג עם SpaceX ירד מהפרק, וטסלה צנחה 12%") == [] and ch.check("הבורסה עלתה, אבל רוב המניות ירדו") == []
assert len(ch.check("S&P 500 עלה 0.82%, VIX צנח ל-15.7: נתוני אינפלציה רגועים, אך האופציות דוביות שוב")) >= 3
assert ch.check("הבורסה עלתה היום", ["הבורסה עלתה אתמול"])
good = {"what": "א" * 80, "also": "ב" * 40, "market": "S&P 500 עלה 1.2% היום, ורוב המניות עלו איתו.", "next": "ביום רביעי פרוטוקול הפד."}
assert ch.check_home(good) == [] and len(ch.check_home(dict(good, what="VIX " + "א" * 80, market="המדד עלה " + "א" * 40, next=""))) == 3
for bad in ("העסקאות על ה-SPY ירדו 1% השבוע, וזה היה חריג מאוד.", "S&P 500 עלה 1.2% השבוע, אבל האופציות נשארו דובי.", "S&P 500 עלה 1.2% השבוע, אבל האופציות דוביות מאוד."):
    assert len(ch.check_home(dict(good, market=bad))) == 1, bad
assert ch.check_home(dict(good, market="S&P 500 עלה 1.2% השבוע, אחרי דיווח מדובאי ושורת נתונים.")) == []
fc = {"time": "14:50", "headline": "הפד העלה ריבית, וביום רביעי נדע מה נאמר בחדר", "tldr": "למעלה מושך שבוע חזק. למטה מושך הפד.", "action": "א · ב · ג", "forecast": {"bear": ["ירידה ב-53% מהשנים."], "bull": []}}
assert ch.check_forecast(fc) == [] and len(ch.check_forecast(dict(fc, time="07:50", home={"what": "x"}, action="א · ב · ג · ד", tldr="דובי " * 60))) == 5
assert len(ch.check_forecast(dict(fc, headline="שבוע דליל עם נטייה קלה לירידה, והפד במרכז"))) == 1
print("OK")
