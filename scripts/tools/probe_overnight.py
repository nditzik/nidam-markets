#!/usr/bin/env python3
"""בדיקה חד-פעמית (7.12.2026): מי מחזיר מחיר מהמסחר הלילי של נאסד"ק (21:00–04:00 ניו יורק)?
רץ כצעד זמני ב-update.yml וכותב data/_overnight_probe.json. למחוק אחרי שמחליטים על מקור."""
import json, time, urllib.request, http.cookiejar

UA = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0 Safari/537.36"
out = {"at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()), "now": int(time.time())}
jar = http.cookiejar.CookieJar()
opener = urllib.request.build_opener(urllib.request.HTTPCookieProcessor(jar))


def get(url, data=None, headers=None, raw=False):
    h = {"User-Agent": UA, "Accept": "application/json, text/plain, */*"}
    h.update(headers or {})
    req = urllib.request.Request(url, data=data, headers=h)
    try:
        with opener.open(req, timeout=15) as r:
            t = r.read().decode("utf-8", "replace")
            return t if raw else json.loads(t)
    except Exception as e:
        return {"_err": str(e)[:200]}


# 1. Yahoo chart
for sym in ("SPY", "QQQ", "NVDA"):
    for rng in ("1d", "5d"):
        d = get("https://query1.finance.yahoo.com/v8/finance/chart/%s?range=%s&interval=5m&includePrePost=true" % (sym, rng))
        try:
            res = d["chart"]["result"][0]
            m = res["meta"]
            ts = res.get("timestamp") or []
            cl = res["indicators"]["quote"][0]["close"]
            last = [(t, c) for t, c in zip(ts, cl) if c is not None][-3:]
            out["ychart_%s_%s" % (sym, rng)] = {
                "regularMarketPrice": m.get("regularMarketPrice"), "regularMarketTime": m.get("regularMarketTime"),
                "hasPrePostMarketData": m.get("hasPrePostMarketData"), "currentTradingPeriod": m.get("currentTradingPeriod"),
                "last": last, "ageMin": round((time.time() - last[-1][0]) / 60) if last else None,
                "metaKeys": sorted(m.keys())}
        except Exception as e:
            out["ychart_%s_%s" % (sym, rng)] = {"_err": str(e)[:120], "raw": str(d)[:200]}

# 2. Yahoo v7 quote (cookie + crumb)
get("https://fc.yahoo.com", raw=True)
crumb = get("https://query2.finance.yahoo.com/v1/test/getcrumb", raw=True)
out["crumb_ok"] = isinstance(crumb, str) and 0 < len(crumb) < 40
if out["crumb_ok"]:
    d = get("https://query2.finance.yahoo.com/v7/finance/quote?symbols=SPY,QQQ,NVDA&crumb=" + urllib.request.quote(crumb))
    try:
        rows = d["quoteResponse"]["result"]
        out["yquote"] = [{k: v for k, v in r.items() if any(s in k.lower() for s in ("overnight", "postmarket", "premarket", "marketstate", "regularmarketprice", "regularmarkettime", "symbol"))} for r in rows]
    except Exception as e:
        out["yquote"] = {"_err": str(e)[:120], "raw": str(d)[:300]}

# 3. Nasdaq
for sym, cls in (("SPY", "etf"), ("NVDA", "stocks")):
    d = get("https://api.nasdaq.com/api/quote/%s/info?assetclass=%s" % (sym, cls), headers={"Origin": "https://www.nasdaq.com", "Referer": "https://www.nasdaq.com/"})
    try:
        x = d["data"]
        out["nasdaq_" + sym] = {"marketStatus": x.get("marketStatus"), "primaryData": x.get("primaryData"), "secondaryData": x.get("secondaryData")}
    except Exception as e:
        out["nasdaq_" + sym] = {"_err": str(e)[:120], "raw": str(d)[:300]}

# 4. TradingView scanner — הרגיל + סמלי Blue Ocean (BOATS)
def tv(body):
    return get("https://scanner.tradingview.com/america/scan", data=json.dumps(body).encode(), headers={"Content-Type": "text/plain;charset=UTF-8"})

out["tv_regular"] = tv({"symbols": {"tickers": ["AMEX:SPY", "NASDAQ:QQQ", "NASDAQ:NVDA"]},
                        "columns": ["name", "close", "change", "premarket_close", "premarket_change", "postmarket_close", "postmarket_change"]})
out["tv_boats"] = tv({"symbols": {"tickers": ["BOATS:SPY", "BOATS:QQQ", "BOATS:NVDA"]}, "columns": ["name", "close", "change", "update_mode"]})
out["tv_global_boats"] = get("https://scanner.tradingview.com/global/scan", data=json.dumps({"symbols": {"tickers": ["BOATS:SPY", "BOATS:QQQ"]}, "columns": ["name", "close", "change"]}).encode(), headers={"Content-Type": "text/plain;charset=UTF-8"})
for col in ("overnight_close", "overnight_change", "postmarket_time", "premarket_time"):
    out["tv_col_" + col] = tv({"symbols": {"tickers": ["AMEX:SPY"]}, "columns": ["name", "close", col]})

with open("data/_overnight_probe.json", "w", encoding="utf-8") as f:
    json.dump(out, f, ensure_ascii=False, indent=1)
print(json.dumps(out, ensure_ascii=False)[:3000])
