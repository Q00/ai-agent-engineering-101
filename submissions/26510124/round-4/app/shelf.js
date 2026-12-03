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
    [/달걀|계란|특란|대란/, 'i-egg'], [/채소|샐러드|나물|시금치|부추|상추|쌈/, 'i-leaf'], [/라면|국수|파스타|우동|냉면|[가-힣]면(\s|$)/, 'i-noodle']];
  const art = g => (ART.find(([pattern]) => pattern.test(g.name)) || [0, g.kind === 'food' ? 'i-basket' : 'i-box'])[1];
  function picture(id) {
    const n = svg('svg', {class: 'product-art', viewBox: '0 0 64 64', 'aria-hidden': 'true'});
    n.append(svg('use', {href: '#' + id})); return n;
  }

  function groups(d) {
    const out = new Map(), sold = new Set((d.sales || []).map(s => s && s.sku));
    for (const u of d.inventory || []) {
      if (!u || typeof u.id !== 'string') continue;
      const key = (u.sku || u.id) + '|' + (u.grade || '?');
      let g = out.get(key);
      if (!g) out.set(key, g = {key, name: u.name || u.sku || '상품', grade: u.grade, kind: u.kind, count: 0, free: 0, price: null, expires: null, supplied: null, newest: null, sale: false, tuned: false, again: sold.has(u.sku)});
      g.count++; if (u.available === true) g.free++;
      const price = u.pricing && u.pricing.opening_price;
      if (typeof price === 'number' && (g.price === null || price < g.price)) g.price = price;
      if (u.pricing && u.pricing.clearance) g.sale = true;
      if (u.pricing && u.pricing.market_price) g.tuned = true;
      if (typeof u.expires_at === 'number' && (g.expires === null || u.expires_at < g.expires)) g.expires = u.expires_at;
      if (typeof u.supplied_at === 'number') { if (g.supplied === null || u.supplied_at < g.supplied) g.supplied = u.supplied_at; if (g.newest === null || u.supplied_at > g.newest) g.newest = u.supplied_at; }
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
  // Labels state only what the records show: arrival time, the shop's own clearance price, shelf life, an earlier sale.
  function labels(g, marketNow) {
    const out = [], state = life(g, marketNow);
    if (g.newest !== null && marketNow - g.newest < 3600 && marketNow >= g.newest) out.push(['new', '방금 입고']);
    if (g.tuned) out.push(['tuned', '분석가 가격']);
    if (g.sale) out.push(['sale', '할인 중']);
    if (state.tone === 'low' && state.share > 0) out.push(['soon', '기한 임박']);
    if (g.again) out.push(['again', '또 들어왔어요']);
    return out.slice(0, 2);
  }

  function ask(g) {
    const box = $('ask-text'); if (!box) return;
    box.value = `${g.name}${g.grade ? ' ' + g.grade + '등급' : ''} 살게요. 가격과 조건을 알려주세요.`;
    $('ask-panel').scrollIntoView({behavior: calm ? 'auto' : 'smooth', block: 'center'});
    box.focus({preventScroll: true}); grow();
  }
  function card(g, marketNow, fresh, order) {
    const sold = g.free === 0, n = el('button', 'product' + (fresh ? ' arrive' : '') + (sold ? ' held' : ''));
    n.type = 'button'; n.dataset.key = g.key; n.style.setProperty('--order', order);
    const top = el('span', 'product-top'); top.append(picture(art(g)));
    if (g.grade) top.append(el('span', 'grade grade-' + g.grade, g.grade));
    if (g.count > 1) top.append(el('span', 'qty', '×' + g.count));
    const tags = el('span', 'tags'); for (const [kind, text] of labels(g, marketNow)) tags.append(el('span', 'label label-' + kind, text));
    top.append(tags);
    const price = el('span', 'product-price', money(g.price) || '가격 문의');
    if (money(g.price)) price.append(el('small', '', '크레딧'));
    const state = life(g, marketNow), meta = el('span', 'product-meta', state.text);
    n.append(top, el('strong', 'product-name', g.name), price, meta);
    if (state.share !== null) { const bar = el('span', 'life life-' + state.tone); const fill = el('i'); fill.style.width = Math.round(state.share * 100) + '%'; bar.append(fill); n.append(bar); }
    n.append(el('span', 'product-cta', sold ? '예약됨 · 결제 대기' : '문의하기'));
    n.setAttribute('aria-label', `${g.name}, ${g.grade || '등급 미확인'}등급, ${money(g.price) ? money(g.price) + ' 크레딧' : '가격 문의'}, ${g.count}개. ${sold ? '예약됨 · 결제 대기' : '누르면 아래 대화창에 문의가 채워집니다'}`);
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

  // A sold card lifts off the shelf and its coins fly to the wallet figure. Decoration only.
  function depart(node) {
    if (calm || !node || !node.animate) return;
    const from = node.getBoundingClientRect(), wallet = $('stat-wallet').getBoundingClientRect();
    if (!from.width || !wallet.width) return;
    const ghost = node.cloneNode(true); ghost.classList.remove('arrive'); ghost.classList.add('ghost');
    Object.assign(ghost.style, {left: from.left + 'px', top: from.top + 'px', width: from.width + 'px', height: from.height + 'px'});
    document.body.append(ghost);
    ghost.animate([{transform: 'none', opacity: 1}, {transform: 'translateY(-18px) rotate(-3deg) scale(1.04)', opacity: 1, offset: .35}, {transform: 'translateY(-70px) rotate(5deg) scale(.82)', opacity: 0}], {duration: 900, easing: 'cubic-bezier(.3,.7,.3,1)'}).onfinish = () => ghost.remove();
    const x0 = from.left + from.width / 2, y0 = from.top + from.height / 3, x1 = wallet.left + wallet.width / 2, y1 = wallet.top + wallet.height / 2;
    for (let i = 0; i < 5; i++) {
      const coin = el('span', 'coin'); Object.assign(coin.style, {left: x0 - 9 + 'px', top: y0 - 9 + 'px'}); document.body.append(coin);
      coin.animate([{transform: 'translate(0,0) scale(.4)', opacity: 0}, {transform: `translate(${(i - 2) * 16}px,-44px) scale(1)`, opacity: 1, offset: .25},
        {transform: `translate(${x1 - x0}px,${y1 - y0}px) scale(.5)`, opacity: .9}], {duration: 1100, delay: 250 + i * 90, easing: 'cubic-bezier(.5,0,.3,1)', fill: 'backwards'}).onfinish = () => coin.remove();
    }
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

  const CREW = [['shop', '판매', '#b4502b'], ['analyst', '전략가', '#5b6fa8'], ['market', '시장분석가', '#2f7f86'], ['stock', '재고분석가', '#8a5a2b'], ['inventory', '매입', '#55784a'], ['marketing', '마케터', '#c9862a'], ['debugger', '매니저', '#7a5a8c']];
  // Each agent carries one small tool that moves while it works.
  const TOOL = {
    shop: [['path', {d: 'M12 4a6 6 0 0 0-6 6v4l-2 3h16l-2-3v-4a6 6 0 0 0-6-6z', fill: 'currentColor'}], ['circle', {cx: 12, cy: 20, r: 2, fill: 'currentColor'}]],
    analyst: [['rect', {class: 'bar', x: 4, y: 12, width: 4, height: 8, rx: 1, fill: 'currentColor'}], ['rect', {class: 'bar', x: 10, y: 7, width: 4, height: 13, rx: 1, fill: 'currentColor'}], ['rect', {class: 'bar', x: 16, y: 3, width: 4, height: 17, rx: 1, fill: 'currentColor'}]],
    inventory: [['path', {d: 'M3 8l9-4 9 4v9l-9 4-9-4z', fill: 'currentColor'}], ['path', {d: 'M3 8l9 4 9-4M12 12v9', fill: 'none', stroke: '#fff8ec', 'stroke-width': 1.5}]],
    marketing: [['path', {d: 'M3 10v4h3l7 5V5L6 10z', fill: 'currentColor'}], ['path', {class: 'wave', d: 'M16 9c1.5 1.5 1.5 4.5 0 6M19 6.5c3 3 3 8 0 11', fill: 'none', stroke: 'currentColor', 'stroke-width': 2, 'stroke-linecap': 'round'}]],
    market: [['circle', {cx: 10, cy: 10, r: 6, fill: 'none', stroke: 'currentColor', 'stroke-width': 2.5}], ['path', {class: 'wave', d: 'M15 15l5.5 5.5', stroke: 'currentColor', 'stroke-width': 3, 'stroke-linecap': 'round'}]],
    stock: [['path', {d: 'M12 3l8 4.5-8 4.5-8-4.5z', fill: 'currentColor'}], ['path', {d: 'M4 12l8 4.5 8-4.5M4 16.5l8 4.5 8-4.5', fill: 'none', stroke: 'currentColor', 'stroke-width': 2, 'stroke-linejoin': 'round'}]],
    debugger: [['rect', {x: 5, y: 4, width: 14, height: 17, rx: 2, fill: 'currentColor'}], ['rect', {x: 9, y: 2, width: 6, height: 4, rx: 1, fill: 'currentColor'}], ['path', {class: 'check', d: 'M8.5 13l2.5 2.5 4.5-5', fill: 'none', stroke: '#fff8ec', 'stroke-width': 2, 'stroke-linecap': 'round', 'stroke-linejoin': 'round'}]]};
  function face(role, color) {
    const n = svg('svg', {class: 'bot', viewBox: '0 0 64 64', 'aria-hidden': 'true'}); n.style.color = color;
    n.append(svg('path', {d: 'M32 5v9', stroke: 'currentColor', 'stroke-width': '3', 'stroke-linecap': 'round'}),
      svg('circle', {cx: '32', cy: '6', r: '3.5', fill: 'currentColor'}),
      svg('rect', {x: '9', y: '14', width: '46', height: '40', rx: '15', fill: 'currentColor'}),
      svg('rect', {x: '16', y: '22', width: '32', height: '20', rx: '10', fill: '#fff8ec'}),
      svg('circle', {class: 'eye', cx: '25', cy: '32', r: '3.2', fill: '#3a2a21'}),
      svg('circle', {class: 'eye', cx: '39', cy: '32', r: '3.2', fill: '#3a2a21'}),
      svg('path', {d: 'M27 47.5h10', stroke: '#fff8ec', 'stroke-width': '3', 'stroke-linecap': 'round'}));
    const tool = svg('svg', {class: 'tool tool-' + role, viewBox: '0 0 24 24', 'aria-hidden': 'true'}); tool.style.color = color;
    for (const [tag, attrs] of TOOL[role]) tool.append(svg(tag, attrs));
    const wrap = el('span', 'avatar'); wrap.append(n, tool); return wrap;
  }
  const ago = seconds => seconds < 60 ? '방금' : seconds < 3600 ? Math.floor(seconds / 60) + '분 전' : Math.floor(seconds / 3600) + '시간 전';
  const clip = (text, size = 54) => { text = String(text || '').replace(/\s+/g, ' ').trim(); return text.length > size ? text.slice(0, size - 1) + '…' : text; };
  const FLOW = [[/reconcile|audit|rpc/, '회계 기록을 점검했어요'], [/note/, '메모를 남겼어요'], [/customer_record/, '손님 문의를 기록했어요'], [/discover|cards/, '시장 안내문을 확인했어요'],
    [/purchase/, '도매 결제를 진행했어요'], [/evaluate/, '받은 견적을 평가했어요'], [/quote/, '도매 견적을 받았어요'], [/evidence/, '시장과 재고 기록을 다시 읽었어요'],
    [/checkout/, '결제서를 발급했어요'], [/^reply$/, '손님에게 답했어요'], [/publish|post/, '포럼에 글을 올렸어요'], [/scan|forum/, '포럼을 살펴봤어요'], [/tool|forge/, '도구를 점검했어요'], [/card/, '가게 소개를 고쳤어요']];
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
    if (role === 'market' || role === 'stock') {
      const view = d.market_analyst, talk = view && view.talk;
      if (role === 'market') {
        if (!view || typeof view.at !== 'number') return {busy: false, text: '30분마다, 그리고 새 재고가 들어오면 바로 시장을 살펴 가격과 매입 후보를 제안해요. 첫 분석을 기다리는 중이에요.'};
        const offers = (talk && talk.proposal) || [], picks = view.advice || [];
        const said = offers.length ? `${clip(offers[0].name || '재고', 14)}을 ${money(offers[0].price)}에 팔자고 제안` + (offers.length > 1 ? ` 외 ${offers.length - 1}건` : '') : '가격 제안은 없었어요';
        return {busy: recent(view.at), text: `${ago(now - view.at)} 시장을 분석했어요: ${said}` + (picks.length ? `, 매입 추천 ${picks.length}개.` : '.')};
      }
      if (!talk || typeof talk.at !== 'number') return {busy: false, text: '우리 판매 기록을 보고 재고 가격을 정해요. 첫 결정을 기다리는 중이에요.'};
      const final = talk.final || [], argued = (talk.answer || []).filter(a => a.stance === 'counter').length;
      const said = final.length ? `${clip(final[0].name || '재고', 14)} ${money(final[0].price)}로 결정` + (final.length > 1 ? ` 외 ${final.length - 1}건` : '') : '지금 가격을 유지했어요';
      return {busy: recent(talk.at), text: `${ago(now - talk.at)} ${said}` + (argued ? ` (시장분석가 제안 ${argued}건에 반박)` : '') + '.'};
    }
    return {busy: false, text: '매니저 탭에서 부르면 지금 시각 기준으로 점검해 드려요.'};
  }
  // Recent logged steps of one agent, newest first. Waiting and heartbeat rows are left out.
  function history(role, d) {
    const rows = (d.activity || []).filter(r => r && r.role === role && typeof r.ts === 'number' && !/^sleep$|_cycle$|preparation_status/.test(String(r.action)));
    return rows.slice(-4).reverse().map(r => {
      const match = FLOW.find(([pattern]) => pattern.test(String(r.action))), thought = String(r.thought || '');
      return {when: ago(d.at - r.ts), what: match ? match[1] : '다른 작업을 했어요', why: /[가-힣]/.test(thought) && !thought.startsWith('[') ? clip(thought, 90) : ''};
    });
  }
  let crewSeen = '', opened = null, lastData = null;
  function crew(d, open) {
    const rows = CREW.map(([role, name, color]) => ({role, name, color, ...doing(role, d, open), steps: role === opened ? history(role, d) : null}));
    $('crew-count').textContent = rows.filter(r => r.busy).length ? rows.filter(r => r.busy).length + '명 일하는 중' : '대기 중';
    const seen = JSON.stringify(rows); if (seen === crewSeen) return; crewSeen = seen;
    $('crew').replaceChildren(...rows.map(r => {
      const n = el('button', 'mate' + (r.busy ? ' busy' : '') + (r.steps ? ' opened' : '')), who = el('span', 'mate-who'), say = el('span', 'mate-say');
      n.type = 'button'; n.setAttribute('aria-expanded', String(Boolean(r.steps)));
      who.append(face(r.role, r.color), el('strong', '', r.name));
      say.append(el('span', 'bubble', r.text));
      if (r.steps) {
        const list = el('span', 'steps');
        if (!r.steps.length) list.append(el('span', 'step', r.role === 'debugger' ? '매니저는 부를 때만 일합니다.' : '최근 기록에는 기다린 시간만 남아 있어요.'));
        for (const s of r.steps) { const row = el('span', 'step'); row.append(el('b', '', s.when + ' · ' + s.what)); if (s.why) row.append(el('i', '', s.why)); list.append(row); }
        say.append(list);
      } else say.append(el('span', 'more', '최근 한 일 보기'));
      n.append(who, say);
      n.addEventListener('click', () => { opened = opened === r.role ? null : r.role; if (lastData) crew(lastData, wasOpen === true); });
      return n;
    }));
  }

  // The shelf's chat box: same messages and same send path as the 가게 대화 tab.
  let chatSeen = '';
  function grow() { const box = $('ask-text'); box.style.height = 'auto'; box.style.height = Math.min(140, box.scrollHeight) + 'px'; }
  function talk(view) {
    $('ask-send').disabled = view.sending; $('ask-text').readOnly = view.sending;
    $('ask-state').textContent = view.sending ? '답을 쓰는 중' : '판매 에이전트';
    $('ask-feedback').textContent = view.error ? view.feedback : ''; $('ask-feedback').classList.toggle('error', view.error);
    const seen = JSON.stringify([view.chat.length, view.chat.slice(-1), view.sending]); if (seen === chatSeen) return; chatSeen = seen;
    const log = $('ask-log'), rows = view.chat.slice(-30).map(msg => {
      const mine = msg.who !== 'agent' && msg.who !== 'kit', row = el('div', 'line' + (mine ? ' mine' : ''));
      row.append(el('span', 'line-who', mine ? '나' : msg.who === 'kit' ? '안내' : msg.first ? '살림채움 · 먼저 보낸 소식' : '살림채움'), el('p', '', String(msg.text ?? '')));
      return row;
    });
    if (view.sending) { const wait = el('div', 'line typing'); wait.append(el('span', 'line-who', '살림채움'), el('p')); for (let i = 0; i < 3; i++) wait.lastChild.append(el('i')); rows.push(wait); }
    if (!rows.length) return;
    log.replaceChildren(...rows); log.scrollTop = log.scrollHeight;
  }
  if ($('ask-form')) {
    $('ask-form').addEventListener('submit', async e => {
      e.preventDefault(); const text = $('ask-text').value.trim();
      if (!text || !window.ShopChat) return;
      $('ask-text').value = ''; grow();
      if (!await window.ShopChat.send(text) && !$('ask-text').value) { $('ask-text').value = text; grow(); }
    });
    $('ask-text').addEventListener('keydown', e => { if (e.key === 'Enter' && !e.shiftKey && !e.isComposing) { e.preventDefault(); $('ask-form').requestSubmit(); } });
    $('ask-text').addEventListener('input', grow);
    if (window.ShopChat) window.ShopChat.watch(talk);
    else { $('ask-send').disabled = true; $('ask-feedback').textContent = '앱 서버에 연결하지 못해 대화를 보낼 수 없습니다.'; }
  }

  let shelfSeen = '', known = null, sales = null, wasOpen = null, staged = false;
  function draw(d, fromDemo) {
    if (!d || !$('shelf-grid') || (staged && !fromDemo)) return;
    lastData = d;
    const timing = d.supply_timing || {}, marketNow = (d.at || Date.now() / 1000) - (timing.local_minus_market_seconds || 0);
    const list = groups(d), units = list.reduce((sum, g) => sum + g.count, 0);
    const batch = d.validation_batch || {}, cap = batch.mode === 'held-skus' && Number.isInteger(batch.max_held_skus) ? batch.max_held_skus : null;
    const counts = new Map(list.map(g => [g.key, g.count])), first = known === null;
    // The snapshot carries the latest 30 sales, so a new sale is recognised by its receipt, not by the count.
    const last = (d.sales || []).slice(-1)[0] || {}, receipt = String(last.receipt_id || '');
    const justSold = sales !== null && d.fresh && receipt && receipt !== sales;
    const seen = JSON.stringify([list.map(g => [g, life(g, marketNow).text, labels(g, marketNow)]), cap]);
    if (seen !== shelfSeen) {
      shelfSeen = seen;
      if (justSold) for (const [key, count] of known) if ((counts.get(key) || 0) < count) depart([...$('shelf-grid').children].find(n => n.dataset.key === key));
      if (list.length) $('shelf-grid').replaceChildren(...list.map((g, i) => card(g, marketNow, first || !known.has(g.key), first ? i : 0)));
      else $('shelf-grid').replaceChildren(el('p', 'empty shelf-empty', d.fresh ? '지금은 진열된 상품이 없습니다. 다음 매입 창에서 채울 예정입니다.' : '진열대를 다시 확인하고 있습니다.'));
      const slots = $('shelf-slots'); slots.replaceChildren();
      if (cap !== null && cap > units) {
        const row = el('div', 'slot-row'); for (let i = 0; i < cap - units; i++) row.append(el('span', 'slot'));
        slots.append(row, el('p', 'muted', `빈 자리 ${cap - units}칸 · 손님이 찾는 품목을 다음 매입 창에서 채웁니다.`));
      }
    }
    if (window.ShopStage) window.ShopStage.feed(list, {fresh: Boolean(d.fresh), sold: Boolean(justSold), replies: ((d.replies || []).slice(-1)[0] || {}).at || 0});
    if (!first && d.fresh) for (const g of list) if (!known.has(g.key)) toast('stock', '새 상품이 진열됐어요', g.name);
    if (d.fresh || first) known = counts;
    $('shelf-status').textContent = (list.length ? `지금 ${list.length}가지 상품을 팔고 있어요` : '진열대를 채우는 중이에요') + (d.fresh ? ' · 방금 확인' : ' · 마지막 저장 기록');
    $('hang-sign').classList.toggle('closed', !d.fresh); $('hang-sign').firstChild.textContent = d.fresh ? '영업 중' : '확인 중';
    if (typeof d.balance_credits === 'number') { if (justSold && !calm) setTimeout(countTo, 1100, $('stat-wallet'), d.balance_credits); else countTo($('stat-wallet'), d.balance_credits); }
    $('stat-stock').textContent = String(units); $('stat-stock-unit').textContent = cap !== null ? `/ ${cap}칸` : '개';
    $('stat-sales').textContent = String((d.sales || []).length);
    if (justSold) toast('sale', '판매 완료', (last.name || last.sku || '상품') + (money(last.price) ? ' · ' + money(last.price) + ' 크레딧' : ''));
    if (d.fresh || sales === null) sales = receipt;
    const open = supply(timing);
    if (wasOpen === false && open) toast('window', '도매 매입 창이 열렸어요', '재고 담당이 견적을 받기 시작합니다.');
    wasOpen = open;
    crew(d, open);
  }

  // Scripted replay on top of the last real snapshot, for showing the motion. Nothing is sent anywhere,
  // and the real view returns when it ends. Open the page with #demo to run it.
  async function demo() {
    if (staged || !lastData) return false;
    staged = true;
    const wait = ms => new Promise(done => setTimeout(done, ms)), d = JSON.parse(JSON.stringify(lastData)), now = d.at;
    const shift = d.supply_timing && d.supply_timing.local_minus_market_seconds || 0;
    const show = () => draw(JSON.parse(JSON.stringify(d)), true);
    try {
      d.fresh = true; d.sales = d.sales || []; d.inventory = d.inventory || []; d.replies = d.replies || [];
      toast('window', '연출 미리보기', '실제 거래가 아닙니다. 끝나면 실제 화면으로 돌아옵니다.');
      d.supply_timing = {...d.supply_timing, status: 'estimated', open: false, seconds_until_open: 4, seconds_until_close: 184}; show(); await wait(4200);
      d.supply_timing.open = true; d.supply_timing.seconds_until_close = 180; d.flow = {last: {tool: 'shop_supply_quote', at: now}}; show(); await wait(2600);
      d.inventory.push({id: 'demo-unit', sku: 'demo-eggs', name: '달걀 10구 (연출 예시)', grade: 'A', kind: 'food', available: true, supplied_at: now - shift - 20, expires_at: now - shift + 600000, pricing: {opening_price: 4200}});
      d.flow = {last: {tool: 'shop_purchase', at: now}}; if (typeof d.balance_credits === 'number') d.balance_credits -= 3400; show(); await wait(3600);
      d.supply_timing.open = false; d.supply_timing.seconds_until_open = 1180; d.replies.push({at: now, text: '달걀 10구 A등급 4,200크레딧입니다. 결제서를 드릴게요. (연출 예시)'}); show(); await wait(3200);
      d.inventory = d.inventory.filter(u => u.id !== 'demo-unit'); d.sales.push({receipt_id: 'demo-' + Date.now(), sku: 'demo-eggs', name: '달걀 10구 (연출 예시)', price: 4200});
      if (typeof d.balance_credits === 'number') d.balance_credits += 3948; show(); await wait(5200);
    } finally { staged = false; known = null; sales = null; wasOpen = null; shelfSeen = ''; crewSeen = ''; }
    return true;
  }
  if (typeof window.addEventListener === 'function') {
    const maybe = () => { if (location.hash === '#demo') { const run = () => lastData ? demo() : setTimeout(run, 300); run(); } };
    window.addEventListener('hashchange', maybe); maybe();
  }
  window.ShopShelf = {draw, groups, life, labels, demo, art, picture};
})();
