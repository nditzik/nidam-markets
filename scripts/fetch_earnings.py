#!/usr/bin/env python3
r"""
fetch_earnings.py — בונה את data/earnings.json: מי מדווחת היום + מי בהמשך השבוע.

מ-18.9.2026 המקור הראשי הוא סורק TradingView (load_rows_tv — מועדים מאושרים עם שעה,
שווי מעל $1B, בורסות ראשיות, מתעדכן בכל מחזור). ה-CSV הידני שמתואר למטה הוא גיבוי בלבד.

מקור ראשי: earnings.csv בריפו nidam-reports — איציק שומר את הקובץ ל-
C:\challenge\reports (המשימה המתוזמנת דוחפת אותו לבד תוך ~5 דק').
גיבוי: עותק מקומי בריפו הזה (שורש או data/) אם המשיכה נכשלה.

פורמט:
    Symbol,Name,Latest,"Earnings Date","Market Cap"
    AAPL,"Apple Inc",333.43,2026-07-30,4897204800000

לוגואים נמשכים לפי טיקר (FMP, ואחריו מקורות גיבוי) ל-data/earnings/logos/ — כל טיקר פעם אחת;
בלי לוגו בשום מקור → _miss.json וניסיון חוזר אחרי יום. מניות בכורה (JPM/PM) מסוננות (is_pref).
עמידות: אם הקובץ חסר/פגום — משאיר earnings.json קיים.
"""
import csv
import json
import os
import struct
import sys
import time
import zlib
import urllib.parse
import urllib.request
from datetime import datetime, timezone, timedelta
from iltime import il_off   # שעון ישראל אמיתי (zoneinfo), ראו iltime.py
from fetch_reports import logo_is_light   # לוגו לבן על שקוף → ריבוע כהה (כמו NKE בניתוח דוחות)
from yahoo_fix import fill_last  # 16.12.2026: הנר היומי הריק של Yahoo בשעות המסחר הלילי

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
OUT_JSON = os.path.join(ROOT, "data", "earnings.json")
LOGO_DIR = os.path.join(ROOT, "data", "earnings", "logos")
FMP_LOGO = "https://financialmodelingprep.com/image-stock/{}.png"
# מקורות לוגו לפי הסדר (10.10.2026: ל-UNH לא הוצג לוגו — FMP לבד, בלי גיבוי)
LOGO_SOURCES = [
    FMP_LOGO,
    "https://images.financialmodelingprep.com/symbol/{}.png",
    "https://assets.parqet.com/logos/symbol/{}?format=png",
]
LOGO_MISS = os.path.join(LOGO_DIR, "_miss.json")   # טיקר בלי לוגו → מתי נוסה; ניסיון חוזר אחרי יום
LOGO_RETRY_S = 86400

# מקור ראשי: nidam-reports (מסתנכרן לבד מ-C:\challenge\reports)
REMOTE_CSV = "https://raw.githubusercontent.com/nditzik/nidam-reports/main/earnings.csv"

# גיבוי: עותק מקומי בריפו הזה
CSV_CANDIDATES = [
    os.path.join(ROOT, "data", "earnings.csv"),
    os.path.join(ROOT, "earnings.csv"),
]

SOURCE = "earnings.csv"   # מתעדכן ב-load_rows: "tradingview" כשהסורק עבד
UPCOMING_DAYS = 7      # כמה ימים קדימה להציג ב"בהמשך"
MAX_TODAY = 12         # תקרת כרטיסים ליום (השאר נספרים ב-more)

# שמות אפשריים לעמודת שווי שוק — אם קיימת, ממיינים לפיה (הגדולות קודם)
CAP_COLS = ["Market Cap", "MarketCap", "Mkt Cap", "Market Capitalization", "Cap"]

