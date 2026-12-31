"""בדיקה (31.12.2026): מה כל מקור מחזיר לחוזים — מחיר, גיל הציטוט, סגירה קודמת ונרות יומיים."""
import json, sys, time, urllib.parse, urllib.request
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime
from zoneinfo import ZoneInfo
NY = ZoneInfo("America/New_York")
UA = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0 Safari/537.36"
f = lambda t: t and datetime.fromtimestamp(t, NY).strftime("%m-%d %H:%M")

def get(u, body=None, h=None):
    r = urllib.request.Request(u, data=body, headers={"User-Agent": UA, "Accept": "application/json", **(h or {})})
    return json.loads(urllib.request.urlopen(r, timeout=15).read().decode())

def y(a):
    host, sym, q = a
    try:
        r = get("https://%s.finance.yahoo.com/v8/finance/chart/%s?%s" % (host, urllib.parse.quote(sym), q))["chart"]["result"][0]
        m = r["meta"]; c = r["indicators"]["quote"][0]["close"]
        l = [(f(t), round(x, 2)) for t, x in zip(r.get("timestamp") or [], c) if x is not None]
        return "%s %s %-45s px=%s @%s cpc=%s pc=%s last=%s" % (host, sym, q, m.get("regularMarketPrice"), f(m.get("regularMarketTime")), m.get("chartPreviousClose"), m.get("previousClose"), l[-6:] if "1d&range=10d" in q else l[-2:])
    except Exception as e:
        return "%s %s %s ERR %s" % (host, sym, q, str(e)[:120])

print("now NY", datetime.now(NY).strftime("%m-%d %H:%M:%S"))
jobs = [(h, s, q) for s in ("ES=F", "NQ=F", "BZ=F") for h in ("query1", "query2") for q in
        ("interval=15m&range=1d", "range=1d&interval=5m&includePrePost=true", "interval=1m&range=1d", "interval=5m&range=5d", "interval=1d&range=10d")]
with ThreadPoolExecutor(6) as ex:
    for x in ex.map(y, jobs): print(x)
try:
    d = get("https://shy-recipe-9a10.nditzik.workers.dev/quotes?s=ES%3DF,NQ%3DF,BZ%3DF,SPY,DX-Y.NYB,%5ETNX", h={"Origin": "https://nditzik.github.io"})
    print("WORKER", d.get("at"))
    for k, v in d["quotes"].items(): print("  ", k, {**v, "t": f(v["t"]), "et": f(v["et"])})
except Exception as e: print("WORKER ERR", e)
for t, cols in ((["CME_MINI:ES1!", "CME_MINI:NQ1!", "ICEEUR:BRN1!", "NYMEX:BZ1!"], ["name", "close", "change", "change_abs", "update_mode", "last_bar_update_time", "settlement_price", "prev_close_price"]),
                (["CME_MINI:ES1!", "CME_MINI:NQ1!", "ICEEUR:BRN1!", "NYMEX:BZ1!"], ["name", "close", "change", "change_abs", "update_mode", "close[1]", "open", "close|15"])):
    try: print("TV", json.dumps(get("https://scanner.tradingview.com/futures/scan", json.dumps({"symbols": {"tickers": t}, "columns": cols}).encode())["data"]))
    except Exception as e: print("TV ERR", e, getattr(e, "read", lambda: b"")()[:200])
