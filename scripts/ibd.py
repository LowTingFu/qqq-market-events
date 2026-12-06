"""IBD-style market status, computed from Nasdaq Composite / S&P 500 closes and volumes.

Rules (a simplified reading of IBD's public rules):
  * Distribution day: Nasdaq down >= 0.2% on higher volume than the prior day.
  * Under pressure: >= 5 distribution days within the last 25 sessions of an uptrend.
  * Correction: Nasdaq closes >= 8% below its high, or undercuts the low of the
    last rally attempt.
  * Follow-through day (FTD): day 4+ of a rally attempt, Nasdaq or S&P 500 up >= 1.2%
    on higher volume, closing above the attempt's low -> confirmed uptrend.
IBD-published calls live in data/ibd_published.json and are kept as-is; a computed
marker with the same date and type is replaced by the published one.
"""
STATE = {"corr": "Market in correction", "ftd": "Confirmed uptrend", "press": "Uptrend under pressure"}
NAME = {"corr": "Correction", "ftd": "FTD", "press": "Under pressure"}
TYPE_OF_LABEL = {v: k for k, v in NAME.items()}
# Computed markers dropped because IBD published a different date for the same turn.
SKIP_COMPUTED = {("2020-04-02", "ftd")}
# Extra note/source attached to a computed marker.
ANNOTATE = {
    ("2026-03-20", "corr"): (
        ' A secondary source says IBD had "Market in Correction" by late March 2026; its exact start date was not found.',
        "https://www.parkwoodcapitalllc.com/blog-sp-1111434780/2033-market-in-correction-what-to-do-now",
    )
}
CORR = 8.0
START = "2020-01-02"


def compute(dates, c, v, sc, sv):
    """dates: ISO strings (Nasdaq trading days); c,v: Nasdaq close/volume; sc,sv: S&P close/volume
    aligned to the same dates. Returns (raw_markers, final_state_dict)."""
    n = len(c)
    r = [0.0] + [(c[i] / c[i - 1] - 1) * 100 for i in range(1, n)]
    sr = [0.0] + [(sc[i] / sc[i - 1] - 1) * 100 for i in range(1, n)]
    dd = [(r[i] <= -0.2 and v[i] > v[i - 1]) if i > 0 else False for i in range(n)]
    start = dates.index(START)
    state, H, L, FL, cnt, pressure, upstart = "up", max(c[: start + 1]), None, None, 0, False, 0
    out = []

    def add(i, typ, note):
        out.append(dict(date=dates[i], type=typ, note=note, ixic_close=round(c[i], 2), ixic_chg=round(r[i], 2)))

    for i in range(1, n):
        if state == "up":
            H = max(H, c[i])
            n25 = sum(dd[max(upstart, i - 24): i + 1])
            if i < start:
                continue
            undercut = FL is not None and c[i] < FL
            if (H - c[i]) / H * 100 >= CORR or undercut:
                why = "undercut the rally-attempt low" if undercut else f"Nasdaq closed {((H - c[i]) / H * 100):.1f}% below its high"
                state, L, cnt, pressure, FL = "corr", c[i], 0, False, None
                add(i, "corr", why)
                continue
            if n25 >= 5 and not pressure:
                pressure = True
                add(i, "press", f"{n25} Nasdaq distribution days in the last {min(25, i - upstart + 1)} sessions")
        else:
            if c[i] < L:
                L, cnt = c[i], 0
            elif c[i] > c[i - 1] or cnt > 0:
                cnt += 1
            nas = r[i] >= 1.2 and v[i] > v[i - 1]
            spx = sr[i] >= 1.2 and sv[i] > sv[i - 1]
            if cnt >= 4 and (nas or spx) and c[i] > L:
                who = "Nasdaq" if nas else "S&P 500"
                state, H, FL, pressure, upstart = "up", c[i], L, False, i + 1
                if i >= start:
                    add(i, "ftd", f"Day {cnt} of rally attempt: {who} up {(r[i] if nas else sr[i]):.1f}% on higher volume")
    return out, dict(dd=dd, r=r, n=n)


def build(dates, c, v, sc, sv, published):
    """Merge computed + published markers, derive the current status. Returns data/ibd.json dict."""
    raw, aux = compute(dates, c, v, sc, sv)
    px = dict(zip(dates, c))
    chg = dict(zip(dates, aux["r"]))
    pub_keys = {(p["date"], p["type"]) for p in published}
    markers = []
    for o in raw:
        key = (o["date"], o["type"])
        if key in SKIP_COMPUTED or key in pub_keys:
            continue
        w = o["note"][0].upper() + o["note"][1:] + "."
        src = None
        if key in ANNOTATE:
            w += ANNOTATE[key][0]
            src = ANNOTATE[key][1]
        w = w.rstrip(".") + " (computed)."
        markers.append(dict(date=o["date"], label=NAME[o["type"]], status=STATE[o["type"]], origin="computed",
                            writeup=w, source=src))
    for p in published:
        markers.append(dict(date=p["date"], label=NAME[p["type"]], status=STATE[p["type"]], origin="IBD published",
                            writeup=p["writeup"], source=p["source"]))
    for m in markers:
        m["ixic_close"] = round(px[m["date"]], 2)
        m["ixic_chg"] = round(chg[m["date"]], 2)
    # computed first on ties so the published call is the last word for that day
    markers.sort(key=lambda m: (m["date"], m["origin"] == "IBD published"))

    last = markers[-1]
    cur = dict(status=last["status"], since=last["date"], origin=last["origin"], label=last["label"],
               ixic_close=round(c[-1], 2), ixic_date=dates[-1], dist_days=None, dist_dates=[])
    if last["status"] != "Market in correction":
        # distribution days since the last follow-through day, within the last 25 sessions
        ftds = [m["date"] for m in markers if m["label"] == "FTD"]
        up_i = dates.index(ftds[-1]) + 1 if ftds else 0
        win = range(max(up_i, len(c) - 25), len(c))
        cur["dist_dates"] = [dates[j] for j in win if aux["dd"][j]]
        cur["dist_days"] = len(cur["dist_dates"])
    return dict(current=cur, markers=markers)
