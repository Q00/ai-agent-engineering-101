// Shop journal: the wallet path between purchases and sales, drawn from the snapshot's `journal` field.
(() => {
  'use strict';
  const $ = id => document.getElementById(id);
  const NS = 'http://www.w3.org/2000/svg';
  const el = (tag, cls, text) => { const n = document.createElement(tag); if (cls) n.className = cls; if (text !== undefined) n.textContent = String(text); return n; };
  const svg = (tag, attrs, text) => { const n = document.createElementNS(NS, tag); for (const [k, v] of Object.entries(attrs)) n.setAttribute(k, v); if (text !== undefined) n.textContent = text; return n; };
  const money = n => Math.round(n).toLocaleString('ko-KR');
  const signed = n => (n > 0 ? '+' : n < 0 ? '−' : '') + money(Math.abs(n));
  const man = n => (Math.round(n / 1000) / 10).toLocaleString('ko-KR') + '만';
  const clock = t => new Date(t * 1000).toLocaleTimeString('ko-KR', {hour: '2-digit', minute: '2-digit', hour12: false});
  const day = t => new Date(t * 1000).toLocaleDateString('ko-KR', {month: 'numeric', day: 'numeric'});
  const BUY = '#b4502b', SELL = '#2a7fc0', SURFACE = '#fffaf2';

  // Everything the chart needs, as plain numbers. Exported for tests.
  function series(journal, now, range) {
    const all = journal.events, start = range === 'day' ? new Date(now * 1000).setHours(0, 0, 0, 0) / 1000 : (all.length ? all[0].at : now) - 1;
    const events = all.filter(e => e.at >= start && e.at <= now);
    const before = all.filter(e => e.at < start).slice(-1)[0];
    const opening = before ? before.balance : events.length ? events[0].balance - events[0].amount + (events[0].fees || 0) : journal.balance;
    const sum = kind => events.filter(e => e.kind === kind).reduce((total, e) => total + Math.abs(e.amount), 0);
    return {start, end: now, opening, closing: journal.balance, events,
      buys: events.filter(e => e.kind === 'buy').length, sells: events.filter(e => e.kind === 'sell').length,
      bought: sum('buy'), sold: sum('sell'), change: journal.balance - opening};
  }
  function ticks(low, high, count) {
    const raw = (high - low) / count, power = Math.pow(10, Math.floor(Math.log10(raw))), step = [1, 2, 5, 10].map(m => m * power).find(s => s >= raw);
    const out = []; for (let v = Math.ceil(low / step) * step; v <= high; v += step) out.push(v); return out;
  }

  let range = 'day', last = null, lastNow = 0, focus = -1;
  function tiles(view) {
    const rows = [['매입', view.buys + '건', view.buys ? money(view.bought) + ' 크레딧 지출' : '아직 없음'],
      ['판매', view.sells + '건', view.sells ? money(view.sold) + ' 크레딧 입금' : '아직 없음'],
      ['지갑 변화', signed(view.change), '재고로 들고 있는 물건 값은 빼고 계산']];
    $('journal-tiles').replaceChildren(...rows.map(([name, value, note]) => { const n = el('div'); n.append(el('dt', '', name), el('dd', '', value), el('small', '', note)); return n; }));
  }
  function table(view) {
    const body = el('table'), head = el('tr'); for (const h of ['시각', '구분', '상품', '금액', '지갑']) head.append(el('th', '', h));
    body.append(head);
    for (const e of view.events.slice(-40).reverse()) {
      const row = el('tr');
      for (const cell of [day(e.at) + ' ' + clock(e.at), e.kind === 'buy' ? '매입' : '판매', e.name, signed(e.amount - (e.fees || 0)), money(e.balance)]) row.append(el('td', '', cell));
      body.append(row);
    }
    $('journal-table').replaceChildren(view.events.length ? body : el('p', 'empty', '이 기간에는 거래가 없습니다.'));
  }
  function chart(view) {
    const box = $('journal-chart'), W = Math.max(300, box.clientWidth || 640), H = 230, m = {l: 50, r: 84, t: 14, b: 26};
    const x = t => m.l + (t - view.start) / Math.max(1, view.end - view.start) * (W - m.l - m.r);
    const values = [view.opening, view.closing, ...view.events.map(e => e.balance)];
    let low = Math.min(...values), high = Math.max(...values); const pad = Math.max(1500, (high - low) * .12); low -= pad; high += pad;
    const y = v => m.t + (high - v) / (high - low) * (H - m.t - m.b);
    const root = svg('svg', {viewBox: `0 0 ${W} ${H}`, width: W, height: H, 'aria-hidden': 'true'});
    for (const v of ticks(low, high, 3)) root.append(svg('line', {x1: m.l, x2: W - m.r, y1: y(v), y2: y(v), class: 'grid'}), svg('text', {x: m.l - 8, y: y(v) + 4, class: 'axis', 'text-anchor': 'end'}, man(v)));
    const hours = (view.end - view.start) / 3600, step = hours <= 30 ? Math.max(1, Math.ceil(hours / 6)) * 3600 : Math.ceil(hours / 24 / 6) * 86400;
    const first = hours <= 30 ? Math.ceil(view.start / step) * step : new Date(view.start * 1000).setHours(24, 0, 0, 0) / 1000;
    for (let t = first; t < view.end; t += step) if (x(t) > m.l + 14 && x(t) < W - m.r - 14) root.append(svg('text', {x: x(t), y: H - 7, class: 'axis', 'text-anchor': 'middle'}, hours <= 30 ? clock(t) : day(t)));
    let path = `M${x(view.start)} ${y(view.opening)}`, level = view.opening;
    for (const e of view.events) { path += `H${x(e.at)}V${y(e.balance)}`; level = e.balance; }
    path += `H${x(view.end)}`;
    root.append(svg('path', {d: path, class: 'wallet-line'}));
    const cross = svg('line', {y1: m.t, y2: H - m.b, class: 'cross', visibility: 'hidden'}); root.append(cross);
    const marks = view.events.map(e => {
      const cx = x(e.at), cy = y(e.balance);
      const mark = e.kind === 'sell' ? svg('circle', {cx, cy, r: 5, fill: SELL, stroke: SURFACE, 'stroke-width': 2})
        : svg('rect', {x: cx - 4.5, y: cy - 4.5, width: 9, height: 9, rx: 1.5, fill: BUY, stroke: SURFACE, 'stroke-width': 2, transform: `rotate(45 ${cx} ${cy})`});
      root.append(mark); return {e, cx, cy, mark};
    });
    root.append(svg('circle', {cx: x(view.end), cy: y(level), r: 3.5, class: 'now-dot'}), svg('text', {x: x(view.end) + 9, y: y(level) + 4, class: 'now-label'}, money(view.closing)));
    const tip = el('div', 'chart-tip'); tip.hidden = true;
    const show = index => {
      focus = index; const hit = marks[index];
      marks.forEach(k => k.mark.classList.toggle('lift', k === hit));
      if (!hit) { tip.hidden = true; cross.setAttribute('visibility', 'hidden'); return; }
      cross.setAttribute('x1', hit.cx); cross.setAttribute('x2', hit.cx); cross.setAttribute('visibility', 'visible');
      const key = el('i', 'key ' + (hit.e.kind === 'buy' ? 'key-buy' : 'key-sell')), head = el('strong', '', signed(hit.e.amount - (hit.e.fees || 0)) + ' 크레딧'), kind = el('span', '', hit.e.kind === 'buy' ? '매입 · ' + hit.e.name : '판매 · ' + hit.e.name);
      kind.prepend(key);
      tip.replaceChildren(head, kind, el('small', '', `${day(hit.e.at)} ${clock(hit.e.at)} · 지갑 ${money(hit.e.balance)}`));
      tip.hidden = false; tip.style.left = Math.min(W - 190, Math.max(4, hit.cx + 12)) + 'px'; tip.style.top = Math.max(0, hit.cy - 70) + 'px';
    };
    const nearest = px => marks.reduce((best, k, i) => best < 0 || Math.abs(k.cx - px) < Math.abs(marks[best].cx - px) ? i : best, -1);
    box.onpointermove = e => show(nearest(e.clientX - box.getBoundingClientRect().left));
    box.onpointerleave = () => show(-1);
    box.onkeydown = e => { if (!marks.length || !['ArrowLeft', 'ArrowRight', 'Escape'].includes(e.key)) return; e.preventDefault(); show(e.key === 'Escape' ? -1 : Math.max(0, Math.min(marks.length - 1, (focus < 0 ? marks.length : focus) + (e.key === 'ArrowLeft' ? -1 : 1)))); };
    box.onblur = () => show(-1);
    box.replaceChildren(root, tip);
    if (!view.events.length) box.append(el('p', 'chart-empty', range === 'day' ? '오늘은 아직 거래가 없습니다.' : '아직 거래가 없습니다.'));
  }
  function render() {
    if (!last) return;
    const view = series(last, lastNow, range);
    tiles(view); table(view); chart(view);
    const other = last.other_credits;
    $('journal-note').textContent = `지원금 ${money(last.capital)}에서 지금 ${money(last.balance)}까지. 매입 견적 금액과 판매 정산액은 실제 값이고, 가스비 등 그 밖의 지출 ${money(other)} 크레딧은 매입 건에 고르게 나눠 그렸습니다.`;
  }
  let seen = '';
  function draw(d) {
    if (!$('journal-chart') || !d || !d.journal || !Array.isArray(d.journal.events)) return;   // Keep the last good journal.
    const now = JSON.stringify([d.journal.events.length, d.journal.balance, Math.floor(d.at / 300)]);
    last = d.journal; lastNow = d.at;
    if (now !== seen) { seen = now; render(); }
  }
  if (typeof document.querySelectorAll === 'function') {
    document.querySelectorAll('[data-range]').forEach(button => button.addEventListener('click', () => {
      range = button.dataset.range; focus = -1;
      document.querySelectorAll('[data-range]').forEach(b => b.setAttribute('aria-pressed', String(b === button)));
      render();
    }));
    let timer = 0; window.addEventListener('resize', () => { clearTimeout(timer); timer = setTimeout(render, 150); });
    // The chart measures its own width, so draw again when its tab becomes visible.
    document.querySelectorAll('[data-tab]').forEach(b => b.addEventListener('click', () => setTimeout(render, 0)));
  }
  window.ShopJournal = {draw, series, ticks};
})();
