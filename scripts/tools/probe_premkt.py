"""בדיקה זמנית (18.12.2026): מה מחזירים Yahoo ו-Nasdaq לתעודות הסקטור בזמן הפרה-מרקט — האם יש נר טרי של הבוקר."""
import json, urllib.request
from datetime import datetime, timezone
from zoneinfo import ZoneInfo
NY = ZoneInfo("America/New_York")
UA = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0 Safari/537.36"
out = {"at": datetime.now(timezone.utc).isoformat(), "res": {}}


def get(url, extra=None):
    h = {"User-Agent": UA, "Accept": "application/json, text/plain, */*"}
    h.update(extra or {})
    return json.loads(urllib.request.urlopen(urllib.request.Request(url, headers=h), timeout=20).read().decode())


for sym in ("XLK", "XLE", "SPY"):
    for q in ("range=1d&interval=5m&includePrePost=true", "range=2d&interval=5m&includePrePost=true", "range=1d&interval=1m&includePrePost=true"):
        k = "%s yahoo %s" % (sym, q[:9] + q[-25:])
        try:
            res = get("https://query1.finance.yahoo.com/v8/finance/chart/%s?%s" % (sym, q))["chart"]["result"][0]
            m = res.get("meta") or {}
            cl = res["indicators"]["quote"][0]["close"]
            ts = res.get("timestamp") or []
            last = [[datetime.fromtimestamp(t, NY).strftime("%m-%d %H:%M"), cl[i]] for i, t in enumerate(ts) if cl[i] is not None][-4:]
            out["res"][k] = {"regularMarketPrice": m.get("regularMarketPrice"), "regularMarketTime": m.get("regularMarketTime") and datetime.fromtimestamp(m["regularMarketTime"], NY).strftime("%m-%d %H:%M"),
                             "chartPreviousClose": m.get("chartPreviousClose"), "previousClose": m.get("previousClose"),
                             "tradingPeriods": m.get("currentTradingPeriod"), "n": len(ts), "last": last}
        except Exception as e:
            out["res"][k] = "ERR " + str(e)[:200]
    try:
        d = get("https://api.nasdaq.com/api/quote/%s/info?assetclass=etf" % sym, {"Origin": "https://www.nasdaq.com", "Referer": "https://www.nasdaq.com/"})["data"]
        out["res"][sym + " nasdaq"] = {"marketStatus": d.get("marketStatus"), "primaryData": d.get("primaryData"), "secondaryData": d.get("secondaryData")}
    except Exception as e:
        out["res"][sym + " nasdaq"] = "ERR " + str(e)[:200]
json.dump(out, open("data/_probe_premkt.json", "w"), indent=1, ensure_ascii=False, default=str)
print(json.dumps(out, default=str)[:4000])
