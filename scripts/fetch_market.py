#!/usr/bin/env python3
"""
fetch_market.py — מושך מחירי שוק חיים מ-Yahoo Finance (צד שרת, בלי CORS)
ומייצר data/market.json לסרט המחירים בדף הבית.

רץ בכל הרצת Action (כל 15 דק'). עמידות: כשל בסמל בודד → מדלג; כשל מלא → משאיר קיים.
"""
import json
import os
import sys
import urllib.parse
import urllib.request
from datetime import datetime, timezone, timedelta
from iltime import il_off, NY   # שעון ישראל/ניו יורק אמיתי (zoneinfo), ראו iltime.py

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
OUT = os.path.join(ROOT, "data", "market.json")

UA = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36"

# key, תווית, סמל Yahoo, מספר ספרות אחרי הנקודה
# es/nq/usdils מוצגים בשורה הקבועה מתחת לרצועה (לא בגלילה) — ראה renderMarketTicker
SYMBOLS = [
    ("es", "חוזה S&P", "ES=F", 2),
    ("nq", "חוזה Nasdaq", "NQ=F", 2),
    ("usdils", "דולר/שקל", "ILS=X", 3),
    ("spy", "SPY", "SPY", 2),
    ("qqq", "QQQ", "QQQ", 2),
    ("iwm", "IWM", "IWM", 2),
    ("vix", "VIX", "^VIX", 2),
    ("tnx", "אג\"ח 10Y", "^TNX", 3),
    ("dxy", "DXY", "DX-Y.NYB", 2),
    ("brent", "ברנט", "BZ=F", 2),     # 10.10.2026: לכותרת סוף השבוע בבית (לא ברצועה — order ב-renderMarketTicker)
]


def israel_stamp():
    now = datetime.now(timezone.utc)
    off = il_off(now)
    return (now + timedelta(hours=off)).strftime("%d/%m/%Y %H:%M")


def quote(sym):
    # interval=15m נותן גם סדרה תוך-יומית לגרף-המיני שבכותרת
    url = ("https://query1.finance.yahoo.com/v8/finance/chart/"
           + urllib.parse.quote(sym) + "?interval=15m&range=1d")
    req = urllib.request.Request(url, headers={"User-Agent": UA})
    with urllib.request.urlopen(req, timeout=15) as r:
        d = json.loads(r.read().decode("utf-8"))
    res = d["chart"]["result"][0]
    m = res["meta"]
    price = m.get("regularMarketPrice")
    prev = m.get("chartPreviousClose") or m.get("previousClose")
    chg = (price / prev - 1) * 100 if price and prev else None
    closes = []
    try:
        closes = [c for c in res["indicators"]["quote"][0]["close"] if c is not None]
    except (KeyError, IndexError, TypeError):
        pass
    if len(closes) > 26:   # דילול ל-26 נקודות לכל היותר
        step = len(closes) / 26.0
        closes = [closes[int(i * step)] for i in range(26)]
    spark = [round(c, 4) for c in closes]
    return price, chg, prev, spark, m.get("regularMarketTime")


def _chart(sym, rng):
    url = ("https://query1.finance.yahoo.com/v8/finance/chart/" + urllib.parse.quote(sym) + "?interval=1d&range=" + rng)
    req = urllib.request.Request(url, headers={"User-Agent": UA})
    with urllib.request.urlopen(req, timeout=15) as r:
        return json.loads(r.read().decode("utf-8"))["chart"]["result"][0]


def _daily(sym, rng):
    return [c for c in _chart(sym, rng)["indicators"]["quote"][0]["close"] if c is not None]


