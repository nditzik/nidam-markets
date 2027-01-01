#!/usr/bin/env python3
"""
fetch_bets.py — "מה השווקים מהמרים": הסתברויות משוקי חיזוי → data/bets.json.

מקור: Polymarket Gamma API (ציבורי, ללא מפתח). מחיר ה-YES של חוזה = ההסתברות
שהשוק מתמחר; oneDayPriceChange = השינוי היומי בנקודות הסתברות.

שלושה שווקים (נבדקו 10/08/2026):
  • ישיבת הפד הקרובה — מאותרת אוטומטית (next_fed_event), מתגלגלת לבד אחרי כל ישיבה
  • how-many-fed-rate-cuts-in-<השנה> / how-many-fed-rate-hikes-in-<השנה> — year_event() (ההימור המוביל)
  • fed-rate-hike-in-2026 — הסתברות להעלאת ריבית השנה

עמידות: כשל משיכה → משאיר bets.json קיים. כתיבה מודעת-תוכן.
"""
import json
import os
import re
import sys
import urllib.request
from datetime import datetime, timezone, timedelta
from iltime import il_off   # שעון ישראל אמיתי (zoneinfo), ראו iltime.py

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
OUT = os.path.join(ROOT, "data", "bets.json")
API = "https://gamma-api.polymarket.com/events?slug="
KALSHI = "https://api.elections.kalshi.com/trade-api/v2/markets?series_ticker="
UA = {"User-Agent": "Mozilla/5.0 (compatible; nidam-markets-bot)", "Accept": "application/json"}

MONTH_EN = ["january", "february", "march", "april", "may", "june", "july",
            "august", "september", "october", "november", "december"]

OUTCOME_HE = {
    "50+ bps decrease": "הורדה של 50+ נ\"ב",
    "25 bps decrease": "הורדה של 25 נ\"ב",
    "No change": "ללא שינוי",
    "25 bps increase": "העלאה של 25 נ\"ב",
    "50+ bps increase": "העלאה של 50+ נ\"ב",
}


def israel_stamp():
    now = datetime.now(timezone.utc)
    off = il_off(now)
    return (now + timedelta(hours=off)).strftime("%d/%m/%Y %H:%M")


def get_event(slug):
    req = urllib.request.Request(API + slug, headers=UA)
    with urllib.request.urlopen(req, timeout=20) as r:
        evs = json.loads(r.read().decode("utf-8"))
    return evs[0] if evs else None


MONTH_HE = ["ינואר", "פברואר", "מרץ", "אפריל", "מאי", "יוני", "יולי", "אוגוסט", "ספטמבר", "אוקטובר", "נובמבר", "דצמבר"]
# הידוע האחרון (נראה ב-bets.json עד 12.11.2026). משמש רק כשכל החיפושים נכשלו, ורק כל עוד הישיבה לא עברה.
FED_FALLBACK = ("fed-decision-in-december-20260729232808632", "דצמבר", "2026-12-10")
FED_DIAG = {}
GAMMA = "https://gamma-api.polymarket.com/"


def _gamma(path):
    req = urllib.request.Request(GAMMA + path, headers=UA)
    with urllib.request.urlopen(req, timeout=20) as r:
        return json.loads(r.read().decode("utf-8"))


def _fed_cands(evs, today):
    import re
    out = []
    for e in evs or []:
        m = re.match(r"fed decision in (\w+)\??", (e.get("title") or "").strip().lower())
        end = (e.get("endDate") or "")[:10]
        if m and m.group(1) in MONTH_EN and end >= today and not e.get("closed") and e.get("slug"):
            out.append((end, e["slug"], MONTH_EN.index(m.group(1))))
    return out


