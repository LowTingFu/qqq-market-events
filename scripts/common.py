"""Shared helpers: JSON IO and event move statistics (stdlib only)."""
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DATA = ROOT / "data"


def load(name):
    with open(DATA / name, encoding="utf-8") as f:
        return json.load(f)


def save(name, obj):
    """Write JSON (prices rows one per line to keep git diffs small)."""
    with open(DATA / name, "w", encoding="utf-8") as f:
        if isinstance(obj, dict) and "rows" in obj:  # prices: one row per line
            head = {k: v for k, v in obj.items() if k != "rows"}
            h = json.dumps(head, indent=1, ensure_ascii=False)[:-2]
            f.write(h + ',\n "rows": [\n' + ",\n".join("  " + json.dumps(r) for r in obj["rows"]) + "\n ]\n}\n")
        else:
            json.dump(obj, f, indent=1, ensure_ascii=False)
            f.write("\n")


def load_prices():
    p = load("prices.json")
    return p, p["rows"]  # rows: [date, open, high, low, close, volume]


def event_stats(date, rows):
    """close and 1d/5d/21d % moves (trading-day offsets) for a date; None -> 'n/a' in the UI."""
    dates = [r[0] for r in rows]
    if date not in dates:
        raise ValueError(f"{date} is not a QQQ trading day in data/prices.json")
    i = dates.index(date)
    c = [r[4] for r in rows]

    def fwd(k):
        return round((c[i + k] / c[i] - 1) * 100, 2) if i + k < len(c) else None

    return {
        "close": round(c[i], 2),
        "chg_1d": round((c[i] / c[i - 1] - 1) * 100, 2) if i > 0 else None,
        "chg_5d": fwd(5),
        "chg_21d": fwd(21),
    }


def recompute_events(events, rows):
    for e in events:
        e.update(event_stats(e["date"], rows))
    events.sort(key=lambda e: (e["date"], e["label"]))
    return events