# גיבוי עד שתתווסף עמודת שווי שוק: חברות ענק מוכרות יוצגו ראשונות
MEGA = set("""AAPL MSFT NVDA GOOGL GOOG AMZN META AVGO TSLA BRK.B LLY JPM V XOM UNH MA COST
HD PG WMT NFLX JNJ ABBV CRM BAC ORCL CVX KO AMD PEP MRK TMO LIN ADBE ACN MCD CSCO PM ABT
GE INTU DIS CAT VZ TXN QCOM IBM AMGN NOW BKNG SPGI RTX AXP NEE UBER PFE LOW HON BLK SYK
AMAT PGR TJX ETN BSX C UNP COP ADP MDT VRTX PLTR MU LRCX ANET SBUX GILD MMM CB ADI DE
INTC MDLZ REGN CI SO ISRG PANW KLAC APP MELI CEG DASH ABNB TTWO MAR CVS""".split())


def parse_cap(val):
    """'1.23T' / '456.7B' / '12,345M' / '1234567' -> float (מיליוני דולר). None אם לא ניתן."""
    if not val:
        return None
    s = str(val).strip().upper().replace(",", "").replace("$", "")
    mult = 1.0
    if s.endswith("T"):
        mult, s = 1_000_000.0, s[:-1]
    elif s.endswith("B"):
        mult, s = 1_000.0, s[:-1]
    elif s.endswith("M"):
        mult, s = 1.0, s[:-1]
    try:
        return float(s) * mult
    except ValueError:
        return None


def cap_col(rows):
    """מחזיר את שם עמודת שווי השוק אם קיימת בקובץ."""
    if not rows:
        return None
    keys = {k.strip().lower(): k for k in rows[0].keys() if k}
    for c in CAP_COLS:
        if c.lower() in keys:
            return keys[c.lower()]
    return None


def rank_key(r, capk):
    """מפתח מיון: הגדולות קודם. לפי שווי שוק אם יש, אחרת רשימת חברות הענק."""
    sym = (r.get("Symbol") or "").strip().upper()
    if capk:
        c = parse_cap(r.get(capk))
        if c is not None:
            return (0, -c, sym)
    return (0 if sym in MEGA else 1, 0, sym)


def israel_today():
    now = datetime.now(timezone.utc)
    off = il_off(now)
    return (now + timedelta(hours=off)).date()


def israel_stamp():
    now = datetime.now(timezone.utc)
    off = il_off(now)
    return (now + timedelta(hours=off)).strftime("%d/%m/%Y %H:%M")


def find_csv():
    for p in CSV_CANDIDATES:
        if os.path.exists(p):
            return p
    return None


def is_pref(sym):
    """מניית בכורה / יחידות (JPM/PM, BAC/PB): הסורק של TradingView מחזיר אותן כסמלים נפרדים
    עם אותו מועד דיווח כמו האם, והן גנבו את 12 המקומות של כל יום (10.10.2026, שבוע הבנקים)."""
    return "/" in sym