def next_fed_event(fetch=None, today=None):
    """ישיבת הפד הקרובה: אירוע "Fed Decision in <Month>?" הפתוח עם תאריך הסיום הקרוב ביותר.
    15.11.2026: מ-13.11 החיפוש היחיד (100 האירועים הראשונים בתג fed-rates) חזר ריק, והנפילה הייתה slug קבוע של
    אוקטובר — האתר והכותרת הציגו "החלטת הפד באוקטובר · ללא שינוי 100%" שבועיים אחרי הישיבה. מעכשיו: כמה
    חיפושים (התג, התג ממוין לפי תאריך סיום, דפים נוספים, חיפוש ציבורי לפי שם החודש), נפילה ל-slug הידוע האחרון
    רק כל עוד הישיבה שלו לא עברה, ואחרת None — בלי שורה עדיף על ישיבה שכבר הוכרעה. FED_DIAG נכתב ל-bets.json."""
    fetch = fetch or _gamma
    today = today or datetime.now(timezone.utc).strftime("%Y-%m-%d")
    base = "events?closed=false&limit=100&tag_slug=fed-rates"
    tries = [("tag", base),
             ("ordered", base + "&order=endDate&ascending=true&end_date_min=" + today + "T00:00:00Z"),
             ("page2", base + "&offset=100"), ("page3", base + "&offset=200"), ("page4", base + "&offset=300")]
    errs = []
    for via, path in tries:
        try:
            evs = fetch(path)
            cands = _fed_cands(evs, today)
            if cands:
                end, slug, mi = min(cands)
                FED_DIAG.update({"via": via, "cands": len(cands)})
                return slug, MONTH_HE[mi], end
            if via == "tag" and len(evs or []) < 100:
                errs.append("tag: %d events, no match" % len(evs or []))
        except Exception as e:
            errs.append("%s: %s" % (via, str(e)[:60]))
    # חיפוש ציבורי לפי שם החודש — החודש הנוכחי ושלושת הבאים
    m0 = int(today[5:7]) - 1
    for k in range(4):
        name = MONTH_EN[(m0 + k) % 12]
        try:
            res = fetch("public-search?q=" + urllib.request.quote("fed decision in " + name))
            cands = _fed_cands((res or {}).get("events") if isinstance(res, dict) else res, today)
            if cands:
                end, slug, mi = min(cands)
                FED_DIAG.update({"via": "search", "cands": len(cands)})
                return slug, MONTH_HE[mi], end
        except Exception as e:
            errs.append("search %s: %s" % (name, str(e)[:60]))
    print("[warn] next fed lookup: " + " | ".join(errs[:6]))
    if FED_FALLBACK[2] >= today:
        FED_DIAG.update({"via": "fallback", "cands": 0, "err": errs[:3]})
        return FED_FALLBACK
    FED_DIAG.update({"via": "none", "cands": 0, "err": errs[:3]})
    return None


def year_event(prefix, title, year, get=None, fetch=None):
    """השוק הפתוח על השנה הנוכחית (1.1.2027: שאלות "עד סוף 2026" נשארו באתר אחרי שהמועד עבר, כי ה-slug היה קבוע).
    קודם slug רגיל + השנה, ואז חיפוש ציבורי לפי הכותרת המדויקת (ל-slug נוספת לפעמים סיומת מספרים).
    שוק סגור או שלא נמצא → None: בלי שורה עדיף על שאלה שהוכרעה."""
    get, fetch = get or get_event, fetch or _gamma
    ev = get(prefix + year)
    if ev and not ev.get("closed"):
        return ev
    want = (title + " " + year).lower()
    res = fetch("public-search?limit_per_type=20&q=" + urllib.request.quote(want)) or {}
    for e in res.get("events") or []:
        if (e.get("title") or "").strip().lower().rstrip("?") == want and not e.get("closed") and e.get("slug"):
            return get(e["slug"]) or e
    return None


def yes_price(m):
    try:
        return float(json.loads(m.get("outcomePrices") or "[]")[0])
    except Exception:
        return None


def leading(markets):
    """(שוק, מחיר-YES) של התוצאה עם ההסתברות הגבוהה ביותר בקבוצה."""
    best = None
    for m in markets or []:
        p = yes_price(m)
        if p is not None and (best is None or p > best[1]):
            best = (m, p)
    return best


def chg_pp(m):
    c = m.get("oneDayPriceChange")
    return round(c * 100, 1) if c is not None else None


def kalshi_markets(series):
    req = urllib.request.Request(KALSHI + series + "&status=open&limit=100", headers=UA)
    with urllib.request.urlopen(req, timeout=20) as r:
        return json.loads(r.read().decode("utf-8")).get("markets", [])