def vix_prev(ts):
    """סגירת ה-VIX של יום המסחר שלפני הציטוט (24.12.2026, איציק). chartPreviousClose של Yahoo ל-^VIX מחזיר
    לפעמים את הסגירה של לפני יומיים (156 מ-790 ריצות מ-16.12; ב-22.12 הוצג ‎-0.23% כשה-VIX עלה 2.06%).
    מקורות: הסגירות השמורות ב-history.json והנרות היומיים של Yahoo — התאריך המאוחר שלפני יום הציטוט;
    באותו תאריך השמור גובר. אין אף אחד → None (נשאר מה ש-Yahoo נתן)."""
    if not ts:
        return None
    qday = datetime.fromtimestamp(ts, NY).date()
    best = None
    try:
        res = _chart("^VIX", "1mo")
        for t, c in zip(res.get("timestamp") or [], res["indicators"]["quote"][0]["close"]):
            d = datetime.fromtimestamp(t, NY).date()
            if c is not None and d < qday and (best is None or d > best[0]):
                best = (d, c)
    except Exception as e:
        print(f"[warn] vix daily: {e}")
    try:
        with open(os.path.join(os.path.dirname(OUT), "history.json"), encoding="utf-8") as f:
            for r in json.load(f).get("days", []):
                d = datetime.strptime(r["date"], "%Y-%m-%d").date()
                if r.get("vix") and d < qday and (best is None or d >= best[0]):
                    best = (d, r["vix"])
    except Exception as e:
        print(f"[warn] vix history: {e}")
    return best[1] if best and (qday - best[0]).days <= 5 else None


def trade_day(ts):
    """יום המסחר של ציטוט חוזה/דולר: התאריך בניו יורק, ומ-18:00 (פתיחת הסשן הבא) היום שאחריו."""
    t = datetime.fromtimestamp(ts, NY)
    return (t + timedelta(days=1)).date() if t.hour >= 18 else t.date()


def tv_futures():
    """חוזים מהסורק של TradingView: {key: (מחיר, סטלמנט קודם, זמן)}. נדחה ב-10 דק'."""
    keys = {"ES1!": "es", "NQ1!": "nq", "BRN1!": "brent"}
    body = {"symbols": {"tickers": ["CME_MINI:ES1!", "CME_MINI:NQ1!", "ICEEUR:BRN1!"]},
            "columns": ["name", "close", "close[1]", "last_bar_update_time"]}
    req = urllib.request.Request("https://scanner.tradingview.com/futures/scan", data=json.dumps(body).encode(),
                                 headers={"User-Agent": UA})
    with urllib.request.urlopen(req, timeout=15) as r:
        rows = json.loads(r.read().decode("utf-8")).get("data") or []
    return {keys[x["d"][0]]: tuple(x["d"][1:4]) for x in rows if x["d"][0] in keys and all(x["d"][1:4])}


def near(a, b, tol=0.0005):
    return bool(a and b) and abs(a / b - 1) < tol


def settle_prev(price, cpc, ts, bars, tv=None):
    """הסגירה הקודמת האמיתית (31.12.2026, איציק: "הרצועה של החוזים לא נכונה" — ‎-1.01% במקום ‎-0.17%).
    chartPreviousClose של Yahoo נשאר לפעמים על הסטלמנט של לפני יומיים. bars = נרות יומיים [(ts, close)]:
      cpc = הנר האחרון שלפני יום המסחר של הציטוט → תקין; cpc = הנר שלפניו → תקוע, לוקחים את האחרון;
      לא זה ולא זה (הנרות על חוזה אחר, ימי גלגול — ברנט) → הסטלמנט של TradingView אם זה אותו חוזה; אחרת cpc."""
    day, by = trade_day(ts), {}
    for t, c in bars:
        if c is not None and trade_day(t) < day:
            by[trade_day(t)] = c
    ds = sorted(by)[-2:]
    if ds and (day - ds[-1]).days <= 5:
        if not cpc or near(cpc, by[ds[-1]]) or (len(ds) > 1 and near(cpc, by[ds[0]])):
            return by[ds[-1]]
    if tv and near(tv[0], price, 0.015) and trade_day(tv[2]) == day:
        return tv[1]
    return cpc


def fix_future(key, price, cpc, ts, tv):
    """→ (מחיר, סגירה קודמת, זמן). המחיר של Yahoo לחוזים מתעדכן מאז 30.12 רק פעם בשעה, לכן כשהסורק של
    TradingView על אותו חוזה (אותו סטלמנט) ועדכני יותר — המחיר ממנו."""
    sym = next(x[2] for x in SYMBOLS if x[0] == key)
    try:
        res = _chart(sym, "10d")
        bars = list(zip(res.get("timestamp") or [], res["indicators"]["quote"][0]["close"]))
    except Exception as e:
        print(f"[warn] {key} daily: {e}")
        bars = []
    q = tv.get(key)
    prev = settle_prev(price, cpc, ts, bars, q)
    if prev and cpc and not near(prev, cpc, 0.0001):
        print(f"[{key}] סגירה קודמת {prev} (Yahoo נתן {cpc})")
    if q and q[2] > ts and near(q[1], prev) and trade_day(q[2]) == trade_day(ts):
        price, ts = q[0], int(q[2])
    return price, prev, ts


