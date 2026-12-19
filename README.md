# QQQ: how we got here

A static web app that overlays major market events on a QQQ daily chart (Jan 2020 to today), with an IBD-style market-status layer.

**Live:** https://lowtingfu.github.io/qqq-market-events/

- **Event dots** sit on the close of the event date, colour-coded by category (Fed/Macro, Crisis, AI/Tech, Policy/Geopolitics, Market turning point) and labelled. Labels thin out when zoomed out and all appear when zoomed in. Hover (or tap) a dot for a card with the write-up, QQQ close, 1/5/21-day moves and a source link.
- **IBD layer** (toggle): a status ribbon along the bottom (Confirmed uptrend / Under pressure / Correction) with triangles for follow-through days and warnings. *IBD published* markers are calls cited from Investor's Business Daily; *computed* markers come from Nasdaq data using a simplified version of IBD's rules. The current status shows in the header.
- Candles/line, linear/log, volume, category filters, range buttons.

No build step: `index.html`, `app.js`, `style.css`, vendored TradingView Lightweight Charts (`vendor/`) and JSON in `data/`.

## Data files

| File | What | Updated by |
|---|---|---|
| `data/prices.json` | QQQ daily OHLCV since 2020-01-02 (unadjusted close) | daily workflow |
| `data/events.json` | event dots: date, label, category, writeup, source + `close`, `chg_1d/5d/21d` | `scripts/add_event.py`; stats recomputed by the daily workflow |
| `data/ibd_published.json` | IBD-published calls (kept as-is) | by hand |
| `data/ibd.json` | all IBD markers + current status | daily workflow (computed markers regenerated, published ones merged in) |

## Daily refresh

`.github/workflows/refresh-data.yml` runs at **22:30 UTC Mon-Fri** (about 6:30 AM SGT, after the US close) and on demand (Actions tab > Refresh data > Run workflow, or `gh workflow run refresh-data.yml`). It runs `scripts/update_data.py`, which pulls QQQ, ^IXIC and ^GSPC from Yahoo Finance via yfinance, rewrites `data/prices.json`, recomputes every event's move stats (so 5d/21d fill in as days pass) and the computed IBD markers/status, then commits only if something changed. GitHub Pages redeploys from `main` on every push.

The refresh refuses to write if Yahoo returns a stale or truncated series: QQQ must keep every stored trading day and must not move `last_close_date` backwards, and ^IXIC / ^GSPC must not end before the stored IBD date or disagree with QQQ's latest session. A stale fetch exits non-zero so the scheduled workflow fails visibly and leaves `data/prices.json`, `data/events.json`, and `data/ibd.json` unchanged; the next successful run can catch up. In-place revisions of an already-saved bar (for example a partial session later replaced by the settled close) are still allowed.

Note: GitHub pauses scheduled workflows after 60 days without repository activity; the daily data commits keep it active.

## Adding / removing events

```bash
git pull
python3 scripts/add_event.py --date 2026-12-09 --label "FOMC hike" --category "Fed/Macro" \
  --writeup "Two or three sentences on what happened and why it matters." --source https://example.com/article
git add data/events.json && git commit -m "event: FOMC hike" && git push

python3 scripts/add_event.py --remove --date 2026-12-09 --label "FOMC hike"   # --label optional: removes all that day
python3 scripts/add_event.py --list --last 10
```

Categories: `Fed/Macro`, `Crisis`, `AI/Tech`, `Policy/Geopolitics`, `Market turning point`. Adding dedupes by date+label. The date must be a QQQ trading day already in `data/prices.json` (so an event for today appears after the evening refresh, or run the workflow first). The script needs only Python 3 (no packages).

## Run locally

```bash
python3 -m http.server 8000   # then open http://localhost:8000
pip install -r requirements.txt && python scripts/update_data.py   # manual refresh
python -m unittest discover -s tests -v                           # refresh guards
```

Write-ups were researched by an AI assistant; most 2025-2026 facts come from search summaries, so verify before relying on them. Not investment advice.