def kalshi_ob_prob(ticker):
    """הסתברות YES מספר-הפקודות הציבורי: אמצע בין הצעת ה-YES הטובה למשלים של
    הצעת ה-NO. (מ-08/2026 ה-API הציבורי כבר לא חושף last_price/bid/ask ישירות.)"""
    url = "https://api.elections.kalshi.com/trade-api/v2/markets/" + ticker + "/orderbook"
    req = urllib.request.Request(url, headers=UA)
    with urllib.request.urlopen(req, timeout=20) as r:
        ob = json.loads(r.read().decode("utf-8")).get("orderbook_fp") or {}

    def best(side):
        ps = [float(p) for p, _ in (ob.get(side) or [])]
        return max(ps) if ps else None

    yb, nb = best("yes_dollars"), best("no_dollars")
    if yb is not None and nb is not None:
        return (yb + (1 - nb)) / 2
    if yb is not None:
        return yb
    if nb is not None:
        return 1 - nb
    return None


def cpi_row():
    """אינפלציה שנתית (Kalshi KXCPIYOY): הרף הגבוה ביותר שהשוק נותן לו 50%+.
    בלי נזילות → אין שורה."""
    markets = kalshi_markets("KXCPIYOY")
    events = {}
    for m in markets:
        events.setdefault(m.get("event_ticker") or m.get("ticker", "")[:14], []).append(m)
    if not events:
        return None
    # האירוע הקרוב ביותר לסגירה = ההדפסה הקרובה
    ev = min(events.values(), key=lambda ms: min(m.get("close_time") or "9999" for m in ms))
    best = None
    for m in ev:
        mt = re.search(r"T(\d+(?:\.\d+)?)$", m.get("ticker") or "")
        if not mt:
            continue
        p = kalshi_ob_prob(m.get("ticker"))
        if p is None:
            continue
        thr = float(mt.group(1))
        if p >= 0.5 and (best is None or thr > best[0]):
            best = (thr, p, m)
    if not best:
        return None
    month = ""
    mm = re.search(r"-\d{2}([A-Z]{3})-", best[2].get("ticker") or "")
    heb = {"JAN": "ינואר", "FEB": "פברואר", "MAR": "מרץ", "APR": "אפריל", "MAY": "מאי", "JUN": "יוני",
           "JUL": "יולי", "AUG": "אוגוסט", "SEP": "ספטמבר", "OCT": "אוקטובר", "NOV": "נובמבר", "DEC": "דצמבר"}
    if mm:
        month = heb.get(mm.group(1), "")
    # מועד הפרסום = סגירת החוזה (נתוני CPI מתפרסמים בפיגור חודש — בלי התאריך
    # הקורא חושב בטעות שמדובר בנתון שכבר פורסם)
    rel = ""
    closes = [m.get("close_time") for m in ev if m.get("close_time")]
    md = re.match(r"(\d{4})-(\d{2})-(\d{2})", min(closes)) if closes else None
    if md:
        rel = f" · יתפרסם {int(md.group(3))}.{int(md.group(2))}"
    return {"key": "cpi_next", "label": "אינפלציה שנתית — נתון " + (month or "הבא") + rel,
            "sub": f"ההימור המוביל: תישאר מעל {best[0]}%", "pct": round(best[1] * 100), "chg": None,
            "src": "Kalshi", "url": "https://kalshi.com/markets/kxcpiyoy"}


def spx_row():
    """יעד S&P 500 לסוף השנה (Kalshi KXINXY, סולם טווחי סגירה): הרצפה הגבוהה
    ביותר שהשוק נותן לה 50%+ לסגירה מעליה (הסתברות מצטברת מנורמלת על הסולם)."""
    markets = kalshi_markets("KXINXY")
    if not markets:
        return None
    events = {}
    for m in markets:
        events.setdefault(m.get("event_ticker") or "", []).append(m)
    # אירוע הסגירה הקרוב = סוף השנה הנוכחית (בדצמבר עשויה להיפתח גם שנה קדימה)
    ev = min(events.values(), key=lambda ms: min(m.get("close_time") or "9999" for m in ms))
    year = ""
    ym = re.search(r"-(\d{2})DEC", ev[0].get("ticker") or "")
    if ym:
        year = " 20" + ym.group(1)
    buckets = []   # (רצפת הטווח בנקודות, הסתברות)
    for m in ev:
        sub = m.get("subtitle") or ""
        nums = re.findall(r"[\d,]+(?:\.\d+)?", sub)
        if not nums:
            continue
        p = kalshi_ob_prob(m.get("ticker"))
        if p is None:
            continue
        floor = 0 if "below" in sub else int(round(float(nums[0].replace(",", ""))))
        buckets.append((floor, p))
    total = sum(p for _, p in buckets)
    if total < 0.5:   # ספר דליל מדי בשביל מספר אמין
        return None
    best = None
    for floor, _ in buckets:
        if floor <= 0:
            continue
        cum = sum(p for f2, p in buckets if f2 >= floor) / total
        if cum >= 0.5 and (best is None or floor > best[0]):
            best = (floor, cum)
    if not best:
        return None
    return {"key": "spx_eoy", "label": "יעד S&P 500 לסוף" + (year or " השנה"),
            "sub": f"ההימור המוביל: ייסגר מעל {best[0]:,}", "pct": round(best[1] * 100),
            "chg": None, "src": "Kalshi", "url": "https://kalshi.com/markets/kxinxy"}


