#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
build_weekly.py — סיכום השבוע → data/weekly.json + הודעה לערוץ הטלגרם.

נבנה מנתונים שכבר קיימים בריפו: history.json (ציונים יומיים, S&P, VIX, והכותרת
של כל יום — נשמרת שם מאז 11.9.2026), ו-indices.json (ימי מכירה רחבה). בלי LLM,
בלי מקור חדש: רשימת חמש הכותרות + מסלול המד + השינוי השבועי — עובדות, לא פרוזה.

מתי: אירוע, לא שעון. הסקריפט רץ בכל ריצת Action ובודק אם היום האחרון ב-history
הוא יום שישי שעוד לא סוכם. סגירת שישי נקלטת רק כשאיציק דוחף את הדשבורד (בד"כ
שבת/ראשון בבוקר) — ואז, תוך 15 דקות, הסיכום נבנה ונשלח. שעון קבוע היה מפספס
בדיוק כמו שהרוטינה של הכותרת פספסה שבוע שלם (ראו CLAUDE.md).

באתר: כרטיס בבית מרגע הבנייה ועד יום שני בבוקר (renderWeekly ב-app.js מסתיר
אותו לבד אחר-כך; הקובץ נשאר לארכיון).

    python build_weekly.py --force   → בונה את השבוע השלם האחרון גם אם כבר סוכם
                                       (ולא שולח לטלגרם בלי סודות)
