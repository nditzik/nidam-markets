#!/usr/bin/env python3
"""
stories.py — הפינה "מעבר למספרים" בבית (26.12.2026, איציק).

גרוק שולח כל יום ב-23:45 שעון ישראל מייל "Daily Stories – DD.MM.YYYY" (6–8 סיפורים: כותרת, תחום,
מה קרה, הרקע, למה זה חשוב, הצד השני, סטטוס, מקורות). גרוק אוסף, הרוטינה עורכת:

  relay            (ה-Action) המייל האחרון → data/stories/inbox.json. בלי GMAIL_APP_PASSWORD — יציאה שקטה.
  gate             (הרוטינה) יש מייל טרי שעוד לא נכתבה ממנו פינה? "WRITE" (קוד 0) / "SKIP: סיבה" (קוד 3).
  publish FILE     (הרוטינה) בודק טיוטה וכותב data/stories.json. טיוטה לא תקינה — לא נכתב כלום (קוד 2).

הבדיקה ב-publish: 3–4 סיפורים, אורכים, תחום וסטטוס מהרשימה, וכל קישור חייב להופיע במייל.
הוראות הכתיבה: scripts/prompts/stories.md. בדיקה: python scripts/tests/test_stories.py
"""
import email.header
import email.utils
import html
import imaplib
import json
import os
import re
import sys
from datetime import datetime, timedelta, timezone

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import imap_util  # noqa: E402
from iltime import IL  # noqa: E402

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SENDER = "nditzik@gmail.com"
SUBJ_RE = re.compile(r"^\s*Daily Stories\s*[–—-]\s*(\d{1,2})\.(\d{1,2})\.(\d{4})", re.I)
FRESH_H = 40          # מייל ישן יותר לא הופך לפינה חדשה
KINDS = ("חברות", "טכנולוגיה", "העולם", "אנשים וכסף")
STATUS = ("אושר רשמית", "דווח, לא אושר רשמית", "דעה")
FIELDS = [("title", "כותרת"), ("kind", "תחום"), ("what", "מה קרה"), ("background", "הרקע"), ("why", "למה זה חשוב"),
          ("other", "הצד השני"), ("status", "סטטוס"), ("sources", "מקורות")]
LIMITS = {"title": (12, 60), "what": (40, 260), "why": (30, 240), "open": (15, 170), "srcLabel": (3, 60)}
URL_RE = re.compile(r"https?://[^\s<>\"')\]]+")


def p(root, name):
    return os.path.join(root, "data", name)


def load(path):
    try:
        with open(path, encoding="utf-8") as f:
            return json.load(f)
    except (OSError, ValueError):
        return None


def save(path, obj):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", encoding="utf-8") as f:
        json.dump(obj, f, ensure_ascii=False, indent=1)


def body_of(msg):
    plain = rich = ""
    for part in msg.walk():
        if part.get_content_maintype() != "text" or part.get_filename():
            continue
        raw = (part.get_payload(decode=True) or b"").decode(part.get_content_charset() or "utf-8", "replace")
        if part.get_content_subtype() == "plain":
            plain += raw
        elif part.get_content_subtype() == "html":
            rich += raw
    if len(plain.strip()) > 200:
        return plain
    rich = re.sub(r"<(style|script)\b.*?</\1>", "", rich, flags=re.S | re.I)
    rich = re.sub(r"<a\b[^>]*href=[\"'](http[^\"']+)[\"'][^>]*>(.*?)</a>", r"\2 \1 ", rich, flags=re.S | re.I)
    rich = re.sub(r"<(br|/p|/div|/li|/h\d|/tr)\b[^>]*>", "\n", rich, flags=re.I)
    return html.unescape(re.sub(r"<[^>]+>", "", rich)) or plain


def parse(text):
    """טקסט המייל → רשימת סיפורים. כותרות השדות קבועות בפקודה של גרוק; ** ומספור לפניהן נסבלים."""
    text = text.replace("\r", "")
    names = "|".join(re.escape(n) for _, n in FIELDS)
    label = re.compile(r"^[ \t]*(?:\d+[.)][ \t]*)?\**(%s)\**[ \t]*:\**[ \t]*" % names, re.M)
    out = []
    for part in re.split(r"^[ \t#*]*סיפור[ \t]+\d+[^\n]*$", text, flags=re.M)[1:]:
        hits = list(label.finditer(part))
        s = {}
        for i, h in enumerate(hits):
            key = next(k for k, n in FIELDS if n == h.group(1))
            val = part[h.end():hits[i + 1].start() if i + 1 < len(hits) else len(part)].strip()
            s.setdefault(key, val)
        if not s.get("title") or not s.get("what"):
            continue
        src = s.pop("sources", "")
        s = {k: re.sub(r"\s+", " ", v) for k, v in s.items()}
        s["sources"] = []
        for line in src.split("\n"):
            for u in URL_RE.findall(line):
                name = re.sub(r"^[\s\-•*\d.)]+", "", line.split("http")[0]).strip(" :–-")
                s["sources"].append({"name": name[:80], "url": u.rstrip(".,;")})
        out.append(s)
    return out


def subject_of(m):
    return str(email.header.make_header(email.header.decode_header(m.get("Subject") or "")))


