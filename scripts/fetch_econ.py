#!/usr/bin/env python3
"""
fetch_econ.py — נתוני מאקרו "צפי מול בפועל" אל data/econ.json.

מקור: היומן הכלכלי הציבורי של TradingView (economic-calendar.tradingview.com) —
מחזיר forecast/previous/actual; "בפועל" מתעדכן אצלם תוך דקות מהפרסום, וה-Action
שרץ כל רבע שעה מכניס אותו לאתר מיד.

ליבה בלבד (לפי החלטת איציק 2026-08-07): תעסוקה+אבטלה, CPI (+ליבה), PPI (+ליבה),
PCE ליבה, ריבית הפד, תמ"ג. כיוון-ההפתעה קובע צבע: NFP/תמ"ג — גבוה=טוב;
אבטלה/אינפלציה — גבוה=רע; ריבית — ניטרלי.

עמידות: כשל → משאיר econ.json קיים.
"""
import json
import os
import sys
import time
import urllib.request
from datetime import datetime, timezone, timedelta
from iltime import il_off   # שעון ישראל אמיתי (zoneinfo), ראו iltime.py

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
OUT = os.path.join(ROOT, "data", "econ.json")
API = "https://economic-calendar.tradingview.com/events?from={}&to={}&countries=US"
UA = {"User-Agent": "Mozilla/5.0 (compatible; nidam-markets-bot)",
      "Origin": "https://www.tradingview.com"}

PAST_DAYS = 10      # כמה אחורה (לשורות "פורסמו")
AHEAD_DAYS = 40     # כמה קדימה (לשורות "בקרוב")

# title מדויק ב-TV → (שם עברי, יחידה, כיוון: +1 גבוה=טוב / -1 גבוה=רע / 0 ניטרלי)
TRACK = {
    "Non Farm Payrolls":            ("תעסוקה NFP",        "K", +1),
    "Unemployment Rate":            ("שיעור אבטלה",       "%", -1),
    "Inflation Rate MoM":           ("CPI חודשי",         "%", -1),
    "Inflation Rate YoY":           ("CPI שנתי",          "%", -1),
    "Core Inflation Rate MoM":      ("CPI ליבה חודשי",    "%", -1),
    "Core Inflation Rate YoY":      ("CPI ליבה שנתי",     "%", -1),
    "PPI MoM":                      ("PPI חודשי",         "%", -1),
    "Core PPI MoM":                 ("PPI ליבה חודשי",    "%", -1),
    "Core PCE Price Index MoM":     ("PCE ליבה חודשי",    "%", -1),
    "Core PCE Price Index YoY":     ("PCE ליבה שנתי",     "%", -1),
    "Fed Interest Rate Decision":   ("ריבית הפד",         "%", 0),
    # 8.12.2026: היומן של TradingView קורא להחלטה "Interest Rate" (נמצא ב-_meta.fedTitles) — לכן 9.12 לא נכנסה
    "Interest Rate":                ("ריבית הפד",         "%", 0),
    "GDP Growth Rate QoQ Adv":      ("תמ\"ג רבעוני (ראשוני)", "%", +1),
    "GDP Growth Rate QoQ 2nd Est":  ("תמ\"ג רבעוני (עדכון)",  "%", +1),
    "GDP Growth Rate QoQ Final":    ("תמ\"ג רבעוני (סופי)",   "%", +1),
}


def israel_stamp():
    now = datetime.now(timezone.utc)
    off = il_off(now)
    return (now + timedelta(hours=off)).strftime("%d/%m/%Y %H:%M")


def il_of(iso_utc):
    """'2026-08-07T12:30:00.000Z' → ('7.8', '15:30') בשעון ישראל."""
    try:
        dt = datetime.fromisoformat(iso_utc.replace("Z", "+00:00"))
    except ValueError:
        return "", ""
    off = il_off(dt)
    il = dt.astimezone(timezone(timedelta(hours=off)))
    return "%d.%d" % (il.day, il.month), il.strftime("%H:%M")


def fmt_val(v, unit):
    """מספר → מחרוזת תצוגה ('80K', '4.2%', '-23K'). None → None."""
    if v is None:
        return None
    s = ("%g" % v)
    return s + unit


POLL_TRIES, POLL_SEC, POLL_WINDOW_MIN = 4, 30, 20


def fetch_rows(frm, to):
    err = None
    for attempt, tmo in enumerate((20, 30, 40), 1):
        try:
            req = urllib.request.Request(API.format(frm, to), headers=UA)
            with urllib.request.urlopen(req, timeout=tmo) as r:
                d = json.loads(r.read().decode("utf-8"))
            return d.get("result") or []
        except Exception as e:
            err = e
            print(f"[warn] משיכת היומן נכשלה (ניסיון {attempt}/3): {e}")
            if attempt < 3:
                time.sleep(4)
    print(f"[warn] משיכת היומן נכשלה בכל הניסיונות: {err}")
    return None