עמידות: כל כשל משאיר את weekly.json הקיים ויוצא 0.
"""
import json
import os
import sys
from datetime import datetime, timezone, timedelta
from nyse_days import last_trading, week_friday
from iltime import il_off   # שעון ישראל אמיתי (zoneinfo), ראו iltime.py

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from notify_telegram import load, send

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DATA = os.path.join(ROOT, "data")
OUT = os.path.join(DATA, "weekly.json")
STATE = os.path.join(DATA, "_weekly_state.json")
SITE = "https://nditzik.github.io/nidam-markets/"
DOW = ["שני", "שלישי", "רביעי", "חמישי", "שישי", "שבת", "ראשון"]   # datetime.weekday


def il_stamp():
    now = datetime.now(timezone.utc)
    return (now + timedelta(hours=il_off(now))).strftime("%d/%m/%Y %H:%M")


def word(v):
    return "חיובי" if v >= 66 else "זהיר" if v >= 45 else "הגנתי"


def build(days, sell_dates, friday):
    """שבוע המסחר שמסתיים ביום שישי הנתון (ISO) — מתוך רשומות history."""
    fri = datetime.strptime(friday, "%Y-%m-%d").date()
    mon = fri - timedelta(days=4)
    week = [d for d in days if mon.isoformat() <= d["date"] <= friday]
    before = [d for d in days if d["date"] < mon.isoformat()]
    if not week:
        return None
    prev = before[-1] if before else None
    out_days, last_spx = [], (prev or {}).get("spx")
    for d in week:
        chg = None
        if d.get("spx") is not None and last_spx:
            chg = round((d["spx"] / last_spx - 1) * 100, 2)
        dt = datetime.strptime(d["date"], "%Y-%m-%d")
        out_days.append({
            "date": d["date"], "dow": DOW[dt.weekday()], "label": f"{dt.day}.{dt.month}",
            "combined": d.get("combined"), "spx": d.get("spx"), "chg": chg,
            "headline": d.get("headline") or "", "sell": d["date"] in sell_dates,
        })
        if d.get("spx") is not None:
            last_spx = d["spx"]
    first, last = week[0], week[-1]
    end = last_trading(fri)   # שישי חג → השבוע נגמר בחמישי (26.12.2026)
    spx_pct = None
    base = (prev or {}).get("spx") or first.get("spx")
    if base and last.get("spx"):
        spx_pct = round((last["spx"] / base - 1) * 100, 2)
    summary = {
        "combStart": (prev or first).get("combined"), "combEnd": last.get("combined"),
        "spxPct": spx_pct, "vixStart": (prev or first).get("vix"), "vixEnd": last.get("vix"),
        "sellDays": sum(1 for d in out_days if d["sell"]),
        # 26.9.2026 (איציק): combStart הוא בכוונה סגירת שישי הקודם (שישי-לשישי, כמו S&P ו-VIX) —
        # הקריאה של יום שני היא כבר תוצאה של השבוע. כדי שהמסלול בתוך השבוע לא ייעלם בין
        # שני מספרים דומים ("60 → 60"), נשמרים גם השפל והשיא של חמשת הימים.
        "combLow": min((d.get("combined") for d in week if d.get("combined") is not None), default=None),
        "combHigh": max((d.get("combined") for d in week if d.get("combined") is not None), default=None),
    }
    return {
        "weekOf": friday, "from": mon.isoformat(), "to": end.isoformat(),
        "label": f"{mon.day}–{end.day}.{end.month}" if mon.month == end.month else f"{mon.day}.{mon.month}–{end.day}.{end.month}",
        "days": out_days, "summary": summary,
        "_meta": {"updatedAt": il_stamp(), "source": "build_weekly"},
    }


def compose_tg(w):
    s = w["summary"]
    pct = lambda v: "—" if v is None else f"{v:+.2f}%"
    lines = [f"🗓 <b>סיכום השבוע · {w['label']}</b>",
             f"S&amp;P 500 {pct(s['spxPct'])} · מד השוק {s['combStart']}→{s['combEnd']} ({word(s['combEnd'] or 0)})"
             + (" · יום מכירה רחבה אחד" if s["sellDays"] == 1 else f" · {s['sellDays']} ימי מכירה רחבה" if s["sellDays"] else ""), ""]
    for d in w["days"]:
        head = f"<b>{d['dow']}</b> {d['label']} · {pct(d['chg'])} · מד {d['combined']}" + (" ▲" if d["sell"] else "")
        lines.append(head)
        if d["headline"]:
            lines.append(f"   {d['headline']}")
    lines += ["", f'🔗 <a href="{SITE}">The Daily Edge</a>']
    return "\n".join(lines)


# ── "לאן זרם הכסף" (19.9.2026, איציק): שכבת הסקטורים של הסיכום השבועי ────────────
# דוח הרוטציה השבועי (טאב סקטורים, data/sectors/sectors-YYYY-MM-DD.html) מגיע בדרך כלל
# בשבת בערב — אחרי שהסיכום כבר נבנה. לכן הצירוף רץ בכל מחזור, גם כשהשבוע "כבר סוכם":
# אם יש דוח מ-0–3 ימים אחרי יום שישי של השבוע ואין עדיין בלוק sectors — מוסיפים.
# חילוץ דטרמיניסטי (מבנה הדוח יציב מ-5.9.2026): המשפט הראשון של "בחמישה משפטים" +
# זוגות "סקטור · X% ← Y%" מתרשים "מכאן הכסף יצא". החלטות-מסחר אישיות (יצאנו/סטופ…)
# לא נכנסות — הן נשארות בטאב סקטורים. כל כשל → בלי בלוק, לא מפיל כלום.
import re as _re
_PERSONAL = ("יצאנו", "נכנסנו", "הסטופ", "מכרנו", "קנינו", "הפוזיציה שלנו")


def _txt(h):
    import html as _h
    return _re.sub(r"\s+", " ", _h.unescape(_re.sub(r"<[^>]+>", " ", h))).strip()


def sectors_block(week_of):
    idx = load(os.path.join(DATA, "sectors.json")) or {}
    fri = datetime.strptime(week_of, "%Y-%m-%d").date()
    for rep in idx.get("reports", []):
        try:
            rd = datetime.strptime(rep["date"], "%Y-%m-%d").date()
        except Exception:
            continue
        if not (0 <= (rd - fri).days <= 3):
            continue
        path = os.path.join(ROOT, rep["file"].replace("/", os.sep))
        try:
            with open(path, "r", encoding="utf-8") as f:
                h = f.read()
        except Exception:
            continue
        out = {"date": rep["date"], "file": rep["file"], "title": rep.get("title") or ""}
        # 31.10.2026: דוח גרסה 2 (build_rotation.render_html_v2) נושא בלוק JSON מוכן — lead/out/held/marketBreadth —
        # במקום שנגרד את ה-HTML. הגירוד שלמטה נשאר לדוחות הישנים (עד 24.10) ולעותקים מ-nidam-reports.
        mj = _re.search(r'<script type="application/json" id="rotation-summary">(.*?)</script>', h, _re.S)
        if mj:
            try:
                summ = json.loads(mj.group(1).replace("<\\/", "</"))
            except ValueError:
                summ = None
            if isinstance(summ, dict) and summ.get("lead"):
                for k in ("lead", "out", "held", "heldIn", "best", "marketBreadth", "marketBreadthPrev"):
                    if summ.get(k) is not None:
                        out[k] = summ[k]
                if any(w in out["lead"] for w in _PERSONAL):
                    out.pop("lead")
                return out
        i = h.find("בחמישה משפטים")
        if i >= 0:
            # 3.10.2026: הדוח עבר מפסקה (<p>) לרשימה ממוספרת (<ol><li>) — לוקחים את הראשון מביניהם
            m = _re.search(r"<(p|li)[^>]*>(.*?)</\1>", h[i:], _re.S)
            if m:
                first = _re.split(r"(?<=[^\d])\.\s", _txt(m.group(2)), maxsplit=1)[0].strip()
                if first and not first.endswith("."):
                    first += "."
                if 30 <= len(first) <= 260 and not any(w in first for w in _PERSONAL):
                    out["lead"] = first
        # 3.10.2026: הכותרת בתרשים התקצרה ל"הכסף יצא" / "הכסף נכנס" (ומופיעה גם בכותרת הפרק —
        # לכן מעוגנים בסוף תגית ה-<text>)
        j = h.find("מכאן הכסף יצא")
        if j < 0:
            j = h.find("הכסף יצא</text>")
        if j >= 0:
            ends = [x for x in (h.find("לאן הוא הלך", j), h.find("לכאן הכסף נכנס", j), h.find("הכסף נכנס</text>", j)) if x > j]
            k = min(ends) if ends else -1
            seg = h[j: k if k > j else j + 3000]
            texts = [_txt(t) for t in _re.findall(r"<text[^>]*>([^<]+)</text>", seg)]
            pairs, name = [], None
            for t in texts:
                mv = _re.match(r"^(\d+)%\s*←\s*(\d+)%$", t)
                if mv and name:
                    pairs.append({"name": _re.sub(r"\s*\(.*?\)", "", name).strip(), "from": int(mv.group(1)), "to": int(mv.group(2))})
                    name = None
                elif not mv:
                    name = t
            # 3.10.2026: הדוח הפך את סדר הזוג ל"עכשיו ← לפני" (נכון לקריאה מימין לשמאל). בקופסת
            # היציאה הרוחב ירד — אם רוב הזוגות "עולים", הסדר הפוך → מחליפים
            if pairs and sum(1 for x in pairs if x["to"] > x["from"]) > len(pairs) / 2:
                pairs = [{"name": x["name"], "from": x["to"], "to": x["from"]} for x in pairs]
            if pairs:
                out["out"] = pairs[:5]
        # הצד השני של התרשים (19.9.2026, איציק: "הורדת את הבריאות שהיה הכי חזק"): הקופסה
        # השנייה משתנה משבוע לשבוע — "🟢 לכאן הכסף נכנס" עם זוגות, "X% יציב", או טקסט חופשי
        # ("רק ירדו פחות: בריאות 56% יציב, טכנולוגיה 58%"). אוספים כל "שם + אחוז" עד שורת "רקע:".
        if j >= 0:
            k2 = h.find("</svg>", j)
            seg_all = h[j: k2 if k2 > j else j + 6000]
            m2 = _re.search(r"(לכאן הכסף נכנס[^<]*|לאן הוא הלך[^<]*|הכסף נכנס(?=</text>))", seg_all)
            if m2:
                texts2 = [_txt(t) for t in _re.findall(r"<text[^>]*>([^<]+)</text>", seg_all[m2.start():])]
                held, name2 = [], None
                for t in texts2:
                    if t.startswith("רקע"):
                        break
                    mv = _re.match(r"^(\d+)%\s*←\s*(\d+)%$", t)
                    ms = _re.match(r"^(\d+)%\s*יציב$", t)
                    if mv and name2:
                        held.append({"name": _re.sub(r"\s*\(.*?\)", "", name2).strip(), "from": int(mv.group(1)), "to": int(mv.group(2))}); name2 = None
                    elif ms and name2:
                        held.append({"name": _re.sub(r"\s*\(.*?\)", "", name2).strip(), "to": int(ms.group(1)), "stable": True}); name2 = None
                    else:
                        inline = _re.findall(r"([א-ת][א-ת\"׳' ]{2,18}?)\s(\d{1,3})%(\s*יציב)?", t)
                        if inline:
                            for nm, pc, stb in inline:
                                nm = _re.sub(r"^.*[:\"]\s*", "", nm).strip()
                                if nm and not nm.startswith("רק"):
                                    held.append({"name": nm, "to": int(pc), "stable": bool(stb.strip())})
                            name2 = None
                        elif "%" not in t and len(t) <= 28:
                            name2 = t
                # אותו היפוך-סדר כמו בקופסת היציאה: בקופסת "נכנס" הרוחב עלה
                pr = [x for x in held if x.get("from") is not None]
                if "נכנס" in m2.group(1) and pr and sum(1 for x in pr if x["to"] < x["from"]) > len(pr) / 2:
                    held = [dict(x, **{"from": x["to"], "to": x["from"]}) if x.get("from") is not None else x for x in held]
                out_names = {o["name"] for o in out.get("out", [])}
                held = [x for x in held if x["name"] not in out_names][:4]
                if held:
                    out["held"] = held
                    out["heldIn"] = "נכנס" in m2.group(1)
        mbest = _re.search(r"<tr><td><strong>([^<]+)</strong>[^\n]*?הטוב[הא]? בשוק השבוע\s*\(([+−-]?[\d.]+)\)", h)
        if mbest:
            try:
                out["best"] = {"name": mbest.group(1).strip(), "pct": float(mbest.group(2).replace("−", "-"))}
            except ValueError:
                pass
        # 27.9.2026: הדוח משנה ניסוח משבוע לשבוע — "שוק: 28% רוחב" (19.9) / "רק 26% מהמניות במגמת עלייה" (26.9)
        # 3.10.2026: "רוחב השוק 25%" / "רוחב השוק (אחוז המניות מעל ממוצע 50) — כרגע 25%"
        mb = (_re.search(r"שוק:\s*(\d+)%\s*רוחב", _txt(h)) or _re.search(r"(\d+)%\s*מהמניות\s+במגמת\s+עלייה", _txt(h))
              or _re.search(r"רוחב השוק[^\d%]{0,60}?(\d+)%", _txt(h)))
        if mb:
            out["marketBreadth"] = int(mb.group(1))
        if out.get("lead") or out.get("out"):
            return out
    return None


def attach_sectors():
    """מוסיף/מרענן את בלוק sectors ב-weekly.json הקיים. מחזיר True אם נכתב שינוי."""
    w = load(OUT) or {}
    if not w.get("weekOf"):
        return False
    try:
        blk = sectors_block(w["weekOf"])
    except Exception as e:
        print(f"[warn] sectors_block נכשל: {e}")
        return False
    if not blk or blk == w.get("sectors"):
        return False
    w["sectors"] = blk
    with open(OUT, "w", encoding="utf-8") as f:
        json.dump(w, f, ensure_ascii=False, indent=1)
    print(f"[ok] 'לאן זרם הכסף' צורף לסיכום השבועי מדוח {blk['date']} ({len(blk.get('out') or [])} סקטורים)")
    return True


def refresh_headlines(days):
    """10.10.2026: הכותרת של שישי חסרה ברצועת חמשת הימים — הסיכום נבנה ב-05:30 כשהדשבורד נקלט,
    והניתוח של שישי נכתב רק ב-06:21 (archive_scores שומר אותו ל-history.json). משלימים כותרות
    ריקות מ-history בכל מחזור, גם כשהשבוע כבר סוכם. מחזיר True אם נכתב שינוי."""
    w = load(OUT) or {}
    if not w.get("days"):
        return False
    by_date = {d["date"]: d.get("headline") or "" for d in days}
    changed = False
    for d in w["days"]:
        if not d.get("headline") and by_date.get(d["date"]):
            d["headline"] = by_date[d["date"]]
            changed = True
    if changed:
        with open(OUT, "w", encoding="utf-8") as f:
            json.dump(w, f, ensure_ascii=False, indent=1)
        print("[ok] כותרות יומיות חסרות הושלמו בסיכום השבועי")
    return changed


def main():
    force = "--force" in sys.argv
    hist = load(os.path.join(DATA, "history.json")) or {}
    days = sorted(hist.get("days", []), key=lambda d: d["date"])
    if not days:
        print("[skip] אין history.json.")
        return 0
    # השבוע השלם האחרון: היום האחרון במאגר חייב להיות יום שישי
    last = days[-1]["date"]
    last_dt = datetime.strptime(last, "%Y-%m-%d")
    # 26.12.2026: יום שישי חג (חג המולד, ראש השנה, שישי הטוב) → סגירת חמישי סוגרת את השבוע, ומסכמים משבת
    # (שעון ישראל), כמו בשבוע רגיל. weekOf נשאר יום שישי הקלנדרי — ככה הסקטורים, הצפי והאתר לא משתנים; to = הסגירה האחרונה.
    fri = week_friday(last_dt.date())
    now = datetime.now(timezone.utc)
    today = (now + timedelta(hours=il_off(now))).date()
    if last_dt.weekday() != 4 and last_trading(fri) == last_dt.date() and today > fri:
        last = fri.isoformat()
    elif last_dt.weekday() != 4:
        if not force:
            print(f"[skip] היום האחרון במאגר ({last}) אינו יום שישי — השבוע עוד לא הסתיים.")
            return 0
        fridays = [d["date"] for d in days if datetime.strptime(d["date"], "%Y-%m-%d").weekday() == 4]
        if not fridays:
            print("[skip] אין אף יום שישי במאגר.")
            return 0
        last = fridays[-1]
    st = load(STATE) or {}
    if st.get("weekOf") == last and not force:
        print(f"[ok] השבוע שמסתיים ב-{last} כבר סוכם.")
        attach_sectors()      # דוח הסקטורים מגיע אחרי הסיכום — מצרפים כשהוא נוחת
        refresh_headlines(days)   # הכותרת של שישי נכתבת אחרי הבנייה (10.10.2026)
        return 0

    idx = load(os.path.join(DATA, "indices.json")) or {}
    sell = {s["date"] for s in ((idx.get("riskOff") or {}).get("sellDaysMap") or []) if s.get("isSell")}
    w = build(days, sell, last)
    if not w:
        print("[skip] אין רשומות לשבוע הזה.")
        return 0
    # הסיכום המילולי נכתב אחר-כך ע"י רוטינת nidam-weekly-narrative ישירות לתוך
    # weekly.json — בנייה מחדש של אותו שבוע (למשל --force) לא תמחק אותו
    prev_w = load(OUT) or {}
    if prev_w.get("weekOf") == w["weekOf"] and prev_w.get("narrative"):
        w["narrative"] = prev_w["narrative"]
    if prev_w.get("weekOf") == w["weekOf"] and prev_w.get("sectors"):
        w["sectors"] = prev_w["sectors"]
    try:
        _sb = sectors_block(w["weekOf"])
        if _sb:
            w["sectors"] = _sb
    except Exception as e:
        print(f"[warn] sectors_block נכשל: {e}")
    with open(OUT, "w", encoding="utf-8") as f:
        json.dump(w, f, ensure_ascii=False, indent=1)
    print(f"[done] סיכום השבוע {w['label']} נכתב · S&P {w['summary']['spxPct']}% · מד {w['summary']['combStart']}→{w['summary']['combEnd']}")

    token, chat = os.environ.get("TELEGRAM_BOT_TOKEN"), os.environ.get("TELEGRAM_CHANNEL")
    if token and chat:
        try:
            send(token, chat, compose_tg(w))
            print("[ok] נשלח לערוץ.")
        except Exception as e:
            print(f"[warn] שליחת טלגרם נכשלה: {e}")
    else:
        print("[info] אין סודות טלגרם — לא נשלח.")
    with open(STATE, "w", encoding="utf-8") as f:
        json.dump({"weekOf": last, "at": il_stamp()}, f, ensure_ascii=False)
    return 0


if __name__ == "__main__":
    sys.exit(main())
