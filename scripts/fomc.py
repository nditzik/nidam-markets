"""מועדי החלטות הריבית של הפד (יום ההודעה, 14:00 ניו יורק) — רשת ביטחון ליומן ולתווית ההימור.
7.12.2026: היומן של TradingView לא החזיר את "Fed Interest Rate Decision" של 9.12 והאירוע לא הופיע באתר
(רק בכותרת), ותווית ההימור הציגה 10.12 (תאריך הסיום של השוק ב-Polymarket, UTC).
הרשימה = לוח הישיבות שהפד מפרסם מראש. ⏰ להוסיף את 2027 כשמאמתים מול federalreserve.gov."""
from datetime import datetime, timedelta
from iltime import NY

FOMC_DAYS = ["2026-12-09"]


def decision_utc(day):
    """יום ההודעה (YYYY-MM-DD) → 'YYYY-MM-DDTHH:MM' ב-UTC (14:00 ניו יורק)."""
    y, m, d = (int(x) for x in day.split("-"))
    t = datetime(y, m, d, 14, 0, tzinfo=NY)
    return (t - t.utcoffset()).strftime("%Y-%m-%dT%H:%M")


def near(day_iso, back=2, fwd=1):
    """יום החלטה מהרשימה שנמצא עד `back` ימים לפני / `fwd` אחרי day_iso; None כשאין."""
    try:
        d0 = datetime.strptime(day_iso[:10], "%Y-%m-%d")
    except ValueError:
        return None
    for f in FOMC_DAYS:
        d = datetime.strptime(f, "%Y-%m-%d")
        if d0 - timedelta(days=back) <= d <= d0 + timedelta(days=fwd):
            return f
    return None
