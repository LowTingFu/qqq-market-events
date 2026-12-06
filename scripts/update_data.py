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


def refresh(qqq, ixic, gspc, now=None):
    """Pure function over three DataFrames (Open/High/Low/Close/Volume); writes data/*.json."""
    q = qqq[qqq.index >= FIRST]
    rows = [[d.strftime("%Y-%m-%d"), round(float(r.Open), 2), round(float(r.High), 2), round(float(r.Low), 2),
             round(float(r.Close), 2), int(r.Volume)] for d, r in q.iterrows()]
    try:
        old = common.load("prices.json")["rows"]
    except FileNotFoundError:
        old = []
    if len(rows) < len(old) - 1 or (old and rows[0][0] != old[0][0]):
        raise SystemExit(f"refusing to overwrite: fetched {len(rows)} rows vs {len(old)} stored")
    now = now or dt.datetime.now(dt.timezone.utc)
    prices = dict(symbol="QQQ", source="Yahoo Finance via yfinance (unadjusted close)",
                  last_close_date=rows[-1][0], updated_utc=now.strftime("%Y-%m-%dT%H:%M:%SZ"),
                  fields=["date", "open", "high", "low", "close", "volume"], rows=rows)
    old_meta = None
    try:
        old_meta = common.load("prices.json")
    except FileNotFoundError:
        pass
    if old_meta and old_meta["rows"] == rows:
        prices["updated_utc"] = old_meta["updated_utc"]  # no change -> no commit
    common.save("prices.json", prices)

    events = common.load("events.json")
    common.save("events.json", common.recompute_events(events, rows))

    ix = ixic[["Close", "Volume"]]
    gs = gspc[["Close", "Volume"]].reindex(ix.index)
    if gs.Close.isna().any():  # fill rare gaps so alignment holds
        gs = gs.ffill()
    dates = [d.strftime("%Y-%m-%d") for d in ix.index]
    res = ibd.build(dates, [float(x) for x in ix.Close], [float(x) for x in ix.Volume],
                    [float(x) for x in gs.Close], [float(x) for x in gs.Volume], common.load("ibd_published.json"))
    common.save("ibd.json", res)
    print("QQQ last close", rows[-1][0], rows[-1][4], "| events", len(events), "| IBD markers", len(res["markers"]),
          "| status:", res["current"]["status"], "since", res["current"]["since"], "dist days", res["current"]["dist_days"])


def main():
    refresh(fetch("QQQ"), fetch("^IXIC"), fetch("^GSPC"))


if __name__ == "__main__":
    main()