def yesno_row(key, label, yes_he, no_he, p, chg, url):
    """שוק כן/לא: מציגים תמיד את הצד המוביל — האחוז, הכיוון והשינוי היומי שלו."""
    if p >= 0.5:
        return {"key": key, "label": label, "sub": "ההימור המוביל: " + yes_he,
                "pct": round(p * 100), "chg": chg, "url": url}
    return {"key": key, "label": label, "sub": "ההימור המוביל: " + no_he,
            "pct": round((1 - p) * 100), "chg": (-chg if chg is not None else None), "url": url}


def hikes_label(title):
    n = str(title).split(" ")[0]
    return "0 העלאות" if n == "0" else "העלאה אחת" if n == "1" else n + " העלאות"


def cuts_label(title):
    # "0 (0 bps)" → "0 הורדות" ; "1 (25 bps)" → "הורדה אחת" ; "2 (50 bps)" → "2 הורדות"
    n = str(title).split(" ")[0]
    if n == "0":
        return "0 הורדות"
    if n == "1":
        return "הורדה אחת"
    return f"{n} הורדות"


# 2.11.2026 (איציק: "אין התייחסות לבחירות האמצע"; "את ההימורים להוריד אחרי תוצאות הבחירות"):
# מי ישלוט בבית הנבחרים ובסנאט — Polymarket. מוצג רק עד MIDTERM_UNTIL (שעון ישראל) ורק כל עוד השוק פתוח.
# ה-slug לא ידוע מראש (אין רשת בסנדבוקס) — קודם ניחושים, ואז חיפוש ציבורי; מה שנמצא נרשם ב-midtermSrc.
MIDTERM_UNTIL = "2026-11-04"
MIDTERM = [
    ("house", "שליטה בבית הנבחרים · בחירות האמצע 3.11", ["which-party-will-win-the-house-in-2026", "house-of-representatives-2026", "which-party-wins-the-house-in-2026", "balance-of-power-2026-midterms"], "house"),
    ("senate", "שליטה בסנאט · בחירות האמצע 3.11", ["which-party-will-win-the-senate-in-2026", "senate-2026", "which-party-wins-the-senate-in-2026"], "senate"),
]
PARTY_HE = (("democrat", "הדמוקרטים"), ("republican", "הרפובליקנים"), ("gop", "הרפובליקנים"))


def party_he(text):
    t = (text or "").lower()
    for k, he in PARTY_HE:
        if k in t:
            return he
    return None


def find_midterm_event(slugs, word):
    for slug in slugs:
        try:
            ev = get_event(slug)
            if ev and not ev.get("closed"):
                return ev
        except Exception:
            pass
    try:
        q = urllib.request.quote(word + " 2026 midterm")
        req = urllib.request.Request("https://gamma-api.polymarket.com/public-search?q=" + q, headers=UA)
        with urllib.request.urlopen(req, timeout=20) as r:
            res = json.loads(r.read().decode("utf-8"))
        for ev in res.get("events") or []:
            t = (ev.get("title") or "").lower()
            if word in t and "2026" in t and not ev.get("closed") and any(x in t for x in ("win", "control", "party", "majority")):
                # השוק המלא (עם markets) — לפי ה-slug
                full = get_event(ev.get("slug")) if ev.get("slug") else None
                if full and len(full.get("markets") or []) >= 1:
                    return full
    except Exception as e:
        print(f"[warn] midterm search {word}: {e}")
    return None


