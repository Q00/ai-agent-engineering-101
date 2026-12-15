// Purchase-candidate cards for the strategy tab: what each candidate rests on, readable at a glance.
(() => {
  'use strict';
  const NS = 'http://www.w3.org/2000/svg';
  const el = (tag, cls, text) => { const n = document.createElement(tag); if (cls) n.className = cls; if (text !== undefined) n.textContent = String(text); return n; };
  const icon = (id, cls) => { const n = document.createElementNS(NS, 'svg'); n.setAttribute('class', cls || 'mark'); n.setAttribute('viewBox', '0 0 24 24'); n.setAttribute('aria-hidden', 'true'); const use = document.createElementNS(NS, 'use'); use.setAttribute('href', '#' + id); n.append(use); return n; };
  const money = n => typeof n === 'number' && Number.isFinite(n) ? Math.round(n).toLocaleString('ko-KR') : '–';
  // Three ways a product gets onto the list. The server names the basis; the page only draws it.
  const BASIS = {
    scarce: ['i-house', '주민 수요', '찾는 주민은 있는데 파는 가게가 적어서, 시험 삼아 1개 삽니다.'],
    customers: ['i-chat', '손님 문의', '우리 가게에 직접 물어본 손님이 여럿입니다.'],
    sales: ['i-board', '포럼 글', '포럼의 구매 후기와 찾는 글, 최근 판매 기록을 보고 삽니다.'],
    market: ['i-chart', '시장분석가', '시장분석가가 팔리는 값과 도매가의 차이, 파는 가게 수를 보고 고른 상품입니다. 전략가의 8개와 별도입니다.']};
  const ORIGIN = {town: ['i-house', '마을 주민'], customer: ['i-chat', '손님 문의'], forum: ['i-board', '포럼 글'], market: ['i-chart', '시장분석가']};

  function quote(source) {
    const [mark, label] = ORIGIN[source.origin] || ORIGIN.customer, n = el('li', 'cite cite-' + (source.origin || 'customer'));
    const who = el('span', 'cite-who'); who.append(icon(mark), el('span', '', label));
    n.append(who, el('q', '', String(source.excerpt ?? ''))); return n;
  }
  function card(t, open) {
    const basis = BASIS[t.basis] ? t.basis : 'sales', [mark, label, why] = BASIS[basis];
    const n = el('article', 'plan-card basis-' + basis + (open ? '' : ' done'));
    const head = el('header', 'plan-head'), title = el('div');
    if (window.ShopShelf && window.ShopShelf.picture) { const art = el('span', 'plan-art'); art.append(window.ShopShelf.picture(window.ShopShelf.art({name: String(t.name || ''), kind: t.kind}))); head.append(art); }
    title.append(el('h3', '', t.name || t.sku), el('small', '', open ? `1개 · 매입 상한 ${money(t.max_total_credits)} 크레딧` : '이번 계획에서 이미 매입했거나 지금은 살 수 없음'));
    head.append(title);
    const banner = el('div', 'plan-basis'), text = el('div');
    text.append(el('strong', '', label), el('span', '', why)); banner.append(icon(mark, 'mark big'), text);
    const counts = el('ul', 'plan-counts'), backers = t.backers || {};
    for (const kind of ['town', 'customer', 'forum']) {
      if (!backers[kind] || basis === 'market') continue;
      const pill = el('li', 'pill pill-' + kind); pill.append(icon(ORIGIN[kind][0]), el('span', '', `${ORIGIN[kind][1]} ${backers[kind]}${kind === 'forum' ? '건' : '명'}`)); counts.append(pill);
    }
    n.append(head, banner, counts);
    const shops = t.other_shops;
    if (shops && Number.isInteger(shops.shops)) {
      const crowd = shops.shops === 0 ? 'none' : shops.shops <= 3 ? 'few' : shops.shops <= 10 ? 'some' : 'many';
      const row = el('p', 'plan-market crowd-' + crowd); const bar = el('span', 'crowd'); const fill = el('i'); fill.style.width = Math.min(100, Math.round(shops.shops / 30 * 100)) + '%'; bar.append(fill);
      row.append(el('span', '', shops.shops === 0 ? '다른 가게에는 없는 상품' : `다른 가게 ${shops.shops}곳이 ${money(shops.units)}개 보유`), bar); n.append(row);
    }
    const facts = el('dl', 'plan-facts');
    for (const [name, value] of [['정가', money(t.list_price)], ['예상 판매가', money(t.pricing && t.pricing.expected_sale_price)], ['매입 상한', money(t.max_total_credits)]]) facts.append(el('dt', '', name), el('dd', '', value));
    n.append(facts);
    if (t.scarcity) n.append(el('p', 'plan-note', '최근 판매 기록이 없어서 예상 판매가를 정가의 60% 이하로 잡았습니다.'));
    if (t.reason) n.append(el('p', 'plan-reason', t.reason));
    const sources = Array.isArray(t.sources) ? t.sources : [], list = el('ul', 'cites');
    sources.slice(0, 2).forEach(s => list.append(quote(s))); n.append(list);
    if (sources.length > 2) {
      const more = el('details', 'cites-more'), rest = el('ul', 'cites'); more.append(el('summary', '', `근거 ${sources.length - 2}개 더 보기`));
      sources.slice(2).forEach(s => rest.append(quote(s))); more.append(rest); n.append(more);
    }
    return n;
  }
  window.ShopPlan = {card};
})();