def pending(rows, now):
    """אירועי ליבה שמועדם עבר לפני פחות מ-POLL_WINDOW_MIN דקות ועדיין בלי actual."""
    out = []
    for x in rows:
        if (x.get("title") or "") not in TRACK or x.get("actual") is not None:
            continue
        try:
            t = datetime.strptime((x.get("date") or "")[:19], "%Y-%m-%dT%H:%M:%S").replace(tzinfo=timezone.utc)
        except ValueError:
            continue
        if timedelta(0) <= now - t <= timedelta(minutes=POLL_WINDOW_MIN):
            out.append(TRACK[x["title"]][0])
    return out


def main():
    now = datetime.now(timezone.utc)
    frm = (now - timedelta(days=PAST_DAYS)).strftime("%Y-%m-%dT00:00:00.000Z")
    to = (now + timedelta(days=AHEAD_DAYS)).strftime("%Y-%m-%dT00:00:00.000Z")
    # 6.11.2026: ברגע הפרסום (NFP 15:30) היומן של TradingView עמוס — שתי ריצות ברצף נפלו על
    # "read operation timed out" אחרי 25 שנ', ו"בפועל" לא נכנס חצי שעה. שלושה ניסיונות, זמן עולה.
    rows = fetch_rows(frm, to)
    if rows is None:
        return 0 if os.path.exists(OUT) else 1
    # ...ואחרי שהיומן עונה: אירוע ליבה שמועדו עבר לפני פחות מ-20 דק' ועדיין בלי "בפועל" —
    # מחכים בתוך הריצה (עד 4×30 שנ'), כדי שהריצה של 15:45 תביא את הנתון לפני רוטינת 15:50.
    for poll in range(1, POLL_TRIES + 1):
        pend = pending(rows, datetime.now(timezone.utc))
        if not pend:
            break
        print(f"[wait] {', '.join(pend)} — פורסם ועדיין בלי 'בפועל', ממתין {POLL_SEC} שנ' ({poll}/{POLL_TRIES})")
        time.sleep(POLL_SEC)
        again = fetch_rows(frm, to)
        if again is not None:
            rows = again

    events = []
    for x in rows:
        t = x.get("title") or ""
        if t not in TRACK:
            continue
        he, unit, direction = TRACK[t]
        il_d, il_t = il_of(x.get("date") or "")
        fc, actual, prev = x.get("forecast"), x.get("actual"), x.get("previous")
        surprise = None   # צבע השורה כשפורסם: good/bad/inline (=בדיוק בצפי או בלי כיוון)
        if actual is not None and fc is not None:
            if direction == 0 or actual == fc:
                surprise = "inline"
            else:
                surprise = "good" if (actual > fc) == (direction > 0) else "bad"
        events.append({
            "date": (x.get("date") or "")[:16],
            "ilDate": il_d, "ilTime": il_t,
            "he": he,
            "period": x.get("period") or "",
            "forecast": fmt_val(fc, unit),
            "previous": fmt_val(prev, unit),
            "actual": fmt_val(actual, unit),
            "surprise": surprise,
        })

    if not events:
        print("[warn] אף אירוע ליבה לא נמצא בחלון.")
        return 0 if os.path.exists(OUT) else 1

    # 7.12.2026 (איציק: "אירוע הפד לא מופיע ברשימת האירועים ביום ד'"): היומן של TradingView לא החזיר את
    # החלטת הריבית של 9.12. רשת ביטחון: יום החלטה מלוח הישיבות של הפד (scripts/fomc.py) שנמצא בחלון
    # ואין לו שורת "ריבית הפד" מהיומן באותו יום → נוסף כאירוע בלי צפי (`static`). כשהיומן כן מחזיר — הוא גובר.
    fed_titles = sorted({(x.get("title") or "") for x in rows
                         if any(k in (x.get("title") or "") for k in ("Fed ", "FOMC", "Interest Rate"))})
    try:
        import fomc
        lo, hi = (now - timedelta(days=PAST_DAYS)).strftime("%Y-%m-%d"), (now + timedelta(days=AHEAD_DAYS)).strftime("%Y-%m-%d")
        for day in fomc.FOMC_DAYS:
            if lo <= day <= hi and not any(e["he"] == "ריבית הפד" and e["date"][:10] == day for e in events):
                iso = fomc.decision_utc(day)
                il_d, il_t = il_of(iso + ":00Z")
                events.append({"date": iso, "ilDate": il_d, "ilTime": il_t, "he": "ריבית הפד", "period": "",
                               "forecast": None, "previous": None, "actual": None, "surprise": None, "static": True})
                print(f"[fomc] נוסף מלוח הישיבות: {day} {il_t} (היומן לא החזיר)")
    except Exception as e:
        print(f"[warn] fomc: {e}")

    events.sort(key=lambda e: e["date"])
    payload = {"events": events,
               "_meta": {"updatedAt": israel_stamp(), "source": "TradingView econ calendar", "fedTitles": fed_titles[:12]}}
    os.makedirs(os.path.dirname(OUT), exist_ok=True)
    with open(OUT, "w", encoding="utf-8") as f:
        json.dump(payload, f, ensure_ascii=False, indent=1)
    released = sum(1 for e in events if e["actual"] is not None)
    print(f"[done] {len(events)} אירועי ליבה ({released} עם 'בפועל')")
    return 0


if __name__ == "__main__":
    sys.exit(main())
