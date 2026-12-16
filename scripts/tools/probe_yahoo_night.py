"""בדיקה זמנית (16.12.2026): מה Yahoo מחזיר לנרות יומיים בזמן המסחר הלילי (23/5) — האם הנר של אתמול חסר או מתויג אחרת."""
import json, urllib.request
from datetime import datetime, timezone
from zoneinfo import ZoneInfo
NY = ZoneInfo("America/New_York")
out = {"at": datetime.now(timezone.utc).isoformat(), "res": {}}
for sym in ("SPY", "ORCL"):
    for q in ("interval=1d&range=1mo", "interval=1d&period1=%d&period2=%d" % (int(datetime.now().timestamp()) - 20 * 86400, int(datetime.now().timestamp()) + 2 * 86400)):
        try:
            req = urllib.request.Request("https://query1.finance.yahoo.com/v8/finance/chart/%s?%s" % (sym, q), headers={"User-Agent": "Mozilla/5.0"})
            res = json.loads(urllib.request.urlopen(req, timeout=20).read().decode())["chart"]["result"][0]
            m = res.get("meta") or {}
            qq = res["indicators"]["quote"][0]
            rows = [[t, datetime.fromtimestamp(t, NY).isoformat(), qq["open"][i], qq["close"][i]] for i, t in enumerate(res.get("timestamp") or [])][-5:]
            out["res"][sym + " " + q[:30]] = {"gmtoffset": m.get("gmtoffset"), "regularMarketTime": m.get("regularMarketTime"),
                "currentTradingPeriod": m.get("currentTradingPeriod"), "marketState": m.get("marketState"), "last5": rows}
        except Exception as e:
            out["res"][sym + " " + q[:30]] = str(e)
json.dump(out, open("data/_probe_yahoo_night.json", "w"), indent=1, default=str)
print(json.dumps(out, default=str)[:3000])