def midterm_rows(today_il):
    rows, src = [], {}
    if today_il > MIDTERM_UNTIL:
        return rows, src
    for key, label, slugs, word in MIDTERM:
        ev = find_midterm_event(slugs, word)
        if not ev:
            src[key] = None
            continue
        src[key] = ev.get("slug")
        mk = [m for m in (ev.get("markets") or []) if not m.get("closed")]
        dist = []
        for m in mk:
            p = yes_price(m)
            he = party_he(m.get("groupItemTitle") or m.get("question") or "")
            if p is not None and he:
                dist.append({"label": he, "pct": round(p * 100), "chg": chg_pp(m), "_p": p})
        if not dist and len(mk) == 1:   # שוק כן/לא יחיד ("Will Democrats win the House?")
            m = mk[0]; p = yes_price(m); he = party_he(m.get("question") or ev.get("title"))
            if p is not None and he:
                other = "הרפובליקנים" if he == "הדמוקרטים" else "הדמוקרטים"
                dist = [{"label": he, "pct": round(p * 100), "chg": chg_pp(m), "_p": p},
                        {"label": other, "pct": round((1 - p) * 100), "chg": (-chg_pp(m) if chg_pp(m) is not None else None), "_p": 1 - p}]
        if not dist:
            src[key] = (ev.get("slug") or "") + " (no party markets)"
            continue
        dist.sort(key=lambda x: -x["_p"])
        top = dist[0]
        for x in dist:
            x.pop("_p", None)
        rows.append({"key": "midterm_" + key, "label": label, "sub": "ההימור המוביל: " + top["label"] + " ישלטו",
                     "pct": top["pct"], "chg": top["chg"], "dist": dist,
                     "url": "https://polymarket.com/event/" + ev.get("slug", "")})
    return rows, src


