// Storefront view. It draws only what /api/operations already reports: no trading, no extra requests.
(() => {
  'use strict';
  const $ = id => document.getElementById(id);
  const NS = 'http://www.w3.org/2000/svg';
  const el = (tag, cls, text) => { const n = document.createElement(tag); if (cls) n.className = cls; if (text !== undefined) n.textContent = String(text); return n; };
  const svg = (tag, attrs) => { const n = document.createElementNS(NS, tag); for (const [k, v] of Object.entries(attrs)) n.setAttribute(k, v); return n; };
  const money = n => typeof n === 'number' && Number.isFinite(n) ? Math.round(n).toLocaleString('ko-KR') : null;
  const calm = Boolean(window.matchMedia && matchMedia('(prefers-reduced-motion: reduce)').matches);
  const RING = 2 * Math.PI * 26;

  // Pictures are chosen from the product name; the market sends no images.
  const ART = [[/쌀|현미|잡곡|찹쌀|귀리|보리/, 'i-rice'], [/과자|스틱|칩|쿠키|초콜|젤리|사탕|스낵|비스킷|크래커/, 'i-snack'],
    [/휴지|티슈|화장지|크리넥스|키친타월|물티슈/, 'i-tissue'], [/세제|샴푸|린스|바디|비누|치약|칫솔|유연제|락스|세정|클렌/, 'i-soap'],
    [/우유|생수|음료|주스|커피|두유|콜라|사이다|탄산|식초/, 'i-bottle'], [/김치|된장|고추장|간장|소스|잼|꿀|참기름|식용유|오일|장아찌/, 'i-jar'],
    [/달걀|계란|특란|대란/, 'i-egg'], [/라면|국수|파스타|우동|냉면|면(\s|$)/, 'i-noodle']];
  const art = g => (ART.find(([pattern]) => pattern.test(g.name)) || [0, g.kind === 'food' ? 'i-basket' : 'i-box'])[1];
  function picture(id) {
    const n = svg('svg', {class: 'product-art', viewBox: '0 0 64 64', 'aria-hidden': 'true'});
    n.append(svg('use', {href: '#' + id})); return n;
  }

  function groups(d) {
    const out = new Map();
    for (const u of d.inventory || []) {
      if (!u || typeof u.id !== 'string') continue;
      const key = (u.sku || u.id) + '|' + (u.grade || '?');
      let g = out.get(key);
      if (!g) out.set(key, g = {key, name: u.name || u.sku || '상품', grade: u.grade, kind: u.kind, count: 0, free: 0, price: null, expires: null, supplied: null});
      g.count++; if (u.available === true) g.free++;
      const price = u.pricing && u.pricing.opening_price;
      if (typeof price === 'number' && (g.price === null || price < g.price)) g.price = price;
      if (typeof u.expires_at === 'number' && (g.expires === null || u.expires_at < g.expires)) g.expires = u.expires_at;
      if (typeof u.supplied_at === 'number' && (g.supplied === null || u.supplied_at < g.supplied)) g.supplied = u.supplied_at;
    }
    return [...out.values()];
  }
  const span = seconds => seconds >= 172800 ? Math.floor(seconds / 86400) + '일' : seconds >= 3600 ? Math.floor(seconds / 3600) + '시간' : Math.max(1, Math.floor(seconds / 60)) + '분';
  function life(g, marketNow) {
    if (g.expires !== null && g.supplied !== null && g.expires > g.supplied) {
      const left = g.expires - marketNow, share = Math.max(0, Math.min(1, left / (g.expires - g.supplied)));
      return {share, tone: share < .2 ? 'low' : share < .5 ? 'mid' : 'ok', text: left > 0 ? '소비기한 ' + span(left) + ' 남음' : '소비기한 지남'};
    }
    if (g.supplied !== null && marketNow > g.supplied) return {share: null, text: '입고 ' + span(marketNow - g.supplied) + '째'};
    return {share: null, text: g.kind === 'food' ? '식품' : '생활용품'};
  }

  function ask(g) {
    const box = $('message'), nav = document.querySelector('[data-tab=legacy]');
    if (!box || !nav) return;
    nav.click();
    box.value = `${g.name}${g.grade ? ' ' + g.grade + '등급' : ''} 살게요. 가격과 조건을 알려주세요.`;
    box.focus();
  }
  function card(g, marketNow, fresh, order) {
    const sold = g.free === 0, n = el('button', 'product' + (fresh ? ' arrive' : '') + (sold ? ' held' : ''));
    n.type = 'button'; n.style.setProperty('--order', order);
    const top = el('span', 'product-top'); top.append(picture(art(g)));
    if (g.grade) top.append(el('span', 'grade grade-' + g.grade, g.grade));
    if (g.count > 1) top.append(el('span', 'qty', '×' + g.count));
    const price = el('span', 'product-price', money(g.price) || '가격 문의');
    if (money(g.price)) price.append(el('small', '', '크레딧'));
    const state = life(g, marketNow), meta = el('span', 'product-meta', state.text);
    n.append(top, el('strong', 'product-name', g.name), price, meta);
    if (state.share !== null) { const bar = el('span', 'life life-' + state.tone); const fill = el('i'); fill.style.width = Math.round(state.share * 100) + '%'; bar.append(fill); n.append(bar); }
    n.append(el('span', 'product-cta', sold ? '다른 손님이 결제 중' : '문의하기'));
    n.setAttribute('aria-label', `${g.name}, ${g.grade || '등급 미확인'}등급, ${money(g.price) ? money(g.price) + ' 크레딧' : '가격 문의'}, ${g.count}개. ${sold ? '다른 손님이 결제 중' : '누르면 문의 입력으로 이동'}`);
    if (sold) n.disabled = true; else n.addEventListener('click', () => ask(g));
    return n;
  }

  function countTo(node, value) {
    const known = node.dataset.value !== undefined, from = known ? Number(node.dataset.value) : Math.round(value * .985);
    node.dataset.value = String(value);
    if (calm || from === value) { node.textContent = money(value); return; }
    const started = performance.now();
    const step = now => {
      if (node.dataset.value !== String(value)) return;
      const k = Math.min(1, (now - started) / 800), eased = 1 - Math.pow(1 - k, 3);
      node.textContent = money(from + (value - from) * eased);
      if (k < 1) requestAnimationFrame(step);
    };
    requestAnimationFrame(step);
    if (known) { node.classList.remove('bump'); void node.offsetWidth; node.classList.add('bump'); }
  }

  function toast(kind, title, body) {
    const n = el('div', 'toast toast-' + kind); n.append(el('span', 'toast-mark'), el('strong', '', title));
    if (body) n.append(el('p', '', body));
    $('toasts').append(n);
    setTimeout(() => { n.classList.add('leave'); setTimeout(() => n.remove(), 400); }, 6500);
    while ($('toasts').children.length > 3) $('toasts').firstChild.remove();
  }

  // Supply window clock. The server's own "seconds until" is counted down locally between refreshes.
  let clock = null;
  function tick() {
    if (!clock) return;
    const left = Math.max(0, clock.left - (performance.now() - clock.at) / 1000);
    $('window-clock').textContent = left > 0 ? Math.floor(left / 60) + ':' + String(Math.floor(left % 60)).padStart(2, '0') : '곧';
    const share = Math.min(1, left / clock.span);
    $('ring-value').style.strokeDashoffset = String(RING * (clock.open ? 1 - share : share));
  }
  if ($('ring-value')) setInterval(tick, 1000);
  function supply(timing) {
    const box = document.querySelector('.window-card');
    const open = timing && timing.open === true, left = timing && (open ? timing.seconds_until_close : timing.seconds_until_open);
    if (!timing || typeof timing.open !== 'boolean' || typeof left !== 'number' || left <= 0) {
      clock = null; box.classList.remove('open'); $('window-clock').textContent = '–:–';
      $('window-label').textContent = '도매 일정을 확인하고 있습니다.'; $('ring-value').style.strokeDashoffset = String(RING);
      return open;
    }
    clock = {open, left, span: open ? Math.max(180, left) : Math.max(1200, left), at: performance.now()};
    box.classList.toggle('open', open);
    $('window-label').textContent = open ? '지금 열려 있어요. 재고 담당이 견적을 받는 중입니다.' : '다음 창이 열리면 재고 담당이 빈 자리를 채웁니다.';
    tick(); return open;
  }

  const CREW = [['shop', '판매', '#b4502b'], ['analyst', '전략가', '#5b6fa8'], ['inventory', '재고', '#55784a'], ['marketing', '마케터', '#c9862a'], ['debugger', '매니저', '#7a5a8c']];
  function face(color) {
    const n = svg('svg', {class: 'bot', viewBox: '0 0 64 64', 'aria-hidden': 'true'}); n.style.color = color;
    n.append(svg('path', {d: 'M32 5v9', stroke: 'currentColor', 'stroke-width': '3', 'stroke-linecap': 'round'}),
      svg('circle', {cx: '32', cy: '6', r: '3.5', fill: 'currentColor'}),
      svg('rect', {x: '9', y: '14', width: '46', height: '40', rx: '15', fill: 'currentColor'}),
      svg('rect', {x: '16', y: '22', width: '32', height: '20', rx: '10', fill: '#fff8ec'}),
      svg('circle', {class: 'eye', cx: '25', cy: '32', r: '3.2', fill: '#3a2a21'}),
      svg('circle', {class: 'eye', cx: '39', cy: '32', r: '3.2', fill: '#3a2a21'}),
      svg('path', {d: 'M27 47.5h10', stroke: '#fff8ec', 'stroke-width': '3', 'stroke-linecap': 'round'}));
    return n;
  }
  const ago = seconds => seconds < 60 ? '방금' : seconds < 3600 ? Math.floor(seconds / 60) + '분 전' : Math.floor(seconds / 3600) + '시간 전';
  const clip = (text, size = 54) => { text = String(text || '').replace(/\s+/g, ' ').trim(); return text.length > size ? text.slice(0, size - 1) + '…' : text; };
  const FLOW = [[/purchase/, '도매 결제를 진행했어요'], [/evaluate/, '받은 견적을 평가했어요'], [/quote/, '도매 견적을 받았어요'], [/evidence/, '시장과 재고 기록을 다시 읽었어요']];
  // What each agent last did, from records the snapshot already carries. "busy" means within the last 90 s.
  function doing(role, d, open) {
    const now = d.at, info = (d.roles || []).find(r => r.role === role) || {};
    const recent = at => typeof at === 'number' && now - at < 90;
    if (role === 'shop') {
      const reply = (d.replies || []).filter(r => typeof r.at === 'number').slice(-1)[0];
      if (info.pending > 0) return {busy: true, text: '손님 문의에 답하는 중이에요.'};
      return reply ? {busy: recent(reply.at), text: ago(now - reply.at) + ' 손님에게 답했어요: ' + clip(reply.text, 44)} : {busy: false, text: '손님을 기다리고 있어요.'};
    }
    if (role === 'analyst') {
      const plan = d.plan || {}, count = (plan.targets || []).length;
      if (typeof plan.at !== 'number') return {busy: false, text: '첫 매입 계획을 준비하고 있어요.'};
      return {busy: recent(plan.at), text: `${ago(now - plan.at)} 포럼과 손님 문의를 읽고 매입 후보 ${count}개를 골랐어요.`};
    }
    if (role === 'inventory') {
      if (open) return {busy: true, text: '매입 창이 열려 견적을 받고 있어요.'};
      const last = (d.flow || {}).last || {}, match = FLOW.find(([pattern]) => pattern.test(String(last.tool || '')));
      return match && typeof last.at === 'number' ? {busy: recent(last.at), text: ago(now - last.at) + ' ' + match[1] + '.'} : {busy: false, text: '다음 매입 창을 기다리고 있어요.'};
    }
    if (role === 'marketing') {
      const post = ((d.marketing || {}).posts || []).filter(p => p.status === 'posted' && typeof p.at === 'number').slice(-1)[0];
      return post ? {busy: recent(post.at), text: `${ago(now - post.at)} 포럼에 ${post.thread ? '손님 글의 댓글' : '재고 안내 글'}을 올렸어요.`} : {busy: false, text: '포럼을 살펴보고 있어요.'};
    }
    return {busy: false, text: '매니저 탭에서 부르면 지금 시각 기준으로 점검해 드려요.'};
  }
  let crewSeen = '';
  function crew(d, open) {
    const rows = CREW.map(([role, name, color]) => ({role, name, color, ...doing(role, d, open)}));
    $('crew-count').textContent = rows.filter(r => r.busy).length ? rows.filter(r => r.busy).length + '명 일하는 중' : '대기 중';
    const seen = JSON.stringify(rows); if (seen === crewSeen) return; crewSeen = seen;
    $('crew').replaceChildren(...rows.map(r => {
      const n = el('article', 'mate' + (r.busy ? ' busy' : '')), who = el('div', 'mate-who');
      who.append(face(r.color), el('strong', '', r.name));
      n.append(who, el('p', 'bubble', r.text)); return n;
    }));
  }

  let shelfSeen = '', known = null, sales = null, wasOpen = null;
  function draw(d) {
    if (!d || !$('shelf-grid')) return;
    const timing = d.supply_timing || {}, marketNow = (d.at || Date.now() / 1000) - (timing.local_minus_market_seconds || 0);
    const list = groups(d), units = list.reduce((sum, g) => sum + g.count, 0);
    const batch = d.validation_batch || {}, cap = batch.mode === 'held-skus' && Number.isInteger(batch.max_held_skus) ? batch.max_held_skus : null;
    const keys = new Set(list.map(g => g.key)), first = known === null;
    const seen = JSON.stringify([list.map(g => [g, life(g, marketNow).text]), cap]);
    if (seen !== shelfSeen) {
      shelfSeen = seen;
      if (list.length) $('shelf-grid').replaceChildren(...list.map((g, i) => card(g, marketNow, first || !known.has(g.key), first ? i : 0)));
      else $('shelf-grid').replaceChildren(el('p', 'empty shelf-empty', d.fresh ? '지금은 진열된 상품이 없습니다. 다음 매입 창에서 채울 예정입니다.' : '진열대를 다시 확인하고 있습니다.'));
      const slots = $('shelf-slots'); slots.replaceChildren();
      if (cap !== null && cap > units) {
        const row = el('div', 'slot-row'); for (let i = 0; i < cap - units; i++) row.append(el('span', 'slot'));
        slots.append(row, el('p', 'muted', `빈 자리 ${cap - units}칸 · 손님이 찾는 품목을 다음 매입 창에서 채웁니다.`));
      }
    }
    if (!first && d.fresh) for (const g of list) if (!known.has(g.key)) toast('stock', '새 상품이 진열됐어요', g.name);
    if (d.fresh || first) known = keys;
    $('shelf-status').textContent = (list.length ? `지금 ${list.length}가지 상품을 팔고 있어요` : '진열대를 채우는 중이에요') + (d.fresh ? ' · 방금 확인' : ' · 마지막 저장 기록');
    $('hang-sign').classList.toggle('closed', !d.fresh); $('hang-sign').firstChild.textContent = d.fresh ? '영업 중' : '확인 중';
    if (typeof d.balance_credits === 'number') countTo($('stat-wallet'), d.balance_credits);
    $('stat-stock').textContent = String(units); $('stat-stock-unit').textContent = cap !== null ? `/ ${cap}칸` : '개';
    // The snapshot carries the latest 30 sales, so a new sale is recognised by its receipt, not by the count.
    const last = (d.sales || []).slice(-1)[0] || {}, receipt = String(last.receipt_id || '');
    $('stat-sales').textContent = String((d.sales || []).length);
    if (sales !== null && d.fresh && receipt && receipt !== sales) toast('sale', '판매 완료', (last.name || last.sku || '상품') + (money(last.price) ? ' · ' + money(last.price) + ' 크레딧' : ''));
    if (d.fresh || sales === null) sales = receipt;
    const open = supply(timing);
    if (wasOpen === false && open) toast('window', '도매 매입 창이 열렸어요', '재고 담당이 견적을 받기 시작합니다.');
    wasOpen = open;
    crew(d, open);
  }
  window.ShopShelf = {draw, groups, life};
})();
