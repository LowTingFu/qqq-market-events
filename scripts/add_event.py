#!/usr/bin/env python3
"""Add or remove a chart event in data/events.json (stdlib only).

Add:    python3 scripts/add_event.py --date 2026-12-09 --label "FOMC hike" \
          --category "Fed/Macro" --writeup "Two or three sentences." --source https://...
Remove: python3 scripts/add_event.py --remove --date 2026-12-09 [--label "FOMC hike"]
List:   python3 scripts/add_event.py --list [--last 10]
Categories: Fed/Macro, Crisis, AI/Tech, Policy/Geopolitics, Market turning point
Adding dedupes by date+label (an existing one is replaced). Stats (close, 1d/5d/21d) come from
data/prices.json, so the date must be a QQQ trading day already in the price file.
"""
import argparse
import sys

sys.path.insert(0, __file__.rsplit("/", 1)[0])
import common  # noqa: E402

CATEGORIES = ["Fed/Macro", "Crisis", "AI/Tech", "Policy/Geopolitics", "Market turning point"]


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--date")
    ap.add_argument("--label")
    ap.add_argument("--category", choices=CATEGORIES)
    ap.add_argument("--writeup")
    ap.add_argument("--source", default="")
    ap.add_argument("--note", default="")
    ap.add_argument("--remove", action="store_true")
    ap.add_argument("--list", action="store_true")
    ap.add_argument("--last", type=int, default=0)
    a = ap.parse_args()

    events = common.load("events.json")
    _, rows = common.load_prices()

    if a.list:
        for e in events[-a.last:] if a.last else events:
            print(e["date"], "|", e["label"], "|", e["category"])
        return

    if not a.date:
        ap.error("--date is required")

    if a.remove:
        keep = [e for e in events if not (e["date"] == a.date and (a.label is None or e["label"] == a.label))]
        n = len(events) - len(keep)
        if not n:
            sys.exit(f"no event found for {a.date}" + (f" / {a.label}" if a.label else ""))
        common.save("events.json", keep)
        print(f"removed {n} event(s); {len(keep)} remain")
        return

    for f in ("label", "category", "writeup"):
        if not getattr(a, f):
            ap.error(f"--{f} is required when adding")
    events = [e for e in events if not (e["date"] == a.date and e["label"] == a.label)]
    ev = dict(date=a.date, label=a.label, category=a.category, writeup=a.writeup, source=a.source)
    try:
        ev.update(common.event_stats(a.date, rows))
    except ValueError as err:
        sys.exit(f"error: {err}")
    ev["note"] = a.note
    events.append(ev)
    common.save("events.json", common.recompute_events(events, rows))
    print(f"saved '{a.label}' on {a.date}; {len(events)} events")


if __name__ == "__main__":
    main()