def main():
    rows = []
    mid_src = {}
    try:
        today_il = (datetime.now(timezone.utc) + timedelta(hours=il_off())).strftime("%Y-%m-%d")
        rows, mid_src = midterm_rows(today_il)
    except Exception as e:
        print(f"[warn] midterm: {e}")
    try:
        nf = next_fed_event()
        fed_slug, fed_month, fed_end = nf if nf else (None, None, None)
        ev = get_event(fed_slug) if fed_slug else None
        if ev and ev.get("closed"):          # ישיבה שכבר הוכרעה — לא מציגים
            FED_DIAG["closed"] = True
            ev = None
        best = leading(ev.get("markets")) if ev else None
        if best:
            m, p = best
            title = m.get("groupItemTitle") or ""
            # התפלגות מלאה: כל התוצאות עם 1%+ (ממוינות), כדי שרואים על מה ההימור
            dist = []
            for mk in ev.get("markets") or []:
                mp = yes_price(mk)
                if mp is not None and mp >= 0.01:
                    t = mk.get("groupItemTitle") or ""
                    dist.append({"label": OUTCOME_HE.get(t, t), "pct": round(mp * 100), "chg": chg_pp(mk)})
            dist.sort(key=lambda x: -x["pct"])
            # 7.12.2026: תאריך הסיום של השוק ב-Polymarket (UTC) הוא יום אחרי ההודעה — התווית הציגה 10.12 במקום 9.12
            fed_day = fed_end
            try:
                import fomc
                fed_day = fomc.near(fed_end) or fed_end
            except Exception:
                pass
            rows.append({
                "key": "fed_next", "slug": fed_slug,
                "label": "החלטת הפד ב%s · %d.%d" % (fed_month, int(fed_day[8:10]), int(fed_day[5:7])),
                "sub": "ההימור המוביל: " + OUTCOME_HE.get(title, title),
                "pct": round(p * 100), "chg": chg_pp(m), "dist": dist,
                "url": "https://polymarket.com/event/" + fed_slug,
            })
    except Exception as e:
        print(f"[warn] sept: {e}")
    yr = datetime.now(timezone.utc).strftime("%Y")
    for kind, label, name in (("hikes", "כמה העלאות ריבית ב-", hikes_label), ("cuts", "כמה הורדות ריבית ב-", cuts_label)):
        try:
            ev = year_event("how-many-fed-rate-%s-in-" % kind, "how many fed rate %s in" % kind, yr)
            best = leading(ev.get("markets")) if ev else None
            if best:
                m, p = best
                rows.append({
                    "key": "%s_%s" % (kind, yr), "label": label + yr,
                    "sub": "ההימור המוביל: " + name(m.get("groupItemTitle") or ""),
                    "pct": round(p * 100), "chg": chg_pp(m),
                    "url": "https://polymarket.com/event/" + ev["slug"],
                })
        except Exception as e:
            print(f"[warn] {kind}: {e}")
    try:
        r = cpi_row()
        if r:
            rows.append(r)
    except Exception as e:
        print(f"[warn] cpi: {e}")
    try:
        ev = year_event("us-recession-by-end-of-", "us recession by end of", yr)
        m = (ev.get("markets") or [None])[0] if ev else None
        p = yes_price(m) if m else None
        if p is not None:
            rows.append(yesno_row("recession", 'מיתון בארה"ב עד סוף ' + yr,
                                  "יהיה מיתון", "לא יהיה מיתון", p, chg_pp(m),
                                  "https://polymarket.com/event/" + ev["slug"]))
    except Exception as e:
        print(f"[warn] recession: {e}")
    try:
        r = spx_row()
        if r:
            rows.append(r)
    except Exception as e:
        print(f"[warn] spx: {e}")

    if not rows:
        print("[keep] אין נתונים — משאיר bets.json קיים." if os.path.exists(OUT) else "[fail] אין נתונים.")
        return 0 if os.path.exists(OUT) else 1
    for r in rows:
        r.setdefault("src", "Polymarket")  # שורות Kalshi כבר קובעות src משלהן

    out = {"rows": rows, "source": "Polymarket"}
    if mid_src:
        out["midtermSrc"] = mid_src
    if FED_DIAG:
        out["fedLookup"] = dict(FED_DIAG)
    existing = {}
    if os.path.exists(OUT):
        try:
            with open(OUT, "r", encoding="utf-8") as f:
                existing = json.load(f)
        except Exception:
            pass
    # היסטוריה יומית להסתברויות (מזין את גרפי המגמה בכרטיסים): רשומה אחת ליום,
    # מתעדכנת תוך-יומית, נשמרים 8 ימים אחרונים
    now_il = datetime.now(timezone.utc) + timedelta(hours=il_off())
    today = now_il.strftime("%Y-%m-%d")
    hist = dict((existing or {}).get("history") or {})
    old_fed = next((r for r in (existing or {}).get("rows", []) if r.get("key") == "fed_next"), {})
    new_fed = next((r for r in rows if r.get("key") == "fed_next"), {})
    if new_fed and old_fed.get("slug") != new_fed.get("slug"):
        hist.pop("fed_next", None)   # ישיבה חדשה = סדרה חדשה
    old_url = {r.get("key"): r.get("url") for r in (existing or {}).get("rows", [])}
    for r in rows:               # אותו מפתח, שוק אחר (מיתון 2026 → 2027) = סדרה חדשה
        if old_url.get(r["key"]) and old_url[r["key"]] != r.get("url"):
            hist.pop(r["key"], None)
    for r in rows:
        h = [e for e in hist.get(r["key"], []) if e.get("d") != today][-7:]
        h.append({"d": today, "pct": r["pct"]})
        hist[r["key"]] = h
    # מפתחות של שורות שהוסרו (למשל spy_hit הישן) לא נגררים לנצח
    hist = {r["key"]: hist[r["key"]] for r in rows}
    out["history"] = hist
    # לשורות Kalshi אין שינוי-יומי מה-API — נגזר מההיסטוריה שלנו (אתמול מול היום)
    for r in rows:
        if r.get("chg") is None and len(hist.get(r["key"]) or []) >= 2:
            r["chg"] = round(r["pct"] - hist[r["key"]][-2]["pct"], 1)
    if {k: v for k, v in existing.items() if k != "_meta"} == out:
        print("[nochange] ההסתברויות לא השתנו.")
        return 0
    out["_meta"] = {"updatedAt": israel_stamp(), "source": "polymarket"}
    with open(OUT, "w", encoding="utf-8") as f:
        json.dump(out, f, ensure_ascii=False, indent=2)
    print(f"[done] נכתב {OUT} ({len(rows)} שורות)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