def vix_light(prev):
    """רמזור VIX (27.9.2026, איציק). מחקר 2005–2026 (scratchpad/research_vix.py, נשמר בזיכרון):
    הסימן היחיד שעבד בכל תקופה = VIX שעולה ביחס לממוצע 50 שלו כשהמדד ליד השיא (10%+ מעל: 18% מהמקרים →
    תיקון 5% תוך 20 יום, מול 11% בסיס). VIX נמוך = *פחות* תיקונים. לכן:
      green  — VIX מתחת לממוצע 50            (או בין 0% ל-10% מעל, אם לא היה צהוב לפני — היסטרזיס)
      yellow — VIX ≥10% מעל ממוצע 50; נכבה רק כשה-VIX חוזר מתחת לממוצע        (reason nearHighVixUp)
      red    — S&P 500 ≥3% מתחת לשיא 52 השבועות (הירידה בפועל)
    4.12.2026 (איציק: "VIX 18.5 מתחת לממוצע 19.8 ועדיין אדום?… אולי שילוב — מתחת ל-50 ומדד נמוך יהיה צהוב"):
    כשהמדד ≥3% מתחת לשיא הצבע תלוי גם ב-VIX — מעל הממוצע = red (offHighFear), מתחתיו = yellow (offHighCalm).
    היסטרזיס נגד הבהוב סביב הממוצע: מאדום יורדים לצהוב רק כשה-VIX 3% מתחת לממוצע; מצהוב-רגוע עולים לאדום
    כשהוא חוזר לממוצע. ל-offHighCalm אין בדיקה היסטורית (המחקר בדק רק מדד ליד השיא) — תיאור מצב בלבד.
    `reason` = calm / nearHighVixUp / offHighCalm / offHighFear — הטקסטים באתר, בטלגרם וב-note לפיו.
    spike  — דיברגנס: S&P +1% ו-VIX +10% ב-10 ימים (נדיר: 37% → תיקון; מוצג כ-"!" על הצהוב)."""
    v = _daily("^VIX", "4mo"); c = _daily("^GSPC", "1y")
    if len(v) < 51 or len(c) < 30:
        raise ValueError("not enough history")
    vix, ma50 = v[-1], sum(v[-50:]) / 50.0
    ratio = vix / ma50
    hi = max(c); off = (c[-1] / hi - 1) * 100
    spx10 = (c[-1] / c[-11] - 1) * 100; vix10 = (v[-1] / v[-11] - 1) * 100
    spike = spx10 >= 1.0 and vix10 >= 10.0
    out = dict(light_state(ratio, off, prev), spike=bool(spike))
    out.update({ "vix": round(vix, 2), "ma50": round(ma50, 2),
           "ratio": round(ratio, 3), "spxOffHigh": round(off, 2), "spx10d": round(spx10, 2), "vix10d": round(vix10, 1)})
    out["note"] = vix_note(out)
    return out


def light_state(ratio, off, prev=None):
    """הצבע והסיבה מתוך שני הנתונים (VIX חלקי ממוצע 50, מרחק המדד מהשיא) + המצב הקודם (היסטרזיס)."""
    prev = prev or {}
    pstate, preason = prev.get("state"), prev.get("reason")
    if off <= -3.0:
        was_red = pstate == "red"
        fear = ratio >= (0.97 if was_red else 1.0)
        return {"state": "red", "reason": "offHighFear"} if fear else {"state": "yellow", "reason": "offHighCalm"}
    was_yellow = pstate == "yellow" and preason != "offHighCalm"
    if ratio >= 1.10 or (was_yellow and ratio >= 1.0):
        return {"state": "yellow", "reason": "nearHighVixUp"}
    return {"state": "green", "reason": "calm"}