def png_visible(data):
    """חלק הפיקסלים הנראים (אלפא ≥ 40) ב-PNG ‏8-ביט RGB/RGBA בלי interlace. אחר → None (לא נבדק)."""
    try:
        i, idat, hdr = 8, b"", None
        while i < len(data):
            ln = struct.unpack(">I", data[i:i + 4])[0]
            t, c = data[i + 4:i + 8], data[i + 8:i + 8 + ln]
            if t == b"IHDR":
                hdr = struct.unpack(">IIBBBBB", c)
            elif t == b"IDAT":
                idat += c
            i += 12 + ln
        w, h, depth, ctype, _, _, inter = hdr
        if depth != 8 or inter or ctype not in (2, 6):
            return None
        if ctype == 2:
            return 1.0
        raw, stride, pos = zlib.decompress(idat), w * 4, 0
        prev, vis = bytearray(stride), 0
        for _ in range(h):
            f = raw[pos]; pos += 1
            line = bytearray(raw[pos:pos + stride]); pos += stride
            for x in range(stride):
                a = line[x - 4] if x >= 4 else 0
                b = prev[x]
                if f == 1: line[x] = (line[x] + a) & 255
                elif f == 2: line[x] = (line[x] + b) & 255
                elif f == 3: line[x] = (line[x] + (a + b) // 2) & 255
                elif f == 4:
                    cc = prev[x - 4] if x >= 4 else 0
                    pp = a + b - cc
                    pa, pb, pc = abs(pp - a), abs(pp - b), abs(pp - cc)
                    line[x] = (line[x] + (a if pa <= pb and pa <= pc else b if pb <= pc else cc)) & 255
            vis += sum(1 for x in range(3, stride, 4) if line[x] >= 40)
            prev = line
        return vis / float(w * h)
    except Exception:
        return None


def _logo_ok(data):
    if not data or len(data) < 300 or data[:4] != b"\x89PNG":
        return False
    v = png_visible(data)
    return v is None or v >= 0.02          # תמונה שקופה כולה = "אין לוגו"


def _load_miss():
    try:
        with open(LOGO_MISS, encoding="utf-8") as f:
            return json.load(f)
    except Exception:
        return {}


_MISS = None


def fetch_logo(ticker, get=None):
    """מוריד לוגו לפי טיקר פעם אחת ושומר מקומית: FMP ואחריו מקורות גיבוי. מחזיר נתיב יחסי או None.
    טיקר שלא נמצא לו לוגו בשום מקור נרשם ב-_miss.json ונוסה שוב רק אחרי יום."""
    global _MISS
    if is_pref(ticker):
        return None
    rel = "data/earnings/logos/" + ticker + ".png"
    path = os.path.join(LOGO_DIR, ticker + ".png")
    if os.path.exists(path) and os.path.getsize(path) > 300:
        return rel
    if _MISS is None:
        _MISS = _load_miss()
    now = time.time()
    if now - _MISS.get(ticker, 0) < LOGO_RETRY_S:
        return None
    get = get or _http_get
    for src in LOGO_SOURCES:
        url = src.format(urllib.parse.quote(ticker))
        try:
            data = get(url)
        except Exception as e:
            print(f"[logo skip] {ticker} {url.split('/')[2]}: {e}")
            continue
        if _logo_ok(data):
            os.makedirs(LOGO_DIR, exist_ok=True)
            with open(path, "wb") as f:
                f.write(data)
            _MISS.pop(ticker, None)
            _save_miss()
            print(f"[logo] {ticker} ← {url.split('/')[2]}")
            return rel
        print(f"[logo skip] {ticker} {url.split('/')[2]}: לא תמונה תקינה")
    _MISS[ticker] = now
    _save_miss()
    return None


def _http_get(url):
    req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0 (nidam-markets-bot)"})
    with urllib.request.urlopen(req, timeout=20) as r:
        return r.read()


def _save_miss():
    try:
        os.makedirs(LOGO_DIR, exist_ok=True)
        cut = time.time() - 30 * 86400
        with open(LOGO_MISS, "w", encoding="utf-8") as f:
            json.dump({k: v for k, v in _MISS.items() if v > cut}, f, indent=0, sort_keys=True)
    except Exception:
        pass


def add_logo(item, sym):
    """לוגו + logoBg:"dark" כשהוא לבן על רקע שקוף (10.10.2026: UNH, DIS, CAT, ABBV, NKE… — 39 מ-326
    נעלמו על הריבוע הלבן בבית ובלוח הדיווחים)."""
    logo = fetch_logo(sym)
    if logo:
        item["logo"] = logo
        if logo_is_light(os.path.join(ROOT, logo)):
            item["logoBg"] = "dark"
    return item


def row_to_item(r, with_logo=False):
    sym = (r.get("Symbol") or "").strip().upper()
    item = {"ticker": sym, "name": (r.get("Name") or "").strip()}
    rel = (r.get("Released") or "").strip().lower()          # מועד הדיווח (11.9.2026): before/after/""
    item["when"] = "after" if "after" in rel else "before" if "before" in rel else ""
    if with_logo and sym:
        add_logo(item, sym)
    return item


# ── "איך הגיבו המדווחות" (11.9.2026; תוקן אחה"צ) ─────────────────────────────
# ה-CSV נשמר פעם בשבוע, אז עמודות Latest/Change/%Change שבו הן מיום הייצוא — לא
# התגובה לדוח. לכן התגובה מחושבת מנרות יומיים של Yahoo, סגירה-מול-סגירה:
#   * "Before Open" (או לא ידוע): סגירת יום הדיווח מול סגירת היום שלפניו.
#   * "After Close": סגירת יום המסחר *הבא* מול סגירת יום הדיווח.
# הגרסה הראשונה השתמשה ב-meta.chartPreviousClose — וזו הסגירה שלפני *תחילת הטווח*
# (5 ימים אחורה), לא של אתמול: מייסיז הוצגה 8.6%- כשהיום בפועל היה 4.7%-. לכן עכשיו
# רק נרות. עד שסשן התגובה נסגר המספר מסומן live (ביניים) — ובאתר מוצג כביניים,
# לא כמספר סופי; בלי נר תגובה בכלל — pending ("מגיבה במסחר הבא").
REACT_DAYS = 3      # כמה ימי-דיווח אחרונים (עד שבוע אחורה)
REACT_PER_DAY = 6   # כמה מדווחות ליום, לפי שווי שוק


def yahoo_bars(sym):
    """נרות יומיים: ([(date_iso, close)...], final_last) — final_last=True אם הנר
    האחרון הוא של סשן שכבר נסגר. None בכשל."""
    url = ("https://query1.finance.yahoo.com/v8/finance/chart/"
           + urllib.parse.quote(sym) + "?interval=1d&range=1mo")
    req = urllib.request.Request(url, headers={"User-Agent": "nidam-markets-bot"})
    with urllib.request.urlopen(req, timeout=15) as r:
        res = fill_last(json.loads(r.read().decode("utf-8"))["chart"]["result"][0])
    m = res.get("meta") or {}
    off = m.get("gmtoffset") or 0
    ts = res.get("timestamp") or []
    closes = ((res.get("indicators") or {}).get("quote") or [{}])[0].get("close") or []
    bars = []
    for t, c in zip(ts, closes):
        if c is None:
            continue
        bars.append((datetime.fromtimestamp(t + off, timezone.utc).date().isoformat(), float(c)))
    if not bars:
        return None
    reg = ((m.get("currentTradingPeriod") or {}).get("regular") or {})
    reg_end = reg.get("end") or 0
    reg_day = datetime.fromtimestamp(reg_end + off, timezone.utc).date().isoformat() if reg_end else ""
    mkt_t = m.get("regularMarketTime") or 0
    final_last = (bars[-1][0] < reg_day) or (reg_end and mkt_t >= reg_end)
    return bars, bool(final_last)


def local_bars(sym):
    """נרות סגורים מ-data/bars/SYM.json (fetch_bars) — [(date, close)]; None כשאין קובץ."""
    try:
        with open(os.path.join(ROOT, "data", "bars", sym + ".json"), encoding="utf-8") as f:
            return [(b[0], float(b[4])) for b in json.load(f).get("bars", []) if b[4] is not None] or None
    except Exception:
        return None


def react_one(bars, final_last, k, when):
    """תגובה סגירה-מול-סגירה למדווחת ביום k. מחזיר dict חלקי."""
    if when == "after":
        base = [b for b in bars if b[0] <= k]
        react = [b for b in bars if b[0] > k]
    else:
        react = [b for b in bars if b[0] >= k]
        base = None
    if not react:
        return {"status": "pending"}
    rb = react[0]
    if base is None:
        base = [b for b in bars if b[0] < rb[0]]
    if not base:
        return {"status": "pending"}
    bb = base[-1]
    live = (rb[0] == bars[-1][0]) and not final_last
    return {"status": "live" if live else "final", "chg": round((rb[1] / bb[1] - 1) * 100, 2),
            "price": round(rb[1], 2), "reactDate": rb[0], "baseDate": bb[0]}


def past_report_days(by_date, today):
    """ימי-הדיווח האחרונים שקדמו להיום (עד שבוע אחורה), החדש ראשון."""
    out = []
    for i in range(1, 8):
        k = (today - timedelta(days=i)).isoformat()
        if by_date.get(k):
            out.append(k)
        if len(out) >= REACT_DAYS:
            break
    return out


def reactions(by_date, today, capk):
    days = []
    for k in past_report_days(by_date, today):
        # רק מדווחות עם מועד דיווח ידוע (Before Open / After Close) — בלי מועד אי-אפשר
        # לדעת איזה יום הוא יום התגובה, ואיציק ביקש (11.9) לדלג עליהן במקום לנחש
        def _when(r):
            rel = (r.get("Released") or "").strip().lower()
            return "after" if "after" in rel else "before" if "before" in rel else ""
        rows = [r for r in sorted(by_date[k], key=lambda r: rank_key(r, capk)) if _when(r)][:REACT_PER_DAY]
        items = []
        for r in rows:
            sym = (r.get("Symbol") or "").strip().upper()
            when = _when(r)
            it = {"ticker": sym, "name": (r.get("Name") or "").strip(), "when": when, "status": "na"}
            add_logo(it, sym)
            # 16.12.2026: ORCL (דיווח 14.12) הייתה final ‎+9.9% עד 02:46 ואז חזרה ל-"pending" — ה-Yahoo של
            # הלילה (23/5) החזיר נרות בלי יום התגובה. קודם הנרות הסגורים של האתר (data/bars, נר סגור בלבד);
            # Yahoo רק כשאין בהם את יום התגובה.
            loc = local_bars(sym)
            if loc:
                res = react_one(loc, True, k, when)
                if res.get("status") == "final":
                    it.update(res)
            if it["status"] != "final":
                try:
                    got = yahoo_bars(sym)
                    if got:
                        it.update(react_one(got[0], got[1], k, when))
                except Exception as e:
                    print(f"[react skip] {sym}: {e}")
            items.append(it)
        if not items:
            continue
        d = datetime.strptime(k, "%Y-%m-%d")
        days.append({"date": k, "label": f"{d.day}.{d.month}", "items": items})
    return {"days": days} if days else None


# ── מקור ראשי מ-18.9.2026: סורק TradingView ─────────────────────────────────
# ה-CSV הידני התגלה כלא אמין: הקובץ ב-nidam-reports היה בן 4 שבועות, 70% מהשורות
# בלי מועד מאושר ("--" = תאריך משוער של Barchart), וכלל מניות OTC זעירות. דוגמאות
# מ-17.9: לנר הוצגה ב-17.9 (דיווחה 16.9 אחרי הסגירה), דארדן ב-17.9 (בפועל 24.9).
# הסורק של TradingView (אותו אחד של fetch_movers — חינמי, בלי מפתח, עובד מה-Action)
# מחזיר לכל מניה את מועד הדיווח האחרון והבא עם דגל שעה: 1 = אחרי הסגירה,
# ‎-1 = לפני הפתיחה, 0 = לא ידוע. השורות מומרות למבנה של ה-CSV, כך שכל השאר
# (היום/השבוע/חלון/תגובות) עובד בלי שינוי. סף שווי: $1B (איציק, 18.9).
TV_SCAN = "https://scanner.tradingview.com/america/scan"
TV_MIN_CAP = 1e9
TV_BACK_DAYS, TV_FWD_DAYS = 8, 21


def load_rows_tv():
    from zoneinfo import ZoneInfo
    ny = ZoneInfo("America/New_York")
    now = datetime.now(timezone.utc)
    lo, hi = now - timedelta(days=TV_BACK_DAYS), now + timedelta(days=TV_FWD_DAYS)
    body = {
        "filter": [
            {"left": "exchange", "operation": "in_range", "right": ["NASDAQ", "NYSE", "AMEX"]},
            {"left": "type", "operation": "in_range", "right": ["stock", "dr"]},
            {"left": "market_cap_basic", "operation": "greater", "right": TV_MIN_CAP},
            {"left": "earnings_release_date,earnings_release_next_date", "operation": "in_range",
             "right": [int(lo.timestamp()), int(hi.timestamp())]},
        ],
        "columns": ["name", "description", "market_cap_basic", "earnings_release_date", "earnings_release_time",
                    "earnings_release_next_date", "earnings_release_next_time"],
        "sort": {"sortBy": "market_cap_basic", "sortOrder": "desc"},
        "range": [0, 600],
    }
    req = urllib.request.Request(TV_SCAN, data=json.dumps(body).encode(),
                                 headers={"User-Agent": "Mozilla/5.0", "Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=30) as r:
        data = json.loads(r.read().decode("utf-8")).get("data") or []
    flag = {1: "After Close", -1: "Before Open"}
    rows, seen = [], set()
    symbols = {row["d"][0] for row in data}
    for row in data:
        sym, desc, cap, last_ts, last_t, next_ts, next_t = row["d"]
        if not sym or cap is None or is_pref(sym):
            continue
        if "." in sym and sym.split(".")[0] in symbols:      # LEN.B כשיש LEN — סדרת מניות שנייה
            continue
        for ts, tflag in ((last_ts, last_t), (next_ts, next_t)):
            if not ts or not (lo.timestamp() <= ts <= hi.timestamp()):
                continue
            d = datetime.fromtimestamp(ts, timezone.utc).astimezone(ny).date().isoformat()
            if (sym, d) in seen:
                continue
            seen.add((sym, d))
            rows.append({"Symbol": sym, "Name": desc or "", "Earnings Date": d,
                         "Released": flag.get(tflag, "--"), "Market Cap": str(int(cap))})
    return rows


def load_rows():
    """שורות הדיווחים: קודם סורק TradingView (אוטומטי, מועדים מאושרים); אם נכשל —
    ה-CSV מ-nidam-reports, ואחריו עותק מקומי."""
    import io
    global SOURCE
    try:
        tv = load_rows_tv()
        if len(tv) >= 5:
            SOURCE = "tradingview"
            print(f"[info] לוח הדיווחים מ-TradingView: {len(tv)} שורות (שווי מעל $1B)")
            return tv
        print(f"[warn] TradingView החזיר רק {len(tv)} שורות — עובר ל-CSV")
    except Exception as e:
        print(f"[warn] TradingView נכשל ({e}) — עובר ל-CSV")
    SOURCE = "earnings.csv"
    try:
        req = urllib.request.Request(REMOTE_CSV, headers={"User-Agent": "nidam-markets-bot"})
        with urllib.request.urlopen(req, timeout=20) as r:
            text = r.read().decode("utf-8-sig", "replace")
        rows = list(csv.DictReader(io.StringIO(text)))
        if rows and "Earnings Date" in rows[0]:
            print("[info] earnings.csv נטען מ-nidam-reports")
            return rows
        print("[warn] ה-CSV המרוחק בפורמט לא צפוי — עובר לעותק המקומי")
    except Exception as e:
        print(f"[info] אין earnings.csv ב-nidam-reports ({e}) — עובר לעותק המקומי")

    path = find_csv()
    if not path:
        return None
    try:
        with open(path, "r", encoding="utf-8-sig") as f:
            return list(csv.DictReader(f))
    except Exception as e:
        print(f"[warn] קריאת CSV מקומי נכשלה: {e}")
        return None


def main():
    rows = load_rows()
    if rows is None:
        print("[warn] לא נמצא earnings.csv")
        return 0 if os.path.exists(OUT_JSON) else 1

    if not rows or "Earnings Date" not in rows[0]:
        print("[warn] פורמט CSV לא צפוי — נדרשות עמודות Symbol/Name/Latest/Earnings Date")
        return 0 if os.path.exists(OUT_JSON) else 1

    rows = [r for r in rows if not is_pref((r.get("Symbol") or "").strip())]
    today = israel_today()
    by_date = {}
    for r in rows:
        d = (r.get("Earnings Date") or "").strip()
        if d:
            by_date.setdefault(d, []).append(r)

    capk = cap_col(rows)
    print("[info] מיון לפי %s" % ("עמודת '%s'" % capk if capk else "רשימת חברות ענק (אין עמודת שווי שוק)"))

    key = today.isoformat()
    today_rows = sorted(by_date.get(key, []), key=lambda r: rank_key(r, capk))
    today_items = [row_to_item(r, with_logo=True) for r in today_rows[:MAX_TODAY]]

    # "מדווחות השבוע" — שבוע המסחר (ב'–ו'): באמצע השבוע רק הימים שנותרו,
    # ובשבת/ראשון — השבוע הקרוב המלא (מתרענן עם ה-CSV שאיציק שומר בשבת)
    wd = today.weekday()          # שני=0 … ראשון=6
    if wd >= 5:                   # שבת/ראשון → שני–שישי הבאים
        start = today + timedelta(days=7 - wd)
        end = start + timedelta(days=4)
    else:                         # באמצע השבוע → ממחר עד שישי הנוכחי
        start = today + timedelta(days=1)
        end = today + timedelta(days=4 - wd)

    upcoming = []
    cur = start
    while cur <= end:
        k = cur.isoformat()
        rs = by_date.get(k)
        day = cur
        cur = cur + timedelta(days=1)
        if not rs:
            continue
        upcoming.append({
            "date": k,
            "label": "%d/%d" % (day.day, day.month),
            "dow": ["ב׳", "ג׳", "ד׳", "ה׳", "ו׳", "ש׳", "א׳"][day.weekday()],
            "count": len(rs),
            "tickers": [(r.get("Symbol") or "").strip().upper()
                        for r in sorted(rs, key=lambda r: rank_key(r, capk))][:6],
        })

    # לוח השבוע המלא לטאב "דיווחים": ב'–ו' של השבוע הרלוונטי (שבת/ראשון → הבא),
    # עד 12 מובילות-שווי ליום + מונה כולל
    week_monday = today + timedelta(days=(7 - wd) if wd >= 5 else -wd)
    week = []
    for i in range(5):
        wday = week_monday + timedelta(days=i)
        k = wday.isoformat()
        rs = sorted(by_date.get(k, []), key=lambda r: rank_key(r, capk))
        week.append({
            "date": k,
            "dow": ["שני", "שלישי", "רביעי", "חמישי", "שישי"][i],
            "label": "%d.%d" % (wday.day, wday.month),
            "total": len(rs),
            "companies": [row_to_item(r, with_logo=True) for r in rs[:12]],
        })

    # מפת חיפוש מלאה לתגי "מדווחת בקרוב": טיקר → תאריך דיווח (היום עד +7 ימים)
    window = {}
    for i in range(0, UPCOMING_DAYS + 1):
        k = (today + timedelta(days=i)).isoformat()
        for r in by_date.get(k, []):
            sym = (r.get("Symbol") or "").strip().upper()
            if sym:
                window[sym] = k

    # המדווחות הגדולות של היום (שווי שוק $20B+) — לסיכום-הלילה בטלגרם
    today_big = []
    if capk:
        for r in today_rows:
            c = parse_cap(r.get(capk))
            if c is None:
                continue
            raw = str(r.get(capk) or "").strip().upper()
            # מספר גולמי (בלי סיומת T/B/M) הוא דולרים; עם סיומת parse_cap מחזיר מיליונים.
            # (תוקן 11.9.2026: הסף הישן c>1e8 הפך שווי של $20M ל-$20T — JVA/IHT "ענקיות")
            dollars = c if raw.replace(",", "").replace("$", "").replace(".", "").isdigit() else c * 1e6
            if dollars >= 20e9:
                today_big.append({"ticker": (r.get("Symbol") or "").strip().upper(),
                                  "name": (r.get("Name") or "").strip(),
                                  "capB": round(dollars / 1e9, 1)})
    today_big = today_big[:8]

    react = None
    try:
        react = reactions(by_date, today, capk)
    except Exception as e:
        print(f"[warn] תגובות המדווחות נכשלו: {e}")

    payload = {
        "today": key,
        "todayCount": len(today_rows),
        "todayBig": today_big,
        "reactions": react,
        "reporting": today_items,
        "more": max(0, len(today_rows) - len(today_items)),
        "upcoming": upcoming,
        "week": week,
        "window": window,
        "_meta": {"updatedAt": israel_stamp(), "source": SOURCE},
    }
    os.makedirs(os.path.dirname(OUT_JSON), exist_ok=True)
    with open(OUT_JSON, "w", encoding="utf-8") as f:
        json.dump(payload, f, ensure_ascii=False, indent=2)

    print(f"[done] {key}: {len(today_rows)} מדווחות היום · {len(upcoming)} ימים בהמשך")
    return 0


if __name__ == "__main__":
    sys.exit(main())
