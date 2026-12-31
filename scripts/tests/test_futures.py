"""סגירה קודמת של חוזים — מקרים אמיתיים מ-30–31.12.2026."""
import os, sys
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
from datetime import datetime
from fetch_market import settle_prev, NY
T = lambda d, h=0, m=0: datetime(2026, 12, d, h, m, tzinfo=NY).timestamp()
ES = [(T(28), 7480.25), (T(29), 7455.0), (T(30), 7391.5), (T(30, 23, 4), 7380.0)]
BZ = [(T(28), 90.15), (T(29), 89.37), (T(30), 87.03), (T(30, 23, 4), 87.32)]
tb = (87.47, 84.32, T(30, 23, 9))
ok = [
    (settle_prev(7380, 7455.0, T(30, 23, 4), ES), 7391.5),            # תקוע על לפני יומיים
    (settle_prev(7380, 7391.5, T(30, 23, 4), ES), 7391.5),            # תקין
    (settle_prev(7388.25, 7455.0, T(30, 16, 4), ES), 7455.0),         # אותו יום — מול אתמול
    (settle_prev(7454.25, 7480.25, T(30, 6, 4), ES), 7455.0),         # תקוע בבוקר (30.12 14:06)
    (settle_prev(87.32, 87.18, T(30, 23, 4), BZ, tb), 84.32),         # ברנט: נרות על חוזה אחר → TradingView
    (settle_prev(87.32, 87.18, T(30, 23, 4), BZ), 87.18),             # ואין TradingView → Yahoo
    (settle_prev(7380, 7455.0, T(30, 23, 4), []), 7455.0),
]
for i, (a, b) in enumerate(ok): assert a == b, (i, a, b)
print("ok", len(ok))
