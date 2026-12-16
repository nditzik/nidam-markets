"""16.12.2026: מאז המסחר הלילי (23/5, מ-6.12.2026) Yahoo מחזיר בשעות הלילה (20:00–04:00 ניו יורק) את הנר היומי
של יום המסחר שנסגר עם close/high/low/volume ריקים (open קיים) — נבדק על ה-runner ב-scripts/tools/probe_yahoo_night.py.
הסגירה עצמה נמצאת ב-meta.regularMarketPrice. fill_last(res) משלים את הנר האחרון של תשובת interval=1d,
רק כשהיום שלו הוא יום ה-regularMarketTime והסשן הרגיל כבר נסגר (regularMarketTime >= regular.end)."""
from datetime import datetime, timezone


def fill_last(res):
    try:
        m = res.get("meta") or {}
        ts = res.get("timestamp") or []
        q = ((res.get("indicators") or {}).get("quote") or [{}])[0]
        closes = q.get("close") or []
        if not ts or not closes or closes[-1] is not None:
            return res
        px, mt = m.get("regularMarketPrice"), m.get("regularMarketTime") or 0
        reg = ((m.get("currentTradingPeriod") or {}).get("regular") or {})
        off = m.get("gmtoffset") or 0
        day = lambda t: datetime.fromtimestamp(t + off, timezone.utc).date()
        if px is None or not reg.get("end") or mt < reg["end"] or day(ts[-1]) != day(mt):
            return res
        i = len(ts) - 1
        q["close"][i] = px
        if q.get("high") is not None and q["high"][i] is None:
            q["high"][i] = max(v for v in (m.get("regularMarketDayHigh"), px, (q.get("open") or [None])[i]) if v is not None)
        if q.get("low") is not None and q["low"][i] is None:
            q["low"][i] = min(v for v in (m.get("regularMarketDayLow"), px, (q.get("open") or [None])[i]) if v is not None)
        if q.get("volume") is not None and q["volume"][i] is None:
            q["volume"][i] = m.get("regularMarketVolume") or 0
        adj = (res.get("indicators") or {}).get("adjclose")
        if adj and adj[0].get("adjclose") and adj[0]["adjclose"][i] is None:
            adj[0]["adjclose"][i] = px
    except Exception:
        pass
    return res