def vix_note(l):
    """28.9.2026 (איציק, חלק 3 של 'הרמזור לתוך הרוטינות'): משפט מוכן בעברית לניתוח היומי. הרוטינה קוראת את
    market.json אבל את הפרומפט שלה אי-אפשר לערוך מכאן (מפתח) — לכן ההנחיה יושבת בנתונים, כמו es.note.
    לפי *מצב* ולא לפי שינוי: כל עוד צהוב/אדום — מוזכר; ירוק — שקט."""
    v, m = l["vix"], l["ma50"]
    sp = (" בנוסף דיברגנס: המדד עלה %+.1f%% ב-10 ימים בזמן שה-VIX עלה %+.0f%% — הסימן הנדיר והחד ביותר בבדיקה "
          "(37%% מהמקרים הדומים → תיקון של 5%% תוך 20 ימי מסחר)." % (l["spx10d"], l["vix10d"])) if l["spike"] else ""
    if l["state"] == "yellow" and l.get("reason") == "offHighCalm":
        return ("לניתוח: רמזור ה-VIX צהוב — S&P 500 %.1f%% מתחת לשיא 52 השבועות, אבל VIX (%.1f) מתחת לממוצע שלו ל-50 יום (%.1f). "
                "ציין זאת במשפט אחד: המדד עדיין רחוק מהשיא, והפחד בשוק נרגע; זה מצב, לא תחזית להמשך. "
                "אל תצטט סטטיסטיקה היסטורית — לצירוף הזה אין בדיקה.%s" % (abs(l["spxOffHigh"]), v, m, sp))
    if l["state"] == "yellow":
        return ("לניתוח: רמזור ה-VIX צהוב — VIX %.1f, %.0f%% מעל הממוצע ל-50 יום (%.1f). ציין זאת במשפט אחד: "
                "פחד מזדחל בזמן שהמדד ליד השיא; בבדיקה על 2005–2026 ב-18%% מהמקרים הדומים הגיע תיקון של 5%% תוך 20 ימי מסחר, "
                "מול 11%% בימים רגילים — כלומר תשומת לב מוגברת, לא תחזית (4 מתוך 5 אזעקות הן שווא).%s"
                % (v, (l["ratio"] - 1) * 100, m, sp))
    if l["state"] == "red":
        return ("לניתוח: רמזור ה-VIX אדום — S&P 500 %.1f%% מתחת לשיא 52 השבועות, וה-VIX (%.1f) מעל/סביב הממוצע שלו ל-50 יום (%.1f). "
                "ציין שהמדד ירד והפחד בשוק עדיין גבוה; זה מצב, לא תחזית להמשך.%s" % (abs(l["spxOffHigh"]), v, m, sp))
    return ("רמזור ה-VIX ירוק (VIX %.1f מתחת/סביב הממוצע ל-50 יום %.1f) — אין צורך להזכיר בניתוח.%s" % (v, m, sp))


def night_log(sym, q):
    """9.12.2026: יומן המסחר הלילי לכתבת המגזין (איציק: "ניתן לו לרוץ שבוע") — לכל יום מסחר (ניו יורק; הלילה
    שלפני הפתיחה שייך ליום שאחריו) ולכל סמל: מחיר ראשון/אחרון/שפל/שיא של הלילה ומספר הדגימות (כל 15 דק')."""
    path = os.path.join(os.path.dirname(OUT), "_night_log.json")
    try:
        with open(path, "r", encoding="utf-8") as f:
            log = json.load(f)
    except Exception:
        log = {"about": "דגימות המסחר הלילי של נאסד\"ק (api.nasdaq.com) כל 15 דק'; day = יום המסחר בניו יורק שהלילה קודם לו", "days": {}}
    t = datetime.fromtimestamp(q["at"], NY)
    # 15.12.2026: "Global Trading Session" של נאסד"ק מכסה גם את הפרה-מרקט והאפטר-מרקט — היומן של 9–14.12 ערבב
    # 21:00 של אתמול עד 19:46 של היום. מעכשיו רק הסשן הלילי עצמו (20:00–04:00 ניו יורק); הימים הקודמים ב-legacyMixed.
    if 4 <= t.hour < 20:
        return
    day = (t + timedelta(days=1)).date() if t.hour >= 20 else t.date()
    d = log["days"].setdefault(day.isoformat(), {}).setdefault(sym, {"first": q["price"], "firstAt": t.strftime("%H:%M"), "lo": q["price"], "hi": q["price"], "n": 0})
    d.update({"last": q["price"], "lastChg": q["chg"], "lastAt": t.strftime("%H:%M"),
              "lo": min(d["lo"], q["price"]), "hi": max(d["hi"], q["price"]), "n": d["n"] + 1})
    for k in sorted(log["days"])[:-60]:
        del log["days"][k]
    with open(path, "w", encoding="utf-8") as f:
        json.dump(log, f, ensure_ascii=False, indent=1)


