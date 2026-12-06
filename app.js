/* QQQ: how we got here. Vanilla JS + TradingView Lightweight Charts (vendored). Data: data/*.json */
(() => {
'use strict';
const CATS = {
  'Fed/Macro': '#4da3ff',
  'Crisis': '#ff4d6d',
  'AI/Tech': '#b57bff',
  'Policy/Geopolitics': '#ff9f43',
  'Market turning point': '#f5e960',
};
const CAT_PRIORITY = {'Market turning point': 0, 'Crisis': 1, 'AI/Tech': 2, 'Fed/Macro': 3, 'Policy/Geopolitics': 4};
const IBD_COLOR = {'Confirmed uptrend': '#2fbf8f', 'Uptrend under pressure': '#f0b429', 'Market in correction': '#ef5350'};
const RIBBON = 10;           // ibd ribbon height (px)
const $ = (s) => document.querySelector(s);
const esc = (s) => String(s ?? '').replace(/[&<>"']/g, (c) => ({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
const fmtDate = (d, long) => new Date(d + 'T00:00:00Z').toLocaleDateString('en-US', {timeZone: 'UTC', year: 'numeric', month: 'short', day: 'numeric', ...(long ? {weekday: 'short'} : {})});
const pct = (v) => v == null ? '<b class="na">n/a</b>' : `<b class="${v >= 0 ? 'pos' : 'neg'}">${v >= 0 ? '+' : ''}${v.toFixed(2)}%</b>`;
const money = (v) => v == null ? 'n/a' : v.toLocaleString('en-US', {minimumFractionDigits: 2, maximumFractionDigits: 2});
const host = (u) => { try { return new URL(u).hostname.replace(/^www\./, ''); } catch { return 'source'; } };
const bust = Date.now();
const getJSON = (f) => fetch(`data/${f}?v=${bust}`).then((r) => { if (!r.ok) throw new Error(f + ' ' + r.status); return r.json(); });

Promise.all([getJSON('prices.json'), getJSON('events.json'), getJSON('ibd.json')]).then(init).catch((e) => {
  $('#loading').textContent = 'Could not load data: ' + e.message;
});

function init([prices, events, ibd]) {
  $('#loading').remove();
  const rows = prices.rows;
  const candles = rows.map((r) => ({time: r[0], open: r[1], high: r[2], low: r[3], close: r[4]}));
  const closeBy = Object.fromEntries(rows.map((r) => [r[0], r[4]]));
  const first = rows[0][0], last = rows[rows.length - 1];

  // ---------- header ----------
  const prev = rows[rows.length - 2];
  const dchg = (last[4] / prev[4] - 1) * 100;
  const upd = new Date(prices.updated_utc);
  const updTxt = upd.toLocaleString('en-US', {month: 'short', day: 'numeric', hour: 'numeric', minute: '2-digit', timeZoneName: 'short'});
  $('#quote').innerHTML = `<span class="px">$${money(last[4])}</span><span class="ch ${dchg >= 0 ? 'pos' : 'neg'}">${dchg >= 0 ? '+' : ''}${dchg.toFixed(2)}%</span>` +
    `<span class="upd">Last updated: ${fmtDate(last[0], true)} close · refreshed ${esc(updTxt)}</span>`;
  const cur = ibd.current;
  const sinceTxt = fmtDate(cur.since);
  const dist = cur.dist_days == null ? '' : `<span class="m">·</span><span>${cur.dist_days} distribution day${cur.dist_days === 1 ? '' : 's'} in the last 25 sessions</span>`;
  $('#status').innerHTML = `<span class="pill" style="color:${IBD_COLOR[cur.status]}"><span class="dot"></span><b>IBD market status: ${esc(cur.status)}</b>` +
    `<span class="m" style="color:var(--muted)">since ${sinceTxt} (${cur.origin === 'IBD published' ? 'IBD published' : 'computed'})</span>` +
    `<span style="color:var(--text);display:contents">${dist}</span></span>`;

  // ---------- chart ----------
  const chartEl = $('#chart'), overlay = $('#overlay'), card = $('#card');
  const chart = LightweightCharts.createChart(chartEl, {
    autoSize: true,
    layout: {background: {color: '#0b0f14'}, textColor: '#8b98a8', fontSize: 12},
    grid: {vertLines: {color: '#141c26'}, horzLines: {color: '#141c26'}},
    rightPriceScale: {borderColor: '#222c38', scaleMargins: {top: 0.06, bottom: 0.2}},
    timeScale: {borderColor: '#222c38', rightOffset: 4, minBarSpacing: 0.08, fixLeftEdge: true},
    crosshair: {mode: 0, vertLine: {color: '#3a4a5e', labelBackgroundColor: '#1d2a3a'}, horzLine: {color: '#3a4a5e', labelBackgroundColor: '#1d2a3a'}},
    handleScale: {axisPressedMouseMove: true}, handleScroll: {vertTouchDrag: false},
  });
  const cs = chart.addCandlestickSeries({upColor: '#2a9d78', downColor: '#d9534f', borderVisible: false, wickUpColor: '#2a9d78', wickDownColor: '#d9534f', priceLineColor: '#4da3ff'});
  cs.setData(candles);
  const ls = chart.addLineSeries({color: '#4da3ff', lineWidth: 2, visible: false, priceLineVisible: false, lastValueVisible: false, crosshairMarkerVisible: false});
  ls.setData(rows.map((r) => ({time: r[0], value: r[4]})));
  const vs = chart.addHistogramSeries({priceFormat: {type: 'volume'}, priceScaleId: '', lastValueVisible: false, priceLineVisible: false});
  vs.setData(rows.map((r, i) => ({time: r[0], value: r[5], color: r[4] >= (i ? rows[i - 1][4] : r[1]) ? 'rgba(42,157,120,.35)' : 'rgba(217,83,79,.35)'})));

  const state = {type: 'candle', log: false, vol: true, ibd: true, off: new Set(), pinned: null};

  const timeH = () => (typeof chart.timeScale().height === 'function' ? chart.timeScale().height() : 28);
  function margins() {
    const h = Math.max(200, chartEl.clientHeight - timeH());
    const rb = state.ibd ? (RIBBON + 16) / h : 0.02;
    chart.priceScale('right').applyOptions({scaleMargins: {top: 0.07, bottom: (state.vol ? 0.15 : 0.04) + rb}});
    vs.priceScale().applyOptions({scaleMargins: {top: 0.88 - rb, bottom: rb}});
  }
  vs.applyOptions({visible: true});
  margins();

  // ---------- overlay elements ----------
  const evs = events.map((e) => {
    const el = document.createElement('div');
    el.className = 'ev'; el.style.setProperty('--c', CATS[e.category] || '#ccc');
    el.setAttribute('role', 'button'); el.setAttribute('aria-label', `${e.label}, ${e.date}`);
    const lb = document.createElement('div');
    lb.className = 'evl'; lb.textContent = e.label; lb.style.setProperty('--c', CATS[e.category] || '#ccc');
    overlay.append(lb, el);
    return {e, el, lb, x: 0, y: 0, vis: false, w: 0};
  });
  const ribs = [];       // status ribbon segments
  const sortedM = ibd.markers.slice().sort((a, b) => a.date.localeCompare(b.date));
  const segs = [];
  { let st = 'Confirmed uptrend', from = first;   // the market started 2020 in an uptrend
    sortedM.forEach((m) => { if (m.date > from) segs.push({from, to: m.date, st}); st = m.status; from = m.date; });
    segs.push({from, to: last[0], st}); }
  segs.forEach((s) => { const d = document.createElement('div'); d.className = 'rib'; d.style.background = IBD_COLOR[s.st]; d.style.opacity = '.75'; d.title = s.st; overlay.append(d); ribs.push({s, el: d}); });
  const marks = sortedM.map((m) => {
    const el = document.createElement('div');
    const dn = m.label !== 'FTD';
    el.className = `ibdm ${dn ? 'dn' : 'up'} ${m.origin === 'IBD published' ? 'pub' : 'comp'}`;
    el.style.setProperty('--c', IBD_COLOR[m.status]);
    el.setAttribute('role', 'button'); el.setAttribute('aria-label', `IBD ${m.label}, ${m.date}`);
    overlay.append(el);
    return {m, el, x: 0};
  });

  // legend / filters
  const counts = {}; events.forEach((e) => counts[e.category] = (counts[e.category] || 0) + 1);
  const legend = $('#legend');
  Object.keys(CATS).forEach((c) => {
    const b = document.createElement('button'); b.className = 'chip cat'; b.style.setProperty('--c', CATS[c]);
    b.innerHTML = `<span class="sw"></span>${esc(c)} <span class="n">${counts[c] || 0}</span>`;
    b.setAttribute('aria-pressed', 'true');
    b.onclick = () => { state.off.has(c) ? state.off.delete(c) : state.off.add(c); b.classList.toggle('off', state.off.has(c)); b.setAttribute('aria-pressed', !state.off.has(c)); hideCard(true); layout(true); };
    legend.append(b);
  });
  const key = document.createElement('span'); key.className = 'chip ibdkey';
  key.innerHTML = Object.entries(IBD_COLOR).map(([k, c]) => `<i style="background:${c}"></i>${esc(k.replace('Market in c', 'C').replace('Uptrend under', 'Under'))}`).join(' ') + ' <span style="margin-left:4px">▲ FTD ▼ warning (bright = IBD published)</span>';
  legend.append(key);

  // ---------- layout ----------
  const meas = document.createElement('canvas').getContext('2d');
  meas.font = '11px system-ui, sans-serif';
  const textW = (t) => meas.measureText(t).width + 8;
  const shorten = (l) => { const w = l.split(/\s+/); let s = w.slice(0, 2).join(' '); if (s.length > 12) s = s.slice(0, 11) + '…'; return s; };
  let W = 0, H = 0, lastSig = '';

  function layout(force) {
    const ts = chart.timeScale();
    const pw = chart.priceScale('right').width();
    W = chartEl.clientWidth - pw; H = chartEl.clientHeight - timeH();
    const r = ts.getVisibleLogicalRange();
    const sig = [W, H, r && r.from.toFixed(2), r && r.to.toFixed(2), cs.priceToCoordinate(300), cs.priceToCoordinate(700), state.ibd, state.vol, state.log, state.type].join('|');
    if (!force && sig === lastSig) return;
    lastSig = sig;
    Object.assign(overlay.style, {left: chartEl.offsetLeft + 1 + 'px', top: chartEl.offsetTop + 1 + 'px', width: W + 'px', height: H + 'px'});
    // dots
    const placed = [];
    const items = [];
    evs.forEach((o) => {
      const x = ts.timeToCoordinate(o.e.date), y = cs.priceToCoordinate(closeBy[o.e.date] ?? o.e.close);
      o.x = x; o.y = y;
      o.vis = !state.off.has(o.e.category) && x != null && y != null && x > -6 && x < W + 6;
      o.el.style.display = o.vis ? '' : 'none';
      if (o.vis) { o.el.style.left = x + 'px'; o.el.style.top = y + 'px'; placed.push([x - 8, y - 8, x + 8, y + 8]); items.push(o); }
      else o.lb.style.display = 'none';
    });
    // labels by priority; full text, then shortened, else hidden
    items.sort((a, b) => (CAT_PRIORITY[a.e.category] - CAT_PRIORITY[b.e.category]) || (Math.abs(b.e.chg_1d || 0) - Math.abs(a.e.chg_1d || 0)));
    const hit = (b) => b[0] < 0 || b[2] > W || b[1] < 0 || b[3] > H - (state.ibd ? RIBBON + 4 : 0) || placed.some((p) => b[0] < p[2] && b[2] > p[0] && b[1] < p[3] && b[3] > p[1]);
    items.forEach((o) => {
      const tries = [o.e.label, shorten(o.e.label)];
      let done = false;
      for (const t of (tries[0] === tries[1] ? [tries[0]] : tries)) {
        const w = textW(t), h = 15;
        const cands = [
          [o.x - w / 2, o.y - 10 - h], [o.x - w / 2, o.y + 10],
          [o.x + 9, o.y - 8 - h / 2 + 0], [o.x - 9 - w, o.y - h / 2],
          [o.x + 6, o.y - 10 - h], [o.x - 6 - w, o.y - 10 - h],
          [o.x + 6, o.y + 10], [o.x - 6 - w, o.y + 10],
        ];
        for (const [lx, ly] of cands) {
          const b = [lx, ly, lx + w, ly + h];
          if (hit(b)) continue;
          o.lb.textContent = t; o.lb.style.display = ''; o.lb.style.left = lx + 'px'; o.lb.style.top = ly + 'px';
          placed.push(b); done = true; break;
        }
        if (done) break;
      }
      if (!done) o.lb.style.display = 'none';
      o.lb.dataset.placed = done ? '1' : '';
    });
    // ibd layer
    ribs.forEach(({s, el}) => {
      if (!state.ibd) { el.style.display = 'none'; return; }
      let x1 = ts.timeToCoordinate(s.from), x2 = ts.timeToCoordinate(s.to);
      if (x1 == null || x2 == null) { el.style.display = 'none'; return; }
      x1 = Math.max(0, x1); x2 = Math.min(W, x2);
      if (x2 <= x1) { el.style.display = 'none'; return; }
      Object.assign(el.style, {display: '', left: x1 + 'px', width: Math.max(1, x2 - x1) + 'px', top: H - RIBBON - 2 + 'px'});
    });
    marks.forEach((o) => {
      const x = ts.timeToCoordinate(o.m.date);
      const ok = state.ibd && x != null && x > -6 && x < W + 6;
      o.el.style.display = ok ? '' : 'none';
      if (ok) { o.x = x; o.el.style.left = x + 'px'; o.el.style.top = (o.m.label === 'FTD' ? H - RIBBON - 14 : H - RIBBON - 14 + 0) + 'px'; }
    });
  }
  const loop = () => { layout(false); requestAnimationFrame(loop); };
  requestAnimationFrame(loop);

  // ---------- cards ----------
  let hideT = 0, protectUntil = 0;
  const catTag = (c) => `<span class="tag" style="--c:${CATS[c]}">${esc(c)}</span>`;
  function eventCard(e) {
    return `<div class="hd">${catTag(e.category)}<span>${fmtDate(e.date, true)}</span></div><h3>${esc(e.label)}</h3><p>${esc(e.writeup)}</p>` +
      `<div class="stats"><div><small>QQQ close</small><b>${e.close == null ? 'n/a' : '$' + money(e.close)}</b></div><div><small>1 day</small>${pct(e.chg_1d)}</div><div><small>5 days</small>${pct(e.chg_5d)}</div><div><small>21 days</small>${pct(e.chg_21d)}</div></div>` +
      (e.source ? `<div class="src">Source: <a href="${esc(e.source)}" target="_blank" rel="noopener noreferrer">${esc(host(e.source))} ↗</a></div>` : '');
  }
  function ibdCard(m) {
    const c = IBD_COLOR[m.status], pub = m.origin === 'IBD published';
    return `<div class="hd"><span class="tag" style="--c:${c}">${esc(m.status)}</span><span class="tag" style="--c:${pub ? '#ffffff' : '#8b98a8'}">${pub ? 'IBD published' : 'Computed'}</span><span>${fmtDate(m.date, true)}</span></div>` +
      `<h3>IBD: ${esc(m.label === 'FTD' ? 'Follow-through day' : m.label)}</h3><p>${esc(m.writeup)}</p>` +
      `<div class="stats"><div><small>Nasdaq close</small><b>${money(m.ixic_close)}</b></div><div><small>Nasdaq day</small>${pct(m.ixic_chg)}</div></div>` +
      (m.source ? `<div class="src">Source: <a href="${esc(m.source)}" target="_blank" rel="noopener noreferrer">${esc(host(m.source))} ↗</a></div>` : '<div class="src na">Computed from Nasdaq data using IBD-style rules; not an IBD call.</div>');
  }
  function showCard(html, el, pin) {
    clearTimeout(hideT);
    card.innerHTML = html + '<button class="x" aria-label="Close">×</button>';
    card.classList.toggle('pinned', !!pin);
    card.hidden = false;
    card.querySelector('.x').onclick = () => hideCard(true);
    const r = el.getBoundingClientRect(), cw = card.offsetWidth, ch = card.offsetHeight;
    let left = r.right + 12; if (left + cw > innerWidth - 8) left = r.left - cw - 12; if (left < 8) left = Math.max(8, Math.min(innerWidth - cw - 8, r.left - cw / 2));
    let top = r.top + r.height / 2 - ch / 2; top = Math.max(8, Math.min(innerHeight - ch - 8, top));
    card.style.left = left + 'px'; card.style.top = top + 'px';
  }
  function hideCard(force) {
    clearTimeout(hideT);
    const go = () => { card.hidden = true; card.classList.remove('pinned'); state.pinned = null; document.querySelectorAll('.active').forEach((n) => n.classList.remove('active')); evs.forEach((o) => o.lb.classList.remove('hot')); };
    force ? go() : (hideT = setTimeout(() => { if (!state.pinned) go(); }, 220));
  }
  card.addEventListener('pointerenter', () => clearTimeout(hideT));
  card.addEventListener('pointerleave', () => { if (!state.pinned) hideCard(false); });
  document.addEventListener('pointerdown', (ev) => { if (!card.contains(ev.target) && !ev.target.closest('.ev,.ibdm,.recent')) hideCard(true); });
  document.addEventListener('keydown', (ev) => { if (ev.key === 'Escape') hideCard(true); });
  chart.timeScale().subscribeVisibleLogicalRangeChange(() => { if (performance.now() > protectUntil) hideCard(true); });

  function bind(el, html, hot) {
    el.addEventListener('pointerenter', (ev) => { if (ev.pointerType === 'touch' || state.pinned) return; el.classList.add('active'); hot && hot.classList.add('hot'); showCard(html(), el, false); });
    el.addEventListener('pointerleave', (ev) => { if (ev.pointerType === 'touch' || state.pinned === el) return; el.classList.remove('active'); hot && hot.classList.remove('hot'); hideCard(false); });
    el.addEventListener('click', (ev) => {
      ev.stopPropagation();
      if (state.pinned === el) { hideCard(true); return; }
      hideCard(true); state.pinned = el; el.classList.add('active'); hot && hot.classList.add('hot'); showCard(html(), el, true);
    });
  }
  evs.forEach((o) => bind(o.el, () => eventCard(o.e), o.lb));
  marks.forEach((o) => bind(o.el, () => ibdCard(o.m), null));

  // ---------- controls ----------
  const seg = (id, fn) => { const box = $(id); box.addEventListener('click', (ev) => { const b = ev.target.closest('button'); if (!b) return; box.querySelectorAll('button').forEach((x) => x.classList.toggle('on', x === b)); fn(b.dataset.v); }); };
  seg('#seg-type', (v) => { state.type = v; cs.applyOptions({visible: v === 'candle'}); ls.applyOptions({visible: v === 'line'}); layout(true); });
  seg('#seg-scale', (v) => { state.log = v === 'log'; chart.priceScale('right').applyOptions({mode: state.log ? 1 : 0}); hideCard(true); layout(true); });
  seg('#seg-range', (v) => { setRange(v); });
  $('#tg-vol').onchange = (e) => { state.vol = e.target.checked; vs.applyOptions({visible: state.vol}); margins(); layout(true); };
  $('#tg-ibd').onchange = (e) => { state.ibd = e.target.checked; margins(); hideCard(true); layout(true); };
  function setRange(v) {
    protectUntil = performance.now() + 500; hideCard(true);
    if (v === 'ALL') { chart.timeScale().fitContent(); return; }
    const d = new Date(last[0] + 'T00:00:00Z');
    d.setUTCMonth(d.getUTCMonth() - ({'3M': 3, '6M': 6, '1Y': 12, '2Y': 24}[v]));
    chart.timeScale().setVisibleRange({from: d.toISOString().slice(0, 10), to: last[0]});
    chart.timeScale().applyOptions({rightOffset: 4});
  }
  window.addEventListener('resize', () => { margins(); layout(true); });

  // latest events list
  const rec = $('#recent');
  events.slice().sort((a, b) => b.date.localeCompare(a.date)).slice(0, 8).forEach((e) => {
    const li = document.createElement('li');
    li.innerHTML = `<button style="--c:${CATS[e.category]}"><span class="sw"></span><span class="d">${fmtDate(e.date)}</span><span>${esc(e.label)}</span></button>`;
    li.firstChild.onclick = () => {
      const o = evs.find((x) => x.e === e);
      state.off.delete(e.category); document.querySelectorAll('.chip.cat').forEach((b) => { if (b.textContent.startsWith(e.category)) b.classList.remove('off'); });
      protectUntil = performance.now() + 800;
      const d = new Date(e.date + 'T00:00:00Z'), a = new Date(d), b = new Date(d);
      a.setUTCMonth(a.getUTCMonth() - 3); b.setUTCMonth(b.getUTCMonth() + 3);
      chart.timeScale().setVisibleRange({from: a.toISOString().slice(0, 10), to: (b.toISOString().slice(0, 10) > last[0] ? last[0] : b.toISOString().slice(0, 10))});
      chartEl.scrollIntoView({behavior: 'smooth', block: 'center'});
      setTimeout(() => { layout(true); hideCard(true); state.pinned = o.el; o.el.classList.add('active'); o.lb.classList.add('hot'); showCard(eventCard(e), o.el, true); }, 450);
    };
    rec.append(li);
  });

  chart.timeScale().fitContent();
  layout(true);
  window.__qqq = {chart, evs, marks, layout, state};   // handy for debugging / screenshots
}
})();
