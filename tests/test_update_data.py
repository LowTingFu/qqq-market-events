"""Unit tests for stale/regressing Yahoo fetches in scripts/update_data.py."""
import json
import shutil
import sys
import tempfile
import unittest
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parent.parent
SCRIPTS = ROOT / "scripts"
DATA = ROOT / "data"
sys.path.insert(0, str(SCRIPTS))

import common  # noqa: E402
import update_data  # noqa: E402


def _ohlcv(dates, close=100.0, volume=1_000_000, opens=None, highs=None, lows=None, closes=None, volumes=None):
    idx = pd.to_datetime(list(dates))
    n = len(idx)
    return pd.DataFrame(
        {
            "Open": list(opens) if opens is not None else [close] * n,
            "High": list(highs) if highs is not None else [close] * n,
            "Low": list(lows) if lows is not None else [close] * n,
            "Close": list(closes) if closes is not None else [close] * n,
            "Volume": list(volumes) if volumes is not None else [volume] * n,
        },
        index=idx,
    )


def _qqq_from_rows(rows):
    return _ohlcv(
        [r[0] for r in rows],
        opens=[r[1] for r in rows],
        highs=[r[2] for r in rows],
        lows=[r[3] for r in rows],
        closes=[r[4] for r in rows],
        volumes=[r[5] for r in rows],
    )


def _index_frame(last, extra_dates=()):
    dates = list(pd.bdate_range("2019-06-03", last).strftime("%Y-%m-%d"))
    for d in extra_dates:
        if d not in dates:
            dates.append(d)
    dates = sorted(set(dates))
    return _ohlcv(dates, close=10000.0, volume=2_000_000_000)


def _next_business_day(iso_date):
    """Next weekday after a stored session date (Friday -> Monday)."""
    return (pd.Timestamp(iso_date) + pd.offsets.BDay(1)).strftime("%Y-%m-%d")


class RefreshGuardTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.data_dir = Path(self.tmp.name)
        for name in ("prices.json", "events.json", "ibd.json", "ibd_published.json"):
            shutil.copy(DATA / name, self.data_dir / name)
        self._orig_data = common.DATA
        common.DATA = self.data_dir
        self.prices = json.loads((self.data_dir / "prices.json").read_text())
        self.events = json.loads((self.data_dir / "events.json").read_text())
        self.ibd = json.loads((self.data_dir / "ibd.json").read_text())
        self.published = json.loads((self.data_dir / "ibd_published.json").read_text())
        self.pub_dates = [p["date"] for p in self.published]
        self.qqq = _qqq_from_rows(self.prices["rows"])
        last = self.prices["last_close_date"]
        self.ixic = _index_frame(last, self.pub_dates)
        self.gspc = _index_frame(last, self.pub_dates)

    def tearDown(self):
        common.DATA = self._orig_data
        self.tmp.cleanup()

    def _snapshot(self):
        return {name: (self.data_dir / name).read_bytes() for name in ("prices.json", "events.json", "ibd.json")}

    def _assert_unchanged(self, before):
        after = self._snapshot()
        self.assertEqual(before, after)

    def test_current_fetch_rewrites_without_dropping_days(self):
        now = pd.Timestamp(self.prices["last_close_date"] + "T22:30:00Z")
        update_data.refresh(self.qqq, self.ixic, self.gspc, now=now)
        prices = json.loads((self.data_dir / "prices.json").read_text())
        self.assertEqual(prices["last_close_date"], self.prices["last_close_date"])
        self.assertEqual(len(prices["rows"]), len(self.prices["rows"]))
        self.assertEqual(prices["rows"][-1][0], self.prices["rows"][-1][0])
        ibd = json.loads((self.data_dir / "ibd.json").read_text())
        self.assertEqual(ibd["current"]["ixic_date"], self.prices["last_close_date"])

    def test_appends_new_trading_day(self):
        new_day = _next_business_day(self.prices["last_close_date"])
        self.assertGreater(new_day, self.prices["last_close_date"])
        qqq = pd.concat([self.qqq, _ohlcv([new_day], close=680.0, volume=50_000_000)])
        ixic = pd.concat([self.ixic, _ohlcv([new_day], close=25000.0, volume=3_000_000_000)])
        gspc = pd.concat([self.gspc, _ohlcv([new_day], close=6000.0, volume=3_000_000_000)])
        update_data.refresh(qqq, ixic, gspc)
        prices = json.loads((self.data_dir / "prices.json").read_text())
        self.assertEqual(prices["last_close_date"], new_day)
        self.assertEqual(prices["rows"][-1][0], new_day)
        self.assertEqual(len(prices["rows"]), len(self.prices["rows"]) + 1)
        ibd = json.loads((self.data_dir / "ibd.json").read_text())
        self.assertEqual(ibd["current"]["ixic_date"], new_day)

    def test_settled_close_can_revise_last_bar_in_place(self):
        rows = [list(r) for r in self.prices["rows"]]
        rows[-1][4] = round(rows[-1][4] + 0.1, 2)
        rows[-1][5] = rows[-1][5] + 1000
        qqq = _qqq_from_rows(rows)
        update_data.refresh(qqq, self.ixic, self.gspc)
        prices = json.loads((self.data_dir / "prices.json").read_text())
        self.assertEqual(prices["last_close_date"], self.prices["last_close_date"])
        self.assertEqual(prices["rows"][-1][4], rows[-1][4])
        self.assertEqual(len(prices["rows"]), len(self.prices["rows"]))

    def test_stale_qqq_fetch_does_not_drop_saved_day(self):
        """Stale Yahoo QQQ ended on the prior stored session and must not drop that day."""
        before = self._snapshot()
        stale_qqq = self.qqq.iloc[:-1]
        with self.assertRaises(SystemExit) as ctx:
            update_data.refresh(stale_qqq, self.ixic, self.gspc)
        self.assertIn("refusing to overwrite", str(ctx.exception))
        self.assertIn(self.prices["last_close_date"], str(ctx.exception))
        self._assert_unchanged(before)

    def test_one_row_shrink_is_rejected(self):
        """The old guard allowed len(rows) == len(old) - 1; that path must now fail."""
        before = self._snapshot()
        stale_qqq = self.qqq.iloc[:-1]
        self.assertEqual(len(stale_qqq), len(self.prices["rows"]) - 1)
        with self.assertRaises(SystemExit):
            update_data.refresh(stale_qqq, self.ixic.iloc[:-1], self.gspc.iloc[:-1])
        self._assert_unchanged(before)

    def test_stale_ixic_does_not_regress_ibd(self):
        before = self._snapshot()
        stored = self.ibd["current"]["ixic_date"]
        stale_ixic = self.ixic[self.ixic.index < stored]
        with self.assertRaises(SystemExit) as ctx:
            update_data.refresh(self.qqq, stale_ixic, self.gspc)
        self.assertIn("^IXIC", str(ctx.exception))
        self._assert_unchanged(before)

    def test_stale_gspc_does_not_forward_fill_latest_session(self):
        before = self._snapshot()
        stale_gspc = self.gspc.iloc[:-1]
        with self.assertRaises(SystemExit) as ctx:
            update_data.refresh(self.qqq, self.ixic, stale_gspc)
        self.assertIn("^GSPC", str(ctx.exception))
        self._assert_unchanged(before)

    def test_stale_fetch_does_not_recompute_events(self):
        events = list(self.events)
        last = self.prices["last_close_date"]
        events.append(
            dict(
                date=last,
                label="fixture event on last saved day",
                category="Fed/Macro",
                writeup="Used to prove a stale fetch cannot rewrite events.json.",
                source="",
                close=self.prices["rows"][-1][4],
                chg_1d=0.0,
                chg_5d=None,
                chg_21d=None,
                note="",
            )
        )
        (self.data_dir / "events.json").write_text(json.dumps(events, indent=1) + "\n")
        before = self._snapshot()
        with self.assertRaises(SystemExit):
            update_data.refresh(self.qqq.iloc[:-1], self.ixic, self.gspc)
        self._assert_unchanged(before)

    def test_missing_middle_session_is_rejected(self):
        before = self._snapshot()
        drop = self.prices["rows"][-3][0]
        qqq = self.qqq[self.qqq.index != drop]
        with self.assertRaises(SystemExit) as ctx:
            update_data.refresh(qqq, self.ixic, self.gspc)
        self.assertIn(drop, str(ctx.exception))
        self._assert_unchanged(before)

    def test_first_date_change_is_rejected(self):
        before = self._snapshot()
        qqq = self.qqq.iloc[1:]
        with self.assertRaises(SystemExit) as ctx:
            update_data.refresh(qqq, self.ixic, self.gspc)
        self.assertIn("first date", str(ctx.exception))
        self._assert_unchanged(before)


if __name__ == "__main__":
    unittest.main()