def night_quotes(items):
    """7.12.2026 (np238): המסחר הלילי של נאסד"ק (21:00–04:00 ניו יורק, מ-6.12.2026). Yahoo ו-TradingView לא
    מחזירים אותו (נבדק על ה-runner: שניהם נשארים על האפטר-מרקט של יום המסחר הקודם); api.nasdaq.com כן —
    marketStatus "Global Trading Session", primaryData = העסקה האחרונה, השינוי מול הסגירה הרגילה.
    כותב it["night"] = {price, chg, at} ל-SPY/QQQ/IWM; מחוץ לסשן הלילי — בלי השדה."""
    by = {it["key"]: it for it in items}
    for key, sym in (("spy", "SPY"), ("qqq", "QQQ"), ("iwm", "IWM")):
        it = by.get(key)
        if not it:
            continue
        try:
            req = urllib.request.Request(
                "https://api.nasdaq.com/api/quote/%s/info?assetclass=etf" % sym,
                headers={"User-Agent": UA, "Accept": "application/json, text/plain, */*",
                         "Origin": "https://www.nasdaq.com", "Referer": "https://www.nasdaq.com/"})
            with urllib.request.urlopen(req, timeout=12) as r:
                d = (json.loads(r.read().decode("utf-8")).get("data") or {})
            if "global trading" not in str(d.get("marketStatus", "")).lower():
                print(f"[night] {sym}: {d.get('marketStatus')} — לא סשן לילי")
                return
            pd = d.get("primaryData") or {}
            price = float(str(pd.get("lastSalePrice", "")).replace("$", "").replace(",", ""))
            chg = float(str(pd.get("percentageChange", "")).replace("%", "").replace("+", "").replace(",", ""))
            it["night"] = {"price": round(price, 2), "chg": round(chg, 2), "at": int(datetime.now(timezone.utc).timestamp()),
                           "stamp": pd.get("lastTradeTimestamp")}
            print(f"[night] {sym}: {price} ({chg:+.2f}%)")
            night_log(sym, it["night"])
        except Exception as e:
            print(f"[night] {sym}: {e}")