def fetch_latest(done):
    pw = os.environ.get("GMAIL_APP_PASSWORD")
    if not pw:
        print("stories: אין GMAIL_APP_PASSWORD — דילוג")
        return None
    imap = imaplib.IMAP4_SSL("imap.gmail.com")
    imap.login(os.environ.get("GMAIL_USER") or SENDER, pw)
    imap.select('"[Gmail]/All Mail"', readonly=True)
    since = (datetime.now(timezone.utc) - timedelta(days=3)).strftime("%d-%b-%Y")
    typ, data = imap.search(None, "SUBJECT", '"Daily Stories"', "FROM", SENDER, "SINCE", since)
    msg = None
    for h in imap_util.headers(imap, data[0].split() if typ == "OK" and data and data[0] else []):
        if SENDER in (h["from"] or "").lower() and SUBJ_RE.match(h["subject"]):
            msg = None if h["message_id"] == done else imap_util.full(imap, h["id"])   # החדש ביותר בלבד
            break
    imap.logout()
    return msg


def relay(root=ROOT, message=None):
    path = p(root, "stories/inbox.json")
    old = load(path) or {}
    m = message if message is not None else fetch_latest(old.get("id"))
    if m is None:
        print("stories: אין מייל חדש")
        return 0
    g = SUBJ_RE.match(subject_of(m))
    items = parse(body_of(m)) if g else []
    if len(items) < 3:
        print("stories: רק %d סיפורים זוהו במייל — הקובץ הקיים נשאר" % len(items))
        return 0
    sent = email.utils.parsedate_to_datetime(m.get("Date"))
    if sent.tzinfo is None:
        sent = sent.replace(tzinfo=timezone.utc)
    sent = sent.astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    if old.get("sentAt", "") >= sent:
        print("stories: מייל ישן מהקיים — דילוג")
        return 0
    save(path, {"id": (m.get("Message-ID") or "").strip(), "sentAt": sent,
                "date": "%s-%02d-%02d" % (g.group(3), int(g.group(2)), int(g.group(1))), "items": items})
    print("stories: %d סיפורים מהמייל של %s" % (len(items), sent))
    return 0


def gate(root=ROOT, now=None):
    now = now or datetime.now(timezone.utc)
    box, cur = load(p(root, "stories/inbox.json")), load(p(root, "stories.json")) or {}
    if not box:
        return "SKIP: אין מייל סיפורים"
    if cur.get("srcSentAt", "") >= box["sentAt"]:
        return "SKIP: הפינה כבר נכתבה מהמייל הזה"
    age = (now - datetime.strptime(box["sentAt"], "%Y-%m-%dT%H:%M:%SZ").replace(tzinfo=timezone.utc)).total_seconds() / 3600
    if age > FRESH_H:
        return "SKIP: המייל האחרון ישן מדי (%d שעות)" % age
    return "WRITE"


def check(draft, box):
    """רשימת שגיאות (ריקה = תקין)."""
    err, items = [], draft.get("items") if isinstance(draft, dict) else None
    if not isinstance(items, list) or not 3 <= len(items) <= 4:
        return ["צריך 3–4 סיפורים ב-items"]
    known = {s["url"] for it in box["items"] for s in it["sources"]}
    for i, it in enumerate(items, 1):
        for k, (lo, hi) in LIMITS.items():
            v = it.get(k)
            if not isinstance(v, str) or not lo <= len(v.strip()) <= hi:
                err.append("סיפור %d: %s צריך להיות %d–%d תווים (עכשיו %s)" % (i, k, lo, hi, len(v) if isinstance(v, str) else "חסר"))
        if it.get("kind") not in KINDS:
            err.append("סיפור %d: kind מתוך %s" % (i, " / ".join(KINDS)))
        if it.get("status") not in STATUS:
            err.append("סיפור %d: status מתוך %s" % (i, " / ".join(STATUS)))
        if it.get("url") not in known:
            err.append("סיפור %d: url לא מופיע במייל של גרוק" % i)
        if re.search(r"(?:^|[\s(])[+−-]\d", " ".join(str(it.get(k, "")) for k in ("title", "what", "why", "open"))):
            err.append("סיפור %d: מספר עם סימן מתהפך בעברית — כתוב במילים (עלה/ירד)" % i)
    return err


def publish(path, root=ROOT, now=None):
    box, draft, cur = load(p(root, "stories/inbox.json")), load(path), load(p(root, "stories.json")) or {}
    if not box or not draft:
        print("stories: חסר inbox או טיוטה")
        return 2
    err = check(draft, box)
    if err:
        print("stories: לא פורסם\n" + "\n".join("· " + e for e in err))
        return 2
    il = (now or datetime.now(timezone.utc)).astimezone(IL)
    recent = [r for r in cur.get("recent", []) if r["d"] >= (il - timedelta(days=7)).strftime("%Y-%m-%d")]
    if cur.get("date") and cur["date"] != il.strftime("%Y-%m-%d"):
        recent += [{"d": cur["date"], "t": it["title"]} for it in cur.get("items", [])]
    keys = ["kind", "title", "what", "why", "open", "status", "srcLabel", "url"]
    save(p(root, "stories.json"), {
        "date": il.strftime("%Y-%m-%d"), "writtenAt": il.strftime("%d/%m/%Y %H:%M"), "srcSentAt": box["sentAt"],
        "items": [{k: it[k].strip() for k in keys} for it in draft["items"]], "recent": recent})
    print("stories: פורסמו %d סיפורים" % len(draft["items"]))
    return 0


if __name__ == "__main__":
    cmd = sys.argv[1] if len(sys.argv) > 1 else ""
    if cmd == "relay":
        sys.exit(relay())
    if cmd == "gate":
        r = gate()
        print(r)
        sys.exit(0 if r == "WRITE" else 3)
    if cmd == "publish" and len(sys.argv) > 2:
        sys.exit(publish(sys.argv[2]))
    print(__doc__)
    sys.exit(1)
