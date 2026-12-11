// 12/11 (owner: "간판은 상위 페이지의 요소여야"): 가게 is one page now; 재고 and 장부 are two views in it, each mounted here.
// A view reports freshness to the header only while it is the one on screen; shop.js asks it again on a switch.
(() => {
 function mount(main) {
  const view = main.dataset.view;
  const shown = () => !main.closest('[hidden]');
  let report = null;
  const say = (state, ts) => { report = [state, ts]; if (shown()) appHeader.set(state, ts); };
  main.reportFreshness = () => { if (report) appHeader.set(...report); };
  const esc = s => String(s ?? '').replace(/[&<>"']/g, c => ({'&':'&amp;', '<':'&lt;', '>':'&gt;', '"':'&quot;', "'":'&#39;'}[c]));
  const zone = 'Asia/Seoul';
  const time = new Intl.DateTimeFormat('ko-KR', {timeZone: zone, month:'2-digit', day:'2-digit', hour:'2-digit', minute:'2-digit', second:'2-digit', hourCycle:'h23'});
  const date = new Intl.DateTimeFormat('sv-SE', {timeZone: zone, year:'numeric', month:'2-digit', day:'2-digit'});
  const number = new Intl.NumberFormat('ko-KR', {maximumFractionDigits:2});
  const hm = new Intl.DateTimeFormat('ko-KR', {timeZone: zone, hour:'2-digit', minute:'2-digit', hourCycle:'h23'});
  const md = new Intl.DateTimeFormat('en-US', {timeZone: zone, month:'numeric', day:'numeric'});
  const stamp = ts => !ts ? '시각 미확인'
    : (date.format(ts * 1000) === date.format(Date.now()) ? '' : md.format(ts * 1000) + ' ') + hm.format(ts * 1000);
  const stampSec = ts => ts ? time.format(ts * 1000) : '시각 미확인';
  const money = value => value == null ? '미확인' : number.format(value);
  const empty = text => `<p class="none">${text}</p>`;
  const now = () => Date.now() / 1000;
  const numeric = v => /^[-−#\d,.:/\s]+$/.test(String(v)) || /^(u-|co-)?[0-9a-f]{6,}$/.test(String(v));
  const kv = rows => `<dl class="shop-kv">${rows.map(([k,v]) => `<div><dt>${esc(k)}</dt><dd${numeric(v) ? ' class="num"' : ''}>${esc(v)}</dd></div>`).join('')}</dl>`;
  const kinds = {settle:'판매', restock:'매입', expire:'폐기'};
  const results = {quote:'견적', closed:'창 닫힘', paid:'결제 성공', restock:'원장 매입'};
  const stepOrder = {closed:0, quote:1, paid:2, restock:3};
  let period = 'today', data, exports = new Map(), renderedDay;

  function remaining(sec) {
    const mins = Math.ceil(Math.max(0, sec) / 60);
    const hours = Math.floor(mins / 60);
    return hours ? `${hours}시간` + (mins % 60 ? ` ${mins % 60}분` : '') : `${mins}분`;
  }
  function countdown(sec) {
    const seconds = Math.max(0, Math.ceil(sec));
    return seconds >= 3600 ? remaining(seconds) : `${Math.floor(seconds / 60)}분 ${seconds % 60}초`;
  }
  function tick() {
    const current = now();
    for (const node of main.querySelectorAll('[data-expiry]')) {
      const seconds = +node.dataset.expiry - current;
      node.textContent = seconds <= 0 ? '만료' : remaining(seconds) + ' 남음';
      node.classList.toggle('down', seconds < 10800);
      node.classList.toggle('soon', seconds >= 10800 && seconds < 43200);
    }
    // 만료 summary from the data, not the rows on screen (the 비정상 chip or a fold hides rows)
    const units = (data.shelf || data).units;
    if (units && main.querySelector('#expiry-count') && !(data.shelf || data).unread) {
      const live = units.filter(u => u.expires_at && u.expires_at > current).sort((a, b) => a.expires_at - b.expires_at);
      const within = h => live.filter(u => u.expires_at - current < h * 3600).length;
      main.querySelector('#expiry-count').textContent = number.format(within(3));
      main.querySelector('#expiry-12h').textContent = number.format(within(12)) + '개';
      main.querySelector('#expiry-next').textContent = live.length
        ? `${remaining(live[0].expires_at - current)} 뒤 · ${live[0].name || live[0].sku}` : '없음';
    }
    const timer = main.querySelector('#window-countdown');
    if (timer) {
      const window = (data.buy || data).window;
      timer.textContent = !window || window.closes_at <= current ? '다음 창 확인 중'
        : current < window.opens_at ? `열리기까지 ${countdown(window.opens_at - current)}`
        : `열림 · 닫히기까지 ${countdown(window.closes_at - current)}`;
      const times = main.querySelector('#window-times');
      if (times) times.hidden = window.closes_at <= current;
    }
  }

  // 만료 임박 (11/30, owner): the same volume as 다음 도매 창 — a headline count, then two lines under it
  const expiryPanel = d => `<section class="panel expiry-panel" aria-label="만료 요약"><h3>만료 임박</h3>
      ${d.unread ? '<p class="shop-countdown unread">재고 세부 없음</p>' : `<p class="shop-countdown">3시간 안 <span class="num" id="expiry-count">${d.expiring}</span>개</p>`}
      <dl class="shop-kv"><div><dt>12시간 안</dt><dd id="expiry-12h"></dd></div><div><dt>가장 빠른 만료</dt><dd id="expiry-next" class="one-line"></dd></div></dl></section>`;
  function shelf(d) {
    return expiryPanel(d) + shelfUnits(d);
  }
  function shelfUnits(d) {
    return `<div class="shop-grid">${d.units.map(u => `<article class="panel shelf-unit">
        <div class="split"><span class="tag">${esc(u.grade ? u.grade + '등급' : '등급 미확인')}</span>
          ${u.expires_at ? `<span class="num" data-expiry="${esc(u.expires_at)}"></span>` : '<span class="sub">만료 시각 없음</span>'}</div>
        <h3>${esc(u.name)}</h3><p class="shop-meta num">${esc(u.sku)} ${esc(u.unit)}</p>
        ${kv([['원가',money(u.cost)], ['하한',money(u.floor)], ['안내가',u.price == null ? '' : money(u.price)],
              ...(u.market_pct == null ? [] : [['시장 중앙값 대비', number.format(u.market_pct) + '%']])])}
        <p class="shop-meta"><span class="${u.locked ? 'soon' : ''}">잠금 ${u.locked ? '있음' : '없음'}</span>
          <span class="${u.held ? 'soon' : ''}">보류(held) ${u.held ? '있음' : '없음'}</span></p>
      </article>`).join('') || empty('선반에 표시할 재고가 없습니다.')}</div>
      ${d.unmatched.length ? `<section class="panel"><h3>카드 재고 · 단위 정보 없음</h3>
        ${kv(d.unmatched.map(u => [u.name, number.format(u.count) + '개']))}</section>` : ''}`;
  }

  // 매입 (11/30, owner): 견적과 후보를 7개씩 펼쳐 두 칸 높이를 맞추고, 나머지는 각 칸 맨 아래 접힌 목록으로 둔다
  const SHOW_HISTORY = 10, SHOW_CANDIDATES = 10;
  const keeps = h => h < 48 ? `${number.format(h)}시간` : `${number.format(Math.round(h / 24))}일`;
  const windowPanel = ({window}) => `<section class="panel"><h3>다음 도매 창</h3><p class="shop-countdown" id="window-countdown">
      다음 창 확인 중</p>${window ? `<div id="window-times">${kv([['열림',stampSec(window.opens_at)],['닫힘',stampSec(window.closes_at)]])}</div>`
      : '<p class="sub">마켓이 다음 창을 알려 주면 1분 안에 여기에 나옵니다.</p>'}</section>`;
  function buy(d) {
    const history = d.date === date.format(Date.now()) ? d.history : [];
    // one row shape for both columns (11/30, owner): capsule + right meta / name on one line / SKU and amount,
    // so a quote row and a candidate row are the same height
    const item = (tag, right, name, meta) => `<li class="buy-row"><div class="split"><span>${tag}</span>${right}</div>
            <strong class="one-line" title="${esc(name)}">${esc(name)}</strong><p class="shop-meta">${meta}</p></li>`;
    const candidateList = rows => `<ul class="shop-list">${rows.map(r => item(
            `<span class="tag">${esc(r.category ? r.category.split('>').at(-1) : '후보')}</span>`,
            r.shelf_hours == null ? '' : `<span class="time">보관 <b class="num">${keeps(r.shelf_hours)}</b></span>`,
            r.name || r.sku, `<span class="num">${esc(r.sku)}</span><span>정가 <b class="num">${money(r.list_price)}</b></span>`)).join('')}</ul>`;
    const historyList = rows => `<ul class="shop-list">${rows.map(r => item(
            `<span class="tag res-${esc(r.result)}">${results[r.result]}</span>`, `<time class="time">${stamp(r.ts)}</time>`,
            r.name || r.sku || '품목 미확인',
            `<span class="num">${esc(r.sku)}</span>${r.amount == null ? '' : `<span>금액 <b class="num">${money(r.amount)}</b></span>`}`)).join('')}</ul>`;
    return windowPanel(d) + `<div class="shop-grid buy-columns">
        <section class="panel"><h3>오늘 견적·결제 이력</h3>
          ${history.length ? historyList(history.slice(0, SHOW_HISTORY)) : empty('오늘 매입 이력이 없습니다.')}
          ${history.length > SHOW_HISTORY ? `<details id="more-buy-history" class="more"><summary>전체 이력 ${history.length}건</summary>
            ${historyList(history.slice(SHOW_HISTORY))}</details>` : ''}</section>
        <section class="panel"><h3>매입 후보 <span class="num">${d.candidates.length}개</span></h3>
          ${d.candidates.length ? candidateList(d.candidates.slice(0, SHOW_CANDIDATES)) : empty('매입 후보가 없습니다.')}
          ${d.candidates.length > SHOW_CANDIDATES ? `<details id="more-buy-candidates" class="more"><summary>전체 후보 ${d.candidates.length}개</summary>
            ${candidateList(d.candidates.slice(SHOW_CANDIDATES))}</details>` : ''}</section>
      </div>`;
  }

  // PNG export as a small icon-only button (11/30, owner): a receipt for 영수증, a sheet for 일계표.
  // 16 grid, 1.5 stroke, currentColor (hoon-ticket's icon rules); the label stays as aria-label and tooltip
  const ICONS = {
    receipt: '<path d="M4 1.75h8v12.5l-2-1.25-2 1.25-2-1.25-2 1.25z"/><path d="M6.25 5.25h3.5M6.25 8h3.5M6.25 10.5h2"/>',
    sheet: '<rect x="2" y="2.5" width="12" height="11" rx="1.5"/><path d="M2 6.25h12M6 6.25v7.25M2 9.75h12"/>',
  };
  function exportButton(id, title, rows, label, detail, icon) {
    exports.set(id, {title, rows});
    const name = label + ' ' + detail;
    return `<button type="button" class="export-icon" data-export="${esc(id)}" aria-label="${esc(name)}" title="${esc(label)}">
      <svg width="16" height="16" viewBox="0 0 16 16" fill="none" stroke="currentColor" stroke-width="1.5" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">${ICONS[icon]}</svg></button>`;
  }
  // 장부 receipts as compact rows (11/30 review): kind capsule · item · amount / time · #seq · hash; the PNG keeps every field
  const KIND_TAG = {settle:'res-paid', restock:'res-restock', expire:'res-closed'};
  const SHOW_RECEIPTS = 10;
  // a list's expand/collapse sits at its panel's top right, as a chevron (11/30, owner)
  const openDays = new Set();
  const foldToggle = (id, total) => {
    const open = openDays.has(id);
    // the panel title already says how many (영수증 34건), so the toggle is the chevron alone; the name is for screen readers
    return `<button type="button" class="fold-toggle" data-fold="${esc(id)}" aria-expanded="${open}" aria-label="${open ? '접기' : `전체 ${number.format(total)}건 펼치기`}" title="${open ? '접기' : '전체 펼치기'}"><svg width="16" height="16" viewBox="0 0 16 16" fill="none" stroke="currentColor" stroke-width="1.6" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M4 6l4 4 4-4"/></svg></button>`;
  };
  function receiptRows(r) {
    const seq = '#' + (r.seq ?? '—');
    const rows = [['거래번호', seq], ['해시', r.hash || '미확인'], ['시각', stampSec(r.ts)], ['품목', r.name || '미확인'],
                  ['단위', r.units.filter(Boolean).join(', ') || '미확인']];
    if (r.sealed) rows.push(['봉인', '금액·품목·손님은 원장에 해시로만 남아요(비공개 결제)']);   // gen3: "private": true
    else if (r.kind === 'settle') rows.push(['손님',r.buyer || '미확인'],['판매가',money(r.amount)],['수수료',money(r.fee)],
                                     ['원가',money(r.cost)],['순이익',money(r.profit)]);
    else rows.push([r.kind === 'expire' ? '원가 손실' : '원가',money(r.cost)]);
    return rows;
  }
  function receipt(r) {
    const title = `${kinds[r.kind]} 영수증`, seq = '#' + (r.seq ?? '—');
    const amount = r.kind === 'settle' ? r.amount : r.cost;
    const sign = r.kind === 'expire' ? '−' : r.kind === 'settle' ? '+' : '';
    return `<li class="buy-row compact"><div class="row-top"><span class="row-tags"><span class="tag ${KIND_TAG[r.kind]}">${kinds[r.kind]}</span></span>
        <strong class="one-line" title="${esc(r.name)}">${esc(r.name || '품목 미확인')}</strong>
        <span class="amt${r.kind === 'expire' ? ' down' : ''}">${r.sealed ? '비공개' : amount == null ? '미확인' : sign + money(amount)}</span>
        ${exportButton('receipt-' + r.seq, title, receiptRows(r), '영수증 PNG 저장', seq, 'receipt')}</div>
      <p class="shop-meta"><time class="time">${stamp(r.ts)}</time><span class="num">${esc(seq)}</span><span class="num">${esc(r.hash || '')}</span>
        ${r.sealed ? '<span>손님·금액 비공개(봉인)</span>' : r.kind === 'settle' ? `<span>${esc(r.buyer || '손님 미확인')}</span><span>순이익 <b class="num">${money(r.profit)}</b></span>` : ''}</p></li>`;
  }
  function ledger(d) {
    exports = new Map();
    renderedDay = date.format(Date.now());
    const day = period === 'today' ? renderedDay : date.format(Date.now() - 86400000);
    const days = d.days.filter(r => period === 'all' || day === r.date);
    const grouped = new Map(days.map(r => [r.date, []]));
    for (const r of d.receipts) grouped.get(r.date)?.push(r);
    return days.map(r => {
      const missing = r.amount_missing || {};
      const subtotal = key => money(r[key]) + (missing[key] ? ` (미확인 ${missing[key]}건 제외)` : '');
      const rows = [['날짜',r.date],['판매',subtotal('settle') + (r.sealed ? `, 봉인 판매 ${r.sealed}건(금액 비공개)` : '')],['매입',subtotal('restock')],['폐기',subtotal('expire')],
                    ['순이익',money(r.profit) + (r.profit_missing ? ` (원가·금액 미확인 ${r.profit_missing}건 제외)` : '')]];
      // a divider per day (11/30, owner): in 전체 the receipts of one day ran straight into the next day's 일계표
      const [y, m, dd] = r.date.split('-').map(Number);
      const weekday = '일월화수목금토'[new Date(Date.UTC(y, m - 1, dd)).getUTCDay()];
      const count = grouped.get(r.date).length;
      const tile = (label, value, note, down) => `<div><dt>${label}</dt><dd${down ? ' class="down"' : ''}>${value}${note ? `<small>${note}</small>` : ''}</dd></div>`;
      const list = grouped.get(r.date);
      const rowsHtml = items => `<ul class="shop-list receipt-list">${items.map(receipt).join('')}</ul>`;
      return `<section class="ledger-day" aria-labelledby="day-${r.date}"><h3 class="day-divider" id="day-${r.date}">
        <time datetime="${r.date}">${m}월 ${dd}일 (${weekday})</time><span>거래 ${count}건</span></h3>
        <div class="panel day-total"><div class="split"><h3>일계표</h3>
        ${exportButton('daily-' + r.date, '일계표', rows, '일계표 PNG 저장', r.date, 'sheet')}</div>
        <dl class="day-tiles">${tile('판매', money(r.settle), [missing.settle && `미확인 ${missing.settle}건 제외`, r.sealed && `봉인 판매 ${r.sealed}건(금액 비공개)`].filter(Boolean).join(', '))}${tile('매입', money(r.restock), missing.restock && `미확인 ${missing.restock}건 제외`)}${tile('폐기', money(r.expire), missing.expire && `미확인 ${missing.expire}건 제외`)}${tile('순이익', money(r.profit), r.profit_missing && `미확인 ${r.profit_missing}건 제외`, (r.profit || 0) < 0)}</dl>
        <p class="day-note">순이익 = 판매 이익 − 폐기 원가. 매입은 재고로 잡혀 순이익에 들어가지 않습니다.</p></div>
        <section class="panel"><div class="split panel-head"><h3>영수증 <span class="num">${count}건</span></h3>
          ${list.length > SHOW_RECEIPTS ? foldToggle('day-' + r.date, list.length) : ''}</div>
          ${list.length ? rowsHtml(openDays.has('day-' + r.date) ? list : list.slice(0, SHOW_RECEIPTS)) : empty('이날 영수증이 없습니다.')}</section></section>`;
    }).join('') || empty('이 기간에 거래 기록이 없습니다.');
  }

  function imageFile(id) {
    const {title, rows} = exports.get(id);
    const theme = getComputedStyle(document.documentElement);
    const canvas = document.createElement('canvas');
    const ctx = canvas.getContext('2d');
    const font = theme.getPropertyValue('--font');
    const text = theme.getPropertyValue('--text');
    const raised = theme.getPropertyValue('--raised');
    const mute = theme.getPropertyValue('--text-mute');
    ctx.font = `16px ${font}`;
    const lines = [];
    for (const [label, value] of rows) {
      let line = '';
      const wrapped = [];
      for (const c of String(value)) {
        if (ctx.measureText(line + c).width > 310) {
          wrapped.push(line);
          line = '';
        }
        line += c;
      }
      wrapped.push(line);
      lines.push([label, wrapped]);
    }
    const height = 102 + lines.reduce((sum, [, list]) => sum + list.length * 24 + 14, 0);
    canvas.width = 1000;
    canvas.height = height * 2;
    ctx.scale(2, 2);
    ctx.fillStyle = raised;
    ctx.fillRect(0, 0, 500, height);
    ctx.fillStyle = theme.getPropertyValue('--primary');
    ctx.fillRect(0, 0, 500, 4);
    ctx.fillStyle = mute;
    ctx.font = `14px ${font}`;
    ctx.fillText('thisjonghoon', 24, 33);
    ctx.textAlign = 'right';
    ctx.fillText('금액 단위 credits', 476, 33);
    ctx.textAlign = 'left';
    ctx.font = `bold 25px ${font}`;
    ctx.fillStyle = text;
    ctx.fillText(title, 24, 68);
    let y = 104;
    ctx.font = `16px ${font}`;
    for (const [label, list] of lines) {
      ctx.fillStyle = mute;
      ctx.fillText(label, 24, y);
      ctx.fillStyle = text;
      for (const line of list) {
        ctx.fillText(line, 160, y);
        y += 24;
      }
      y += 14;
    }
    // Synchronous encoding keeps the click's transient activation for iOS Web Share.
    const encoded = canvas.toDataURL('image/png').split(',')[1];
    return new File([Uint8Array.from(atob(encoded), c => c.charCodeAt(0))], id + '.png', {type:'image/png'});
  }

  async function exportPng(id) {
    const message = document.getElementById('export-status');
    message.classList.add('sr-only');
    message.textContent = '';
    try {
      const file = imageFile(id);
      if (navigator.canShare?.({files:[file]})) {
        try {
          await navigator.share({files:[file]});
          message.textContent = 'PNG를 공유했습니다.';
          return;
        } catch (error) {
          if (error.name === 'AbortError') return;
        }
      }
      const url = URL.createObjectURL(file);
      const link = document.createElement('a');
      link.href = url;
      link.download = file.name;
      document.body.append(link);
      link.click();
      link.remove();
      setTimeout(() => URL.revokeObjectURL(url), 1000);
      message.textContent = 'PNG 다운로드를 시작했습니다.';
    } catch {
      message.classList.remove('sr-only');
      message.textContent = 'PNG를 만들지 못했습니다. 다시 시도해 주세요.';
    }
  }

  // 재고 (11/30, owner): one glance — 만료 | 도매 창 on top, then 선반 | 매입 side by side. Every list uses the same row
  // (capsule + right meta / one-line name / numbers) and shows 10, the rest folded; 매입 switches 이력 and 후보 by chips
  const SHOW_SHELF = 10;
  let buyTab = 'history', shelfTab = 'all';
  const row = (tag, right, name, meta) => `<li class="buy-row compact"><div class="row-top"><span class="row-tags">${tag}</span>
          <strong class="one-line" title="${esc(name)}">${esc(name)}</strong>${right}</div><p class="shop-meta">${meta}</p></li>`;
  const fold = (id, label, rows, show, render) => (rows.length ? render(rows.slice(0, show)) : '')
    + (rows.length > show ? `<details id="${id}" class="more"><summary>${label}</summary>${render(rows.slice(show))}</details>` : '');
  function shelfList(rows) {
    return `<ul class="shop-list">${rows.map(u => row(
      `<span class="tag grade grade-${esc(u.grade || 'x')}">${esc(u.grade ? u.grade + '등급' : '등급 미확인')}</span>${u.locked ? ' <span class="tag">잠금</span>' : ''}${u.held ? ' <span class="tag">보류</span>' : ''}`,
      u.expires_at ? `<span class="num time" data-expiry="${esc(u.expires_at)}"></span>` : '<span class="time">기한 없음</span>',
      u.name || u.sku,
      `<span>원가 <b class="num">${money(u.cost)}</b></span><span>하한 <b class="num">${money(u.floor)}</b></span><span class="num unit-id">${esc(u.unit || '')}</span>`
        + (u.price == null ? '' : `<span>안내가 <b class="num">${money(u.price)}</b></span>`)
        + (u.market_pct == null ? '' : `<span>시세 대비 <b class="num">${number.format(u.market_pct)}%</b></span>`))).join('')}</ul>`;
  }
  function stock(d) {
    const shelfData = d.shelf, buyData = d.buy;
    const history = buyData.date === date.format(Date.now()) ? buyData.history : [];
    const candidates = rows => `<ul class="shop-list">${rows.map(r => row(
      `<span class="tag">${esc(r.category ? r.category.split('>').at(-1) : '후보')}</span>`,
      r.shelf_hours == null ? '' : `<span class="time">보관 <b class="num">${keeps(r.shelf_hours)}</b></span>`,
      r.name || r.sku, `<span class="num">${esc(r.sku)}</span><span>정가 <b class="num">${money(r.list_price)}</b></span>`)).join('')}</ul>`;
    const purchases = [];
    for (const r of [...history].sort((a, b) => a.ts - b.ts)) {
      const last = purchases.at(-1);
      if (last && last.sku === r.sku && r.ts - last.steps.at(-1).ts <= 120 && r.result !== 'closed' && !last.steps.some(x => x.result === r.result)) last.steps.push(r);
      else purchases.push({sku: r.sku, name: r.name, steps: [r]});
    }
    purchases.reverse();
    const historyRows = rows => `<ul class="shop-list">${rows.map(g => {
      const top = g.steps.reduce((a, b) => stepOrder[b.result] > stepOrder[a.result] ? b : a);
      const quote = g.steps.find(x => x.result === 'quote'), booked = g.steps.find(x => x.result === 'restock') || g.steps.find(x => x.result === 'paid');
      const amount = (booked || top).amount;
      const diff = quote && booked && quote.amount != null && booked.amount != null && quote.amount !== booked.amount;
      const trail = [...g.steps].sort((a, b) => stepOrder[a.result] - stepOrder[b.result]).map(x => `${results[x.result]} <b class="num">${hm.format(x.ts * 1000)}</b>`).join(' → ');
      return row(`<span class="tag res-${esc(top.result)}">${results[top.result]}</span>`, `<time class="time">${stamp(top.ts)}</time>`,
        g.name || g.sku || '품목 미확인',
        `<span class="num">${esc(g.sku)}</span>${amount == null ? '' : `<span>금액 <b class="num">${money(amount)}</b></span>`}`
          + (diff ? `<span class="amount-diff">견적 <b class="num">${money(quote.amount)}</b></span>` : '')
          + (g.steps.length > 1 ? `<span class="buy-trail">${trail}</span>` : ''));
    }).join('')}</ul>`;
    const tab = (key, label, n) => `<button type="button" data-buytab="${key}" aria-pressed="${buyTab === key}">${label} <span class="num">${n}</span></button>`;
    // 선반 비정상: SKUs whose count on the shop's card differs from the market inventory. An older shelf.json has only
    // the one-way "unmatched" list (card above inventory, the gap only)
    const odd = shelfData.mismatch || shelfData.unmatched.map(u => ({...u, kind: 'over', gap: u.count}));
    const oddRows = rows => `<ul class="shop-list">${rows.map(u => row(
      u.kind === 'over' ? '<span class="tag res-closed">카드 수량 초과</span>' : '<span class="tag res-quote">카드 수량 부족</span>',
      u.card == null ? `<span class="time">차이 <b class="num">${number.format(u.gap)}</b></span>`
        : `<span class="time">카드 <b class="num">${number.format(u.card)}</b> · 실제 <b class="num">${number.format(u.actual)}</b></span>`,
      u.name || u.sku,
      `<span class="num">${esc(u.sku)}</span><span>${u.kind === 'over' ? '카드가 없는 재고를 내놓고 있음' : '있는 재고가 카드에 안 보임'}</span>`)).join('')}</ul>`;
    // 선반 views (11/30, owner): 전체 · 잠금 always; 비정상 only while the card and the stock disagree
    const locked = shelfData.units.filter(u => u.locked);
    if (!odd.length && shelfTab === 'odd') shelfTab = 'all';
    const lockedRows = rows => `<ul class="shop-list">${rows.map(u => row(
      `<span class="tag">${esc(u.grade ? u.grade + '등급' : '등급 미확인')}</span>`,
      u.locked_at ? `<span class="time">${esc(remaining(now() - u.locked_at))} 전 발급</span>` : '<span class="time">발급 시각 미확인</span>',
      u.name || u.sku,
      `<span class="num">${esc(u.checkout || '결제서 미확인')}</span><span>원가 <b class="num">${money(u.cost)}</b></span>`
        + (u.expires_at ? `<span>만료 <b class="num time" data-expiry="${esc(u.expires_at)}"></b></span>` : ''))).join('')}</ul>`;
    const shelfChip = (key, label, n) => `<button type="button" data-shelftab="${key}" aria-pressed="${shelfTab === key}">${label} <span class="num">${shelfData.unread ? '—' : n}</span></button>`;   // gen3: unread is not zero
    return `<div class="shop-grid stock-top">${expiryPanel(shelfData)}${windowPanel(buyData)}</div>
      <div class="shop-grid buy-columns stock-columns">
        <section class="panel"><div class="split panel-head"><h3>선반</h3>
          <div class="colchips" role="group" aria-label="선반 보기">${shelfChip('all', '전체', shelfData.units.length)}${shelfChip('locked', '잠금', locked.length)}${odd.length ? shelfChip('odd', '비정상', odd.length) : ''}</div></div>
          ${shelfTab === 'locked'
            ? `<p class="sub odd-note">손님에게 결제서를 내면 그 단위를 다른 손님에게 겹쳐 팔지 않도록 잠급니다. 결제되면 판매로 빠지고, 결제가 안 되면 잠금이 풀릴 때까지 팔 수 없습니다. 지금은 잠금에 만료가 없어 미결제 결제서가 오래 남을 수 있습니다(티켓 #37).</p>`
              + (locked.length ? fold('more-locked', `전체 ${locked.length}개`, locked, SHOW_SHELF, lockedRows) : empty('잠긴 재고가 없습니다.'))
          : shelfTab === 'all'
            ? (shelfData.units.length ? fold('more-shelf', `전체 재고 ${shelfData.units.length}개`, shelfData.units, SHOW_SHELF, shelfList)
               : shelfData.unread ? empty(`재고 세부를 읽지 못했어요. 원장으로 세면 살아 있는 유닛은 ${shelfData.unread.ledger_units}개예요.`)   // gen3: .kit/inventory.json
               : empty('선반에 재고가 없습니다.'))
            : (odd.length ? `<p class="sub odd-note">가게 카드에 적힌 수량과 팔 수 있는 실제 재고(만료·잠금·보류 제외)가 다른 품목입니다. 카드는 마켓에 보이는 판매 목록이 됩니다.</p>`
                + fold('more-odd', `전체 ${odd.length}종`, odd, SHOW_SHELF, oddRows) : empty('카드와 실제 재고가 모두 맞습니다.'))}</section>
        <section class="panel"><div class="split panel-head"><h3>매입</h3>
          <div class="colchips" role="group" aria-label="매입 보기">${tab('history', '이력', purchases.length)}${tab('candidates', '후보', buyData.candidates.length)}</div></div>
          ${buyTab === 'candidates'
            ? (buyData.candidates.length ? fold('more-buy-candidates', `전체 후보 ${buyData.candidates.length}개`, buyData.candidates, SHOW_CANDIDATES, candidates) : empty('매입 후보가 없습니다.'))
            : (purchases.length ? fold('more-buy-history', `전체 이력 ${purchases.length}건`, purchases, SHOW_HISTORY, historyRows) : empty('오늘 매입 이력이 없습니다.'))}</section>
      </div>`;
  }

  function draw() {
    if (!data) return;
    const opened = [...main.querySelectorAll('details.more[open]')].map(d => d.id).filter(Boolean);
    main.innerHTML = {shelf, buy, ledger, stock}[view](data);
    for (const id of opened) { const fold = document.getElementById(id); if (fold) fold.open = true; }
    main.dataset.ready = 'true';
    tick();
  }

  if (view === 'ledger') document.querySelector('.periods')?.addEventListener('click', e => {
    const button = e.target.closest('button[data-period]');
    if (!button) return;
    period = button.dataset.period;
    for (const chip of button.parentElement.querySelectorAll('button')) chip.setAttribute('aria-pressed', String(chip === button));
    draw();
  });
  main.addEventListener('click', e => {
    const foldButton = e.target.closest('[data-fold]');
    if (foldButton) {
      const id = foldButton.dataset.fold;
      openDays.has(id) ? openDays.delete(id) : openDays.add(id);
      draw(); main.querySelector(`[data-fold="${CSS.escape(id)}"]`)?.focus({preventScroll:true}); return;
    }
    const chip = e.target.closest('[data-buytab]');
    if (chip) { buyTab = chip.dataset.buytab; draw(); main.querySelector(`[data-buytab="${buyTab}"]`)?.focus({preventScroll:true}); return; }
    const shelfChip = e.target.closest('[data-shelftab]');
    if (shelfChip) { shelfTab = shelfChip.dataset.shelftab; draw(); main.querySelector(`[data-shelftab="${shelfTab}"]`)?.focus({preventScroll:true}); return; }
    const button = e.target.closest('[data-export]');
    if (button) exportPng(button.dataset.export);
  });

  async function refresh() {
    try {
      const sources = view === 'stock' ? ['shelf', 'buy'] : [view];
      const parts = await Promise.all(sources.map(async name => {
        const response = await fetch('/' + name + '.json', {cache:'no-store'});
        if (!response.ok) throw new Error();
        return response.json();
      }));
      const incoming = view === 'stock' ? {shelf: parts[0], buy: parts[1], at: Math.min(parts[0].at, parts[1].at),
                                           key: parts[0].at + ':' + parts[1].at} : parts[0];
      const refreshDay = view === 'ledger' && renderedDay !== date.format(Date.now());
      if ((incoming.key ?? incoming.at) !== (data?.key ?? data?.at) || refreshDay) {
        const focused = document.activeElement.dataset?.export;
        const foldActive = document.activeElement.closest?.('details.more>summary') && document.activeElement.parentElement.id;
        data = incoming;
        draw();
        if (focused) main.querySelector(`[data-export="${CSS.escape(focused)}"]`)?.focus({preventScroll:true});
        if (foldActive) main.querySelector(`#${foldActive}>summary`)?.focus({preventScroll:true});
      }
      const stale = now() - incoming.at > 90;
      say(stale ? 'off' : 'on', incoming.at);
    } catch {
      say('off', data && (data.at || (data.shelf && data.shelf.at)));
      if (!data) main.innerHTML = '<p class="panel" role="status">데이터를 불러오지 못했습니다. 잠시 후 다시 확인합니다.</p>';
    }
  }
  refresh();
  setInterval(refresh, 30000);
  setInterval(tick, 1000);
 }
 document.querySelectorAll('[data-view]').forEach(mount);
})();