def main():
    try:
        tv = tv_futures()
    except Exception as e:
        print(f"[warn] TradingView futures: {e}")
        tv = {}
    items = []
    for key, label, sym, digits in SYMBOLS:
        try:
            price, chg, prev, spark, ts = quote(sym)
            if price is None:
                raise ValueError("no price")
            if key == "vix":
                p = vix_prev(ts)
                if p:
                    if prev and abs(p - prev) > 0.015:
                        print(f"[vix] סגירה קודמת {p} (Yahoo נתן {prev})")
                    prev, chg = p, (price / p - 1) * 100
            if key in ("es", "nq", "brent", "dxy", "tnx") and ts:
                price, prev, ts = fix_future(key, price, prev, ts, tv)
                chg = (price / prev - 1) * 100 if prev else chg
            items.append({
                "key": key, "label": label,
                "price": round(price, digits),
                "chg": round(chg, 2) if chg is not None else None,
                "prev": round(prev, digits) if prev else None,
                "spark": spark,
                "ts": ts,
            })
            print(f"[ok] {label}: {price} ({chg:+.2f}%)")
        except Exception as e:
            print(f"[skip] {label} ({sym}): {e}")

    if not items:
        if os.path.exists(OUT):
            print("[keep] אין נתונים — משאיר market.json קיים.")
            return 0
        return 1

    # 25.9.2026: הרוטינה היומית השוותה את מחיר חוזה דצמבר (7,764) לסגירת המדד (7,704) וכתבה
    # "החוזים +0.7%" ביום שבו chg היה -0.04%. ההפרש הוא בסיס החוזה (עלות נשיאה עד הפקיעה), לא
    # תנועה. מכיוון שאת פרומפט הרוטינה אי-אפשר לערוך מכאן (מפתח), ההגנה יושבת בנתונים שהיא קוראת:
    # לחוזה S&P נוסף indexEquiv = רמת המדד שהחוזה מגלם (סגירה אחרונה × (1+chg)), וההערה למטה.
    try:
        hist = json.load(open(os.path.join(os.path.dirname(OUT), "history.json"), encoding="utf-8"))
        last = [d for d in hist.get("days", []) if d.get("spx")][-1]
        for it in items:
            # 3.10.2026: בשבת בבוקר הרוטינה כתבה "חוזה S&P מוסיף עוד 0.7% הבוקר" — אבל chg של החוזה
            # הוא מול הסטלמנט של *היום הקודם*, ואחרי סגירת המסחר (ובכל סוף השבוע) הוא תנועת אותו יום
            # מסחר עצמו, שכבר כלולה בסגירת המדד. יום המסחר של החוזה = התאריך בניו יורק, ומ-18:00
            # (פתיחת הסשן הבא) — היום שאחריו. אם הוא לא אחרי יום הסגירה של המדד — אין תנועת לילה.
            if it["key"] in ("es", "nq") and it.get("chg") is not None and it.get("ts"):
                it["sameSession"] = trade_day(it["ts"]).isoformat() <= last["date"]
            if it["key"] == "es" and it.get("chg") is not None:
                it["indexClose"] = last["spx"]
                it["indexCloseDate"] = last["date"]
                if it.get("sameSession"):
                    it["overnight"] = 0.0
                    it["indexEquiv"] = last["spx"]
                    it["note"] = ("אין תנועת לילה: chg (%+.2f%%) הוא שינוי החוזה ביום המסחר של %s — אותו יום שסגירת המדד כבר משקפת. "
                                  "אל תכתוב שהחוזה 'מוסיף' או 'ממשיך לטפס' הבוקר; כשהחוזים סגורים (סוף שבוע/אחרי 17:00 ניו יורק) "
                                  "אין מה לדווח עליהם." % (it["chg"], last["date"]))
                else:
                    it["overnight"] = it["chg"]
                    it["indexEquiv"] = round(last["spx"] * (1 + it["chg"] / 100), 2)
                    it["note"] = ("מחיר החוזה כולל בסיס מעל המדד (עלות נשיאה) — אל תשווה אותו לסגירת המדד. "
                                  "תנועת הלילה = overnight (מול הסטלמנט הקודם); רמת המדד שהחוזה מגלם = indexEquiv.")
                it["basis"] = round(it["price"] - it["indexEquiv"], 2)
            if it["key"] == "nq":
                it["note"] = ("אין תנועת לילה — chg הוא יום המסחר שכבר נסגר." if it.get("sameSession") else
                              "מחיר החוזה כולל בסיס מעל המדד — השינוי לפני הפתיחה = chg בלבד, לא השוואה לסגירה.")
    except Exception as e:
        print(f"[warn] indexEquiv: {e}")

    night_quotes(items)

    prev_light = None
    try:
        with open(OUT, "r", encoding="utf-8") as f:
            prev_light = json.load(f).get("vixLight")
    except Exception:
        pass
    try:
        light = vix_light(prev_light)
        print(f"[ok] רמזור VIX: {light['state']} (VIX {light['vix']} / ממוצע50 {light['ma50']} · S&P {light['spxOffHigh']:+.2f}% מהשיא)")
    except Exception as e:
        light = prev_light
        print(f"[warn] רמזור VIX נכשל — נשאר הקודם: {e}")

    payload = {"items": items, "vixLight": light, "_meta": {"updatedAt": israel_stamp(), "source": "yahoo",
               "note": "es/nq הם חוזים (ES=F/NQ=F, החוזה הקרוב) — מחירם גבוה מהמדד בבסיס של עשרות נקודות. תנועת הלילה = es.overnight (0 כש-sameSession: chg הוא יום המסחר שכבר בסגירה); רמת המדד המגולמת = es.indexEquiv."}}
    os.makedirs(os.path.dirname(OUT), exist_ok=True)
    with open(OUT, "w", encoding="utf-8") as f:
        json.dump(payload, f, ensure_ascii=False, indent=2)
    print(f"[done] נכתב {OUT} ({len(items)} מכשירים)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
