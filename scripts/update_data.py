#!/usr/bin/env python3
"""Daily refresh: fetch QQQ / ^IXIC / ^GSPC (yfinance), rewrite data/prices.json,
recompute event move stats and the computed IBD markers + current status.
Needs: pip install yfinance pandas.  Usage: python scripts/update_data.py"""
import datetime as dt
import sys

import pandas as pd

sys.path.insert(0, __file__.rsplit("/", 1)[0])
import common  # noqa: E402
import ibd  # noqa: E402

FIRST = "2020-01-02"


def fetch(ticker):
    import yfinance as yf
    d = yf.download(ticker, start="2019-06-01", auto_adjust=False, progress=False, threads=False)
    if d is None or d.empty:
        raise SystemExit(f"no data returned for {ticker}")
    d.columns = d.columns.get_level_values(0)
    d = d.dropna(subset=["Close"])
    d.index = pd.to_datetime(d.index).tz_localize(None)
    return d


def _iso(ts):
    return pd.Timestamp(ts).strftime("%Y-%m-%d")


def _closes(df, ticker):
    if df is None or df.empty:
        raise SystemExit(f"no data returned for {ticker}")
    d = df.dropna(subset=["Close"])
    if d.empty:
        raise SystemExit(f"no data returned for {ticker}")
    return d


def _refuse(reason):
    raise SystemExit(f"refusing to overwrite: {reason}")


def _load_optional(name):
    try:
        return common.load(name)
    except FileNotFoundError:
        return None


def _guard_qqq(rows, old_meta):
    """Keep every stored trading day; allow new days and in-place OHLCV revisions."""
    if not rows:
        _refuse("QQQ fetch has no rows on/after " + FIRST)
    if not old_meta:
        return
    old = old_meta["rows"]
    if not old:
        return
    if rows[0][0] != old[0][0]:
        _refuse(f"fetched first date {rows[0][0]} != stored {old[0][0]}")
    stored_last = old_meta.get("last_close_date") or old[-1][0]
    fetched_last = rows[-1][0]
    if fetched_last < stored_last:
        _refuse(f"QQQ last date {fetched_last} is older than stored {stored_last}")
    fetched_dates = {r[0] for r in rows}
    missing = [r[0] for r in old if r[0] not in fetched_dates]
    if missing:
        shown = ", ".join(missing[:5])
        extra = "" if len(missing) <= 5 else f" (+{len(missing) - 5} more)"
        _refuse(f"QQQ fetch drops stored trading days: {shown}{extra}")
    if len(rows) < len(old):
        _refuse(f"fetched {len(rows)} QQQ rows vs {len(old)} stored")


def _guard_indexes(qqq_last, ixic_last, gspc_last, old_ibd):
    """Refuse stale or mismatched ^IXIC / ^GSPC so IBD markers cannot regress."""
    if old_ibd:
        stored = (old_ibd.get("current") or {}).get("ixic_date")
        if stored and ixic_last < stored:
            _refuse(f"^IXIC last date {ixic_last} is older than stored {stored}")
        if stored and gspc_last < stored:
            _refuse(f"^GSPC last date {gspc_last} is older than stored IBD date {stored}")
    if not (qqq_last == ixic_last == gspc_last):
        _refuse(f"mismatched last dates: QQQ {qqq_last}, ^IXIC {ixic_last}, ^GSPC {gspc_last}")


def refresh(qqq, ixic, gspc, now=None):
    """Pure function over three DataFrames (Open/High/Low/Close/Volume); writes data/*.json."""
    qqq = _closes(qqq, "QQQ")
    ixic = _closes(ixic, "^IXIC")
    gspc = _closes(gspc, "^GSPC")
    q = qqq[qqq.index >= FIRST]
    rows = [[d.strftime("%Y-%m-%d"), round(float(r.Open), 2), round(float(r.High), 2), round(float(r.Low), 2),
             round(float(r.Close), 2), int(r.Volume)] for d, r in q.iterrows()]

    old_meta = _load_optional("prices.json")
    old_ibd = _load_optional("ibd.json")
    _guard_qqq(rows, old_meta)
    qqq_last, ixic_last, gspc_last = rows[-1][0], _iso(ixic.index[-1]), _iso(gspc.index[-1])
    _guard_indexes(qqq_last, ixic_last, gspc_last, old_ibd)

    events = common.load("events.json")
    missing_events = [e["date"] for e in events if e["date"] not in {r[0] for r in rows}]
    if missing_events:
        _refuse("QQQ fetch is missing event dates: " + ", ".join(missing_events[:5]))

    published = common.load("ibd_published.json")
    ixic_dates = {_iso(d) for d in ixic.index}
    missing_pub = [p["date"] for p in published if p["date"] not in ixic_dates]
    if missing_pub:
        _refuse("^IXIC fetch is missing IBD published dates: " + ", ".join(missing_pub[:5]))

    now = now or dt.datetime.now(dt.timezone.utc)
    prices = dict(symbol="QQQ", source="Yahoo Finance via yfinance (unadjusted close)",
                  last_close_date=rows[-1][0], updated_utc=now.strftime("%Y-%m-%dT%H:%M:%SZ"),
                  fields=["date", "open", "high", "low", "close", "volume"], rows=rows)
    if old_meta and old_meta["rows"] == rows:
        prices["updated_utc"] = old_meta["updated_utc"]  # no change -> no commit

    events = common.recompute_events(events, rows)

    ix = ixic[["Close", "Volume"]]
    gs = gspc[["Close", "Volume"]].reindex(ix.index)
    if gs.Close.isna().any():  # fill rare gaps so alignment holds
        gs = gs.ffill()
    dates = [d.strftime("%Y-%m-%d") for d in ix.index]
    res = ibd.build(dates, [float(x) for x in ix.Close], [float(x) for x in ix.Volume],
                    [float(x) for x in gs.Close], [float(x) for x in gs.Volume], published)

    # Write only after every guard and recompute succeeds, so a stale fetch cannot
    # leave prices.json updated while events.json / ibd.json stay behind (or vice versa).
    common.save("prices.json", prices)
    common.save("events.json", events)
    common.save("ibd.json", res)
    print("QQQ last close", rows[-1][0], rows[-1][4], "| events", len(events), "| IBD markers", len(res["markers"]),
          "| status:", res["current"]["status"], "since", res["current"]["since"], "dist days", res["current"]["dist_days"])


def main():
    refresh(fetch("QQQ"), fetch("^IXIC"), fetch("^GSPC"))


if __name__ == "__main__":
    main()
