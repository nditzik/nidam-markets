#!/usr/bin/env python3
"""nyse_days.py — ימי מסחר בניו יורק (26.12.2026). אותו לוח כמו NYSE_HOLIDAYS ב-assets/app.js.
נולד כי שבוע שיום שישי שלו חג (25.12.2026, 1.1.2027) לא סוכם: הסיכום ודוח הסקטורים חיכו לסגירת שישי.
⏰ להוסיף את 2028 בסוף 2027, יחד עם app.js."""
from datetime import timedelta

HOLIDAYS = {
    "2026-01-01", "2026-01-19", "2026-02-16", "2026-04-03", "2026-05-25", "2026-06-19", "2026-07-03", "2026-09-07",
    "2026-11-26", "2026-12-25",
    "2027-01-01", "2027-01-18", "2027-02-15", "2027-03-26", "2027-05-31", "2027-06-18", "2027-07-05", "2027-09-06",
    "2027-11-25", "2027-12-24",
}


def is_trading(d):
    return d.weekday() < 5 and d.isoformat() not in HOLIDAYS


def week_friday(d):
    """יום שישי הקלנדרי של השבוע (שני–ראשון) של d."""
    return d + timedelta(days=4 - d.weekday())


def last_trading(d):
    """יום המסחר האחרון שלפני d או d עצמו."""
    while not is_trading(d):
        d -= timedelta(days=1)
    return d
