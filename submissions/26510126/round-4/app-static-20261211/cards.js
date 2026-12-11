// Chart cards (12/02, owner: "a deck of chart cards I can put in, take out and move").
// A card is one component: it reads one data key, draws itself, and has its own empty and thin states.
// Where cards sit is app/layout.json: zones (data-zone="<page>.<place>" in each page) list card ids in order;
// "-id" keeps a card's place but switches it off. The page reads layout.json on every 30 s refresh, so editing that
// file is enough. Preview a card anywhere with ?cards=flow,hours (that zone list replaces the file's for this view).
// Data: /viz.json (app_gen3.py → app_viz.py), /shelf.json, /status.json. Nothing here writes or posts.
(() => {
  const REG = {};
  const SRC = { viz: '/viz.json', shelf: '/shelf.json', status: '/status.json' };
  const esc = s => String(s ?? '').replace(/[&<>"']/g, c => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]));
  const fmt = n => n == null ? '—' : Number(n).toLocaleString('ko-KR');
  const pct = (a, b) => b ? Math.round(a / b * 1000) / 10 + '%' : '—';
  const KST = { timeZone: 'Asia/Seoul' };
  const hm = ts => new Date(ts * 1000).toLocaleTimeString('ko-KR', { ...KST, hour: '2-digit', minute: '2-digit', hourCycle: 'h23' });
  const md = ts => new Date(ts * 1000).toLocaleDateString('ko-KR', { ...KST, month: 'numeric', day: 'numeric' }).replace(/\.\s?/g, '/').replace(/\/$/, '');
  const NS = 'http://www.w3.org/2000/svg';
  const preview = new URLSearchParams(location.search).get('cards');
  const mascot = mood => `<span class="mascot" data-mood="${mood}" aria-hidden="true"></span>`;
  const thin = (head, body, mood = 'wait', extra = '') =>
    `<div class="vthin">${mascot(mood)}<div><p class="vthin-h">${head}</p><p>${body}</p>${extra}</div></div>`;

  window.Cards = { register(id, spec) { REG[id] = spec; } };

  // ---------- the frame every card shares ----------
  function frame(zone, id, spec) {
    const h = zone.dataset.h || '3';
    const sec = document.createElement('section');
    sec.className = 'vcard panel';
    sec.id = 'card-' + id;
    sec.dataset.card = id;
    // 12/03: a bare card (the shop sign) has no heading row and no table; its title becomes the section's label
    if (spec.bare) { sec.classList.add('vbare'); sec.setAttribute('aria-label', spec.title); sec.innerHTML = '<div class="vbody"></div>'; return sec; }
    sec.setAttribute('aria-labelledby', `card-${id}-h`);
    sec.innerHTML = `<div class="vhead"><h${h} id="card-${id}-h">${esc(spec.title)}</h${h}><p class="vq">${esc(spec.question)}</p></div>
      <div class="vbody"></div>
      <details class="vtable"><summary>표로 보기</summary><div class="vtable-in" tabindex="0" role="region" aria-label="${esc(spec.title)} 표"></div></details>
`;
    return sec;
  }

  let last = {};
  const kept = {};
  async function refresh() {
    const zones = [...document.querySelectorAll('[data-zone]')];
    if (!zones.length) return;
    let layout = null;
    try { layout = await (await fetch('/layout.json', { cache: 'no-store' })).json(); } catch { /* keep going with none */ }
    const want = new Map();
    for (const z of zones) {
      let ids = preview && z === zones[0] ? preview.split(',') : ((layout && layout.zones && layout.zones[z.dataset.zone]) || []);
      if (preview && z !== zones[0]) ids = [];
      want.set(z, ids.filter(id => !String(id).startsWith('-') && REG[id]));
    }
    const srcs = new Set([...want.values()].flat().flatMap(id => [REG[id].src, ...(REG[id].also || [])]));
    const data = {};
    await Promise.all([...srcs].map(async s => {
      try { data[s] = await (await fetch(SRC[s], { cache: 'no-store' })).json(); } catch { data[s] = null; }
    }));
    for (const [z, ids] of want) {
      z.querySelectorAll(':scope > :not(.vcard)').forEach(x => x.remove());
      z.hidden = !ids.length;
      for (const sec of [...z.querySelectorAll(':scope > .vcard')]) if (!ids.includes(sec.dataset.card)) sec.remove();
      ids.forEach((id, i) => {
        const spec = REG[id];
        // a page may redraw its own markup (현황 does every 30 s) and drop the zone: the card element is kept and re-attached
        let sec = z.querySelector(`:scope > #card-${id}`) || kept[id];
        if (!sec) sec = frame(z, id, spec);
        kept[id] = sec;
        if (z.children[i] !== sec) z.insertBefore(sec, z.children[i] || null);
        const src = data[spec.src];
        const d = src == null ? null : spec.key ? src[spec.key] : src;
        const also = Object.fromEntries((spec.also || []).map(s => [s, data[s]]));
        const sig = JSON.stringify(d) + (spec.also ? JSON.stringify(also) + JSON.stringify(src) : '') + (sec.dataset.state || '');
        if (last[id] === sig) return;
        last[id] = sig;
        draw(sec, spec, d, src, also);
      });
      z.hidden = !ids.length;
    }
    // the 손님 page has no other script that reports freshness to the header
    if (document.querySelector('[data-shop-view="guests"]:not([hidden])') && window.appHeader) window.appHeader.set(data.viz ? 'on' : 'off', data.viz && data.viz.at);
  }

  function draw(sec, spec, d, src, also = {}) {
    const body = sec.querySelector('.vbody'), table = sec.querySelector('.vtable'), tin = sec.querySelector('.vtable-in');
    if (!d || d.error) {
      body.innerHTML = thin('자료를 읽지 못했어요', d && d.error ? '이 카드의 자료가 이번 회차에 만들어지지 않았어요. 30초 뒤에 다시 읽어요.' : '자료 파일이 아직 없어요. 30초 뒤에 다시 읽어요.', 'worry');
      if (table) table.hidden = true;
      return;
    }
    const out = spec.render(body, d, { sec, src, also, rerender: () => { last[spec.id] = null; delete last[sec.dataset.card]; draw(sec, spec, d, src, also); } }) || {};
    if (!table) return;
    table.hidden = !out.table;
    if (out.table) tin.innerHTML = out.table;
  }

  // ---------- shared small parts ----------
  const tiles = items => `<dl class="vtiles">${items.map(t => `<div class="vtile"><dt>${t.k}</dt><dd><span class="num big">${t.v}</span>${t.s ? `<span class="vtile-s">${t.s}</span>` : ''}${t.was ? `<span class="vtile-was">${t.was}</span>` : ''}</dd></div>`).join('')}</dl>`;
  const tableHTML = (cap, head, rows) => `<table class="vt"><caption class="sr-only">${esc(cap)}</caption><thead><tr>${head.map(h => `<th scope="col">${esc(h)}</th>`).join('')}</tr></thead><tbody>${rows.map(r => `<tr>${r.map((c, i) => i === 0 ? `<th scope="row">${esc(c)}</th>` : `<td>${esc(c)}</td>`).join('')}</tr>`).join('')}</tbody></table>`;

  // =================================================================================================================
  // flow: 손님 흐름 (Sankey) — who asked us, what we answered, where they bought, and why another shop
  // =================================================================================================================
  const FLOW = {
    a: { head: '우리 답', order: ['결제서 보냄', '못 보냄 · 품목 없음', '못 보냄 · 발급 멈춤', '못 보냄 · 되물음', '못 보냄 · 안내만'],
      short: { '결제서 보냄': '결제서 보냄', '못 보냄 · 품목 없음': '못 보냄: 품목 없음', '못 보냄 · 발급 멈춤': '못 보냄: 발급 멈춤', '못 보냄 · 되물음': '못 보냄: 되물음', '못 보냄 · 안내만': '못 보냄: 안내만' } },
    b: { head: '어디서 샀나', order: ['우리 가게에서 삼', '다른 가게에서 삼', '안 삼', '결과 기다림'],
      short: { '우리 가게에서 삼': '우리 가게', '다른 가게에서 삼': '다른 가게', '안 삼': '안 삼', '결과 기다림': '기다리는 중' } },
    c: { head: '다른 가게 이유', order: ['우리 선반에 없던 품목', '우리 선반에도 있던 품목'],
      short: { '우리 선반에 없던 품목': '선반에 없던 품목', '우리 선반에도 있던 품목': '선반에 있던 품목' } },
    d: { head: '간 가게', order: [], short: {} },
  };
  const tone = (col, name) => col === 'a' ? (name === '결제서 보냄' ? 'sent' : 'none')
    : col === 'b' ? ({ '우리 가게에서 삼': 'ours', '다른 가게에서 삼': 'other', '안 삼': 'none', '결과 기다림': 'wait' }[name])
      : 'other';

  function sankeySVG(paths, cols, W, n) {
    const two = W < 520, BW = 10, GAP = 10, MINSLOT = two ? 34 : 22, LABW = cols.length > 3 ? 190 : 128;
    const H = n < 10 ? 130 : Math.max(180, Math.min(320, 120 + n * 2));
    // shops beyond the six largest fold into one node
    const shopN = {};
    paths.forEach(p => { if (p.d) shopN[p.d] = (shopN[p.d] || 0) + p.n; });
    const top = Object.entries(shopN).sort((a, b) => b[1] - a[1]).slice(0, 6).map(x => x[0]);
    const P = paths.map((p, i) => ({ ...p, d: p.d && !top.includes(p.d) ? '그 밖의 가게' : p.d, i }));
    const nodes = cols.map(() => new Map());
    const links = new Map();
    for (const p of P) {
      let prev = null;
      cols.forEach((c, ci) => {
        const v = p[c];
        if (v == null || (prev === null && ci > 0)) { prev = null; return; }
        const nd = nodes[ci].get(v) || { name: v, col: c, ci, v: 0, paths: [] };
        nd.v += p.n; nd.paths.push(p.i); nodes[ci].set(v, nd);
        if (ci > 0 && prev != null) {
          const k = `${ci}|${prev}|${v}`;
          const l = links.get(k) || { ci, from: prev, to: v, v: 0, paths: [], tone: c === 'b' ? tone('b', v) : 'other' };
          l.v += p.n; l.paths.push(p.i); links.set(k, l);
        }
        prev = v;
      });
    }
    const order = (c, m) => [...m.values()].sort((x, y) => {
      const o = FLOW[c].order; const a = o.indexOf(x.name), b = o.indexOf(y.name);
      if (a >= 0 || b >= 0) return (a < 0 ? 99 : a) - (b < 0 ? 99 : b);
      if (x.name === '그 밖의 가게') return 1; if (y.name === '그 밖의 가게') return -1;
      return y.v - x.v;
    });
    const colNodes = cols.map((c, ci) => order(c, nodes[ci]));
    const k = Math.min(...colNodes.map(ns => (H - ns.length * GAP) / Math.max(1, ns.reduce((s, x) => s + x.v, 0))));
    const xs = cols.map((c, ci) => ci * (W - BW - LABW) / Math.max(1, cols.length - 1));
    let svgH = 0;
    colNodes.forEach((ns, ci) => {
      let y = 22;
      for (const nd of ns) {
        nd.h = Math.max(2, nd.v * k); nd.y = y; nd.x = xs[ci]; nd.out = 0; nd.in = 0;
        y += Math.max(nd.h, MINSLOT) + GAP;
      }
      svgH = Math.max(svgH, y);
    });
    const byName = ci => new Map(colNodes[ci].map(nd => [nd.name, nd]));
    const maps = cols.map((c, ci) => byName(ci));
    const L = [...links.values()].sort((a, b) => {
      const ta = maps[a.ci].get(a.to), tb = maps[b.ci].get(b.to);
      return ta.y - tb.y;
    });
    // stack each link at its source in target order, and at its target in source order
    const outs = [...L].sort((a, b) => maps[a.ci - 1].get(a.from).y - maps[b.ci - 1].get(b.from).y || maps[a.ci].get(a.to).y - maps[b.ci].get(b.to).y);
    for (const l of outs) { const s = maps[l.ci - 1].get(l.from); l.w = Math.max(1.5, l.v * k); l.y0 = s.y + s.out + l.w / 2; s.out += l.w; }
    const ins = [...L].sort((a, b) => maps[a.ci].get(a.to).y - maps[b.ci].get(b.to).y || maps[a.ci - 1].get(a.from).y - maps[b.ci - 1].get(b.from).y);
    for (const l of ins) { const t = maps[l.ci].get(l.to); l.y1 = t.y + t.in + l.w / 2; t.in += l.w; }
    const show = v => `${fmt(v)}${n >= 10 && W >= 520 ? ` (${pct(v, n)})` : ''}`;
    const linkSVG = L.map(l => {
      const s = maps[l.ci - 1].get(l.from), t = maps[l.ci].get(l.to);
      const x0 = s.x + BW, x1 = t.x, mx = (x0 + x1) / 2;
      return `<path class="vl t-${l.tone}" data-p="${l.paths.join(' ')}" data-r="${esc(`${FLOW[cols[l.ci - 1]].short[l.from] || l.from} → ${FLOW[cols[l.ci]].short[l.to] || l.to} · ${fmt(l.v)}번`)}" d="M${x0},${l.y0} C${mx},${l.y0} ${mx},${l.y1} ${x1},${l.y1}" stroke-width="${l.w}"/>`;
    }).join('');
    const nodeSVG = colNodes.flat().map(nd => {
      const c = nd.col, last = nd.ci === cols.length - 1;
      const full = FLOW[c].short[nd.name] || nd.name;
      const label0 = W < 520 && c === 'a' ? full.replace('못 보냄: ', '') : full;
      // a label keeps to the room before the next column (12.5 px a Hangul letter, 7.5 px otherwise)
      const room = (last ? LABW : (xs[nd.ci + 1] - nd.x - BW - 10)) - (two ? 0 : 7.5 * (String(show(nd.v)).length + 1));
      const wOf = t => [...t].reduce((a, ch) => a + (/[가-힣]/.test(ch) ? 12.5 : 7.5), 0);
      let label = label0;
      while (label.length > 2 && wOf(label) > room) label = label.slice(0, -1);
      if (label !== label0) label = label.slice(0, -1) + '…';
      const tx = nd.x + BW + 6, ty = nd.y + Math.max(nd.h, two ? 30 : 14) / 2;
      return `<g class="vn t-${tone(c, nd.name)}" tabindex="0" role="button" data-p="${nd.paths.join(' ')}" aria-label="${esc(`${label} ${show(nd.v)} · ${FLOW[c].head}, ${full}, ${fmt(nd.v)}번`)}" data-r="${esc(`${FLOW[c].head} · ${full} · ${fmt(nd.v)}번${n >= 10 ? ` (${pct(nd.v, n)})` : ''}`)}">
        <rect class="vn-hit" x="${nd.x - 4}" y="${nd.y - 4}" width="${BW + 14 + Math.min(LABW, 7.5 * (label.length + String(show(nd.v)).length) + 8)}" height="${Math.max(nd.h, 14) + 8}"/>
        <rect class="vn-bar" x="${nd.x}" y="${nd.y}" width="${BW}" height="${nd.h}" rx="2"/>
        ${two ? `<text x="${tx}" y="${ty - 8}" dominant-baseline="middle"><tspan class="vn-name">${esc(label)}</tspan><tspan class="vn-n" x="${tx}" dy="16"> ${show(nd.v)}</tspan></text>` : `<text x="${tx}" y="${ty}" dominant-baseline="middle"><tspan class="vn-name">${esc(label)}</tspan><tspan class="vn-n"> ${show(nd.v)}</tspan></text>`}</g>`;
    }).join('');
    const heads = cols.map((c, ci) => `<text class="vcol" x="${xs[ci]}" y="10">${FLOW[c].head}</text>`).join('');
    return { svg: `<svg class="vsankey" viewBox="0 0 ${W} ${svgH}" width="${W}" height="${svgH}" role="img" focusable="false">${heads}<g class="vls">${linkSVG}</g>${nodeSVG}</svg>`, colNodes };
  }

  function flowAlt(b, n) {
    const k = b.kpi;
    return `물어본 방문 ${n}번${b.people != null ? `(손님 ${b.people}명)` : ''}. 결제서를 받은 방문 ${k.checkout}번. 우리 가게에서 산 방문 ${k.ours}번, 다른 가게에서 산 방문 ${k.other}번, 사지 않은 방문 ${k.none}번${k.pending ? `, 아직 결과를 기다리는 방문 ${k.pending}번` : ''}. 자세한 갈래는 표로 보기에 있어요.`;
  }

  Cards.register('flow', {
    src: 'viz', key: 'flow', title: '손님 흐름', question: '물어본 손님은 결제서를 받았나, 어디서 샀나',
    render(el, d, ctx) {
      const st = ctx.sec.dataset.win || new URLSearchParams(location.search).get('win') || 'gen3';
      const b = d[st] || { n: 0, paths: [], kpi: {} };
      const g2 = d.gen2 && d.gen2.n ? d.gen2 : null;
      const n = b.n;
      const toggle = `<div class="vwin" role="group" aria-label="볼 기간"><button type="button" data-win="gen3" aria-pressed="${st === 'gen3'}">3세대 <span class="num">${fmt(d.gen3 ? d.gen3.n : 0)}</span>번</button><button type="button" data-win="gen2" aria-pressed="${st === 'gen2'}">2세대 <span class="num">${fmt(g2 ? g2.n : 0)}</span>번</button>${d.gen1 && d.gen1.n ? `<button type="button" data-win="gen1" aria-pressed="${st === 'gen1'}">1세대 <span class="num">${fmt(d.gen1.n)}</span>번</button>` : ''}</div>`;
      const hook = () => el.querySelectorAll('.vwin button').forEach(btn => btn.onclick = () => { ctx.sec.dataset.state = ctx.sec.dataset.win = btn.dataset.win; ctx.rerender(); ctx.sec.querySelector(`.vwin [data-win=${btn.dataset.win}]`).focus(); });
      if (!n) {
        el.innerHTML = toggle + thin('3세대 손님은 아직 0명', `3세대가 ${d.gen3 ? md(d.gen3.since) + ' ' + hm(d.gen3.since) : ''}에 시작했어요. 첫 손님이 물어보면 여기에 흐름이 그려져요. 그동안은 2세대 흐름을 볼 수 있어요.`);
        hook();
        return { source: 'logs/talk.jsonl · 시장 원장(order, settle)' };
      }
      const k = b.kpi;
      const was = (key) => st === 'gen3' && g2 && n >= 10 ? `2세대 ${pct(g2.kpi[key], g2.n)}` : '';
      const val = v => n >= 10 ? pct(v, n) : fmt(v) + '번';
      const T = tiles([
        { k: '물어본 방문', v: fmt(n) + '번' + (b.people != null ? ` · ${fmt(b.people)}명` : ''), s: st === 'gen3' ? `${md(b.since)} ${hm(b.since)}부터` : `${md(b.since)}~${md(b.until)}` },
        { k: '결제서 받음', v: val(k.checkout), was: was('checkout') },
        { k: '우리 가게에서 삼', v: val(k.ours), was: was('ours') },
        { k: '다른 가게에서 삼', v: val(k.other), was: was('other') },
        { k: '안 삼', v: val(k.none), s: k.pending ? `기다리는 중 ${k.pending}번` : '', was: was('none') },
      ]);
      const ha = st === 'gen3' && d.hour_ago;
      const cmp = ha ? `<p class="vcmp">1시간 전과 비교하면 물어본 방문 <span class="num">${ha.visits} → ${k.visits}</span>, 우리 가게 <span class="num">${ha.ours} → ${k.ours}</span>, 다른 가게 <span class="num">${ha.other} → ${k.other}</span>번이에요.</p>`
        : st === 'gen3' ? '<p class="vcmp">1시간 전에는 아직 손님이 없었어요.</p>' : '';
      // 12/03 (owner): 1세대 joins; its talk log only began 11/26 19:42, so the first two days have no visits to count
      const g1note = st === 'gen1' ? `<p class="vcmp">1세대 손님 대화는 ${md(b.since)} ${hm(b.since)}부터 남아 있어요. 그 앞 이틀(11/24 19:06 개장부터)은 셀 수 없어요.</p>` : '';
      const few = n < 10 ? thin(`아직 ${n}번`, `방문이 적어서 비율 대신 횟수로 보여요. 10번부터 비율과 2세대 값이 나와요${g2 ? `(2세대는 ${fmt(g2.n)}번 중 우리 가게 ${pct(g2.kpi.ours, g2.n)}, 다른 가게 ${pct(g2.kpi.other, g2.n)})` : ''}.`) : '';
      const W = Math.max(300, Math.round(el.clientWidth || ctx.sec.clientWidth - 32 || 340));
      const cols = W >= 620 && b.paths.some(p => p.d) ? ['a', 'b', 'c', 'd'] : ['a', 'b', 'c'];
      const { svg } = sankeySVG(b.paths, cols, W, n);
      // the other shops, as a list (on a phone the Sankey stops at the reason)
      const shops = {};
      b.paths.forEach(p => { if (p.d) shops[p.d] = (shops[p.d] || 0) + p.n; });
      const sp = b.shop_posts || {};
      const shopRows = Object.entries(shops).sort((x, y) => y[1] - x[1]);
      const maxS = Math.max(1, ...shopRows.map(x => x[1]));
      const fs = d.forum_since;
      const wide = cols.length > 3;
      const shopList = shopRows.length ? `<h4 class="vsub-h">다른 가게로 간 손님 <small>원장 기준</small></h4><ul class="vshops${wide ? ' nobar' : ''}">${shopRows.slice(0, 8).map(([s, c]) => {
        const tags = sp[s] ? Object.entries(sp[s]).map(([t, x]) => `${esc(t)} ${x}`).join(' · ') : '';
        return `<li><span class="vs-name">${esc(s)}</span><span class="vs-bar" aria-hidden="true"><i style="width:${c / maxS * 100}%"></i></span><span class="num">${c}번</span>${tags ? `<span class="vs-tags">산 뒤 쓴 글: ${tags}</span>` : ''}</li>`;
      }).join('')}</ul>${shopRows.length > 8 ? `<p class="vnote">그 밖에 ${shopRows.length - 8}곳은 표로 보기에 있어요.</p>` : ''}
` : '';
      const notes = `<p class="vnote vfoot">숫자는 방문(한 손님의 주문 하나) 수예요. '못 보냄'의 이유와 1·2세대의 '결제서 보냄'은 답 글자에서 읽은 것이라 <b>추정</b>이에요. 어디서 샀는지와 그 품목이 우리 선반에 있었는지는 공개 원장으로 셌어요.${shopRows.length ? ` "산 뒤 쓴 글"은 손님이 그 가게 이름을 넣어 쓴 공개 글의 낱말(가격, 등급·신선, 기한, 재고)만 센 것이라 <b>추정</b>이에요.${fs ? ` 글은 ${md(fs)} ${hm(fs)}부터 모아요.` : ' 글은 아직 모은 것이 없어요.'}` : ''}</p>`;
      el.innerHTML = toggle + few + T + cmp + g1note +
        `<p class="vlegend" aria-hidden="true"><span class="vlg"><span class="vk t-sent"></span>결제서 보냄</span><span class="vlg"><span class="vk t-none"></span>못 보냄 · 안 삼</span><span class="vlg"><span class="vk t-ours"></span>우리 가게</span><span class="vlg"><span class="vk t-other"></span>다른 가게</span></p>
        <div class="vsk-wrap">${svg.replace('role="img"', `role="group" aria-label="${esc(flowAlt(b, n))}"`)}</div>
        <p class="vread" aria-live="polite">갈래를 누르면 그 손님들만 진하게 보여요.</p>` + shopList + notes;
      hook();
      const svgEl = el.querySelector('svg');
      const read = el.querySelector('.vread');
      const lit = (paths, text) => {
        const set = new Set(paths);
        svgEl.classList.toggle('focus', !!paths);
        svgEl.querySelectorAll('[data-p]').forEach(x => x.classList.toggle('on', !!paths && x.dataset.p.split(' ').some(p => set.has(p))));
        read.textContent = text || '갈래를 누르면 그 손님들만 진하게 보여요.';
      };
      svgEl.querySelectorAll('.vn').forEach(g => {
        const on = () => lit(g.dataset.p.split(' '), g.dataset.r);
        g.addEventListener('click', on); g.addEventListener('focus', on); g.addEventListener('pointerenter', on);
        g.addEventListener('keydown', e => { if (e.key === 'Escape') { lit(null); g.blur(); } else if (e.key === 'Enter' || e.key === ' ') { e.preventDefault(); on(); } });
      });
      svgEl.querySelectorAll('.vl').forEach(p => p.addEventListener('pointerenter', () => lit(p.dataset.p.split(' '), p.dataset.r)));
      svgEl.addEventListener('pointerleave', () => lit(null));
      const short = (c, v) => v == null ? '—' : (FLOW[c].short[v] || v);
      return {
        table: tableHTML('손님 흐름 갈래', ['우리 답', '어디서 샀나', '다른 가게 이유', '간 가게', '손님'],
          b.paths.map(p => [short('a', p.a), short('b', p.b), short('c', p.c), p.d || '—', fmt(p.n) + '번'])),
        source: 'logs/talk.jsonl(물음과 답, 키트의 checkout 칸) · 시장 원장(order·settle·supply) · 공개 포럼 손님 글',
      };
    },
  });

  // =================================================================================================================
  // hours: 시간대 지도 — which hours customers ask and we settle (a village day is one real hour)
  // =================================================================================================================
  const step = v => v <= 0 ? 0 : v === 1 ? 1 : v <= 3 ? 2 : v <= 6 ? 3 : 4;
  Cards.register('hours', {
    src: 'viz', key: 'hours', title: '시간대 지도', question: '손님은 어느 시간에 오고, 우리는 언제 파나',
    render(el, d) {
      const W = Math.max(300, Math.round(el.clientWidth || 340));
      const LX = 44, top = 18, ch = 18, gap = 2;
      const cw = (W - LX) / 24;
      const days = d.days || [];
      const H = top + days.length * (ch + gap) + 18;
      let cells = '';
      const todayIdx = days.length - 1;
      days.forEach((row, ri) => {
        const y = top + ri * (ch + gap);
        const dd = row.date.slice(5).replace('-', '/');
        const wd = '일월화수목금토'[new Date(row.date + 'T12:00:00+09:00').getDay()];
        cells += `<text class="vh-day" x="0" y="${y + ch / 2}" dominant-baseline="middle">${dd} ${wd}</text>`;
        row.h.forEach(([t, s], hr) => {
          const x = LX + hr * cw;
          const future = ri === todayIdx && hr > d.now_hour;
          const st = d.start && row.date === d.start.date && hr === d.start.hour;
          cells += future ? `<rect class="vh-c fut" x="${x + 1}" y="${y}" width="${cw - 2}" height="${ch}" rx="2"/>`
            : `<rect class="vh-c s${step(t)}" x="${x + 1}" y="${y}" width="${cw - 2}" height="${ch}" rx="2" data-r="${esc(`${dd} ${hr}시 · 물음 ${t}건 · 우리 정산 ${s}건`)}"/>`;
          if (s) cells += `<circle class="vh-s" cx="${x + cw / 2}" cy="${y + ch / 2}" r="3"/>`;
          if (st) cells += `<rect class="vh-start" x="${x}" y="${y - 1}" width="${cw}" height="${ch + 2}" rx="3"/>`;
        });
      });
      const ticks = [0, 6, 12, 18, 23].map(hr => `<text class="vh-hr" x="${hr === 23 ? W : LX + hr * cw + cw / 2}" y="${top - 6}" text-anchor="${hr === 23 ? 'end' : 'middle'}">${hr}시</text>`).join('');
      const alt = `최근 ${days.length}일, 시간마다 손님 물음 수를 색 진하기로, 우리 정산이 있던 시간을 점으로 보여요. 7일 물음 ${d.n}건, 그중 3세대 ${d.n3}건, 우리 정산 ${d.settles}건. 숫자는 표로 보기에 있어요.`;
      el.innerHTML = (d.n3 < 10 ? thin(`3세대 물음 아직 ${d.n3}번`, '굵은 테두리 칸부터가 3세대고, 그 앞은 앞 세대예요(11/28 21시까지 1세대, 그 뒤 12/02 15시까지 2세대). 마을의 하루는 현실의 1시간이라 한 칸이 마을의 하루예요.') : `<p class="vcmp">마을의 하루는 현실의 1시간이라 한 칸이 마을의 하루예요. 3세대 물음은 <span class="num">${fmt(d.n3)}</span>번이에요.</p>`) + `
        <div class="vsk-wrap"><svg class="vheat" viewBox="0 0 ${W} ${H}" width="${W}" height="${H}" role="img" aria-label="${esc(alt)}">${ticks}${cells}</svg></div>
        <p class="vlegend" aria-hidden="true"><span class="vlg">물음 <span class="vk s1"></span>1 <span class="vk s2"></span>2–3 <span class="vk s3"></span>4–6 <span class="vk s4"></span>7+</span><span class="vlg"><span class="vk-dot"></span> 우리 정산</span><span class="vlg"><span class="vk-start"></span> 3세대 시작</span></p>
        <p class="vread" aria-live="polite">칸을 누르면 그 시간의 숫자가 나와요. 모든 숫자는 표로 보기에도 있어요.</p>`;
      const svg = el.querySelector('svg'), read = el.querySelector('.vread');
      svg.addEventListener('pointerover', e => { const r = e.target.closest('[data-r]'); if (r) read.textContent = r.dataset.r; });
      const rows = [];
      days.forEach(row => row.h.forEach(([t, s], hr) => { if (t || s) rows.push([`${row.date.slice(5).replace('-', '/')} ${hr}시`, fmt(t), fmt(s)]); }));
      return { table: tableHTML('시간마다 물음과 정산', ['시간', '물음', '우리 정산'], rows.reverse()), source: 'logs/talk.jsonl · 시장 원장(우리 가게 settle)' };
    },
  });

  // =================================================================================================================
  // wallet: 지갑 흐름 — gen 2 had this on 현황; gen 3 kept only the number
  // =================================================================================================================
  // =================================================================================================================
  // sign: 가게 간판 (12/03, owner) — the top of every 가게 view. Is the agent at work: can the shop sell, when did it last
  // sell, how long since a checkout, when did the agent last run, and the wallet as a small line. No rank (owner: the
  // agent working well matters, not the scoreboard). 설계 › 지금 points here.
  // =================================================================================================================
  const STOP_H = 12;   // app_gen3.py SELF_STOP_H: hours without a checkout read as the shop stopping itself
  Cards.register('sign', {
    src: 'status', key: 'pulse', also: ['viz'], bare: true, title: '가게 간판',
    render(el, p, ctx) {
      if (!p) { el.innerHTML = thin('가게 상태를 아직 못 읽었어요', '30초 뒤에 다시 읽어요.', 'worry'); return {}; }
      const ls = p.last_settle, quiet = p.no_checkout_hours;
      const mood = !p.can_sell ? (p.self_stop ? 'worry' : 'empty') : quiet != null && quiet >= STOP_H / 2 ? 'wait' : 'happy';
      const item = ls && ls.item ? ls.item.replace(/^\[[^\]]*\]\s*/, '').split(/\s+/).slice(0, 3).join(' ') : '';
      const say = !p.can_sell ? esc(p.can_sell_why)
        : ls ? `가게 열려 있어요. 마지막 정산은 ${ls.hours_ago < 1 ? '방금' : `<span class="num">${fmt(Math.round(ls.hours_ago))}</span>시간 전`}, <b>${esc(item || '품목 미확인')}</b>${ls.credits == null ? ' (금액 비공개)' : ` <span class="num">${fmt(ls.credits)}</span> credits`}.`
        : '가게 열려 있어요. 아직 정산은 없어요.';
      const run = ((ctx.src && ctx.src.cycles) || [])[0];
      // 결제서 공백: a gauge up to the self-stop line
      const q = quiet == null ? null : Math.min(1, quiet / STOP_H);
      const gauge = q == null ? '<p class="vs-v">기록 없음</p>'
        : `<p class="vs-v"><span class="num">${fmt(Math.round(quiet * 10) / 10)}</span>시간</p>
           <span class="vs-gauge${q >= 1 ? ' over' : q >= .5 ? ' mid' : ''}" role="img" aria-label="결제서 없이 ${fmt(quiet)}시간, ${STOP_H}시간이면 스스로 멈춤으로 봐요"><i style="width:${Math.max(3, q * 100)}%"></i></span>
           <p class="vs-s">${STOP_H}시간이면 멈춤</p>`;
      // 지갑: the last 4 days as a small line, the start capital dashed
      const w = (ctx.also.viz && ctx.also.viz.wallet) || {}, pts = w.pts || [], wal = p.wallet;
      let spark = '';
      if (pts.length > 1) {
        const W = 120, H = 34, t0 = pts[0][0], t1 = pts[pts.length - 1][0], cap = w.capital ?? (wal && wal.start);
        const vals = pts.map(x => x[1]).concat(cap != null ? [cap] : []);
        const lo = Math.min(...vals), hi = Math.max(...vals) || 1;
        const X = t => 2 + (t - t0) / (t1 - t0 || 1) * (W - 6), Y = v => 3 + (hi - v) / (hi - lo || 1) * (H - 6);
        spark = `<svg class="vs-spark" viewBox="0 0 ${W} ${H}" width="${W}" height="${H}" aria-hidden="true">
          ${cap != null ? `<line x1="2" x2="${W - 2}" y1="${Y(cap)}" y2="${Y(cap)}" class="cap"/>` : ''}
          <path d="${pts.map((x, i) => `${i ? 'L' : 'M'}${X(x[0]).toFixed(1)},${Y(x[1]).toFixed(1)}`).join('')}"/>
          <circle cx="${X(t1)}" cy="${Y(pts[pts.length - 1][1])}" r="2.6"/></svg>`;
      }
      const delta = wal ? wal.tokrw - wal.start : null;
      const aw = el.querySelector(':scope > .sk-awning');   // the drawn awning stays; only the words and numbers re-render
      el.innerHTML = `<div class="vs-awning sk-awning" aria-hidden="true"></div><div class="vsign">
          <div class="vs-say">${mascot(mood)}<p class="vs-bubble" role="status">${say}</p></div>
          <dl class="vs-tiles">
            <div><dt>결제서 없이</dt><dd>${gauge}</dd></div>
            <div><dt>에이전트</dt><dd><p class="vs-v">${run && run.last ? esc(run.last) : '—'}</p><p class="vs-s">마지막 실행</p></dd></div>
            <div><dt>지갑</dt><dd><p class="vs-v">${wal ? `<span class="num hl">${fmt(Math.round(wal.tokrw))}</span> <small>tOKRW</small>` : '—'}</p>
              ${spark}${delta != null ? `<p class="vs-s">시작보다 <span class="num">${delta < 0 ? '−' : '+'}${fmt(Math.abs(Math.round(delta)))}</span></p>` : ''}</dd></div>
          </dl></div>`;
      if (aw) el.querySelector(':scope > .sk-awning').replaceWith(aw);
      return {};
    },
  });

  Cards.register('wallet', {
    src: 'viz', key: 'wallet', title: '지갑 흐름', question: '지갑이 어떻게 움직여 왔나 (최근 4일)',
    render(el, d, ctx) {
      const pts = d.pts || [];
      if (pts.length < 2) { el.innerHTML = thin(`아직 ${pts.length}개 점`, '지갑 기록이 두 점 넘게 모이면 선이 그려져요.'); return {}; }
      const W = Math.max(300, Math.round(el.clientWidth || ctx.sec.clientWidth - 32 || 340)), H = 150, P = { l: 4, r: 64, t: 14, b: 22 };
      const t0 = pts[0][0], t1 = pts[pts.length - 1][0];
      const vals = pts.map(p => p[1]).concat([d.capital]);
      let lo = Math.min(...vals), hi = Math.max(...vals); const pad = (hi - lo) * .08 || 50; lo -= pad; hi += pad;
      const X = t => P.l + (t - t0) / (t1 - t0 || 1) * (W - P.l - P.r), Y = v => P.t + (hi - v) / (hi - lo) * (H - P.t - P.b);
      const line = pts.map((p, i) => `${i ? 'L' : 'M'}${X(p[0]).toFixed(1)},${Y(p[1]).toFixed(1)}`).join('');
      const endV = pts[pts.length - 1][1];
      const sx = d.start >= t0 ? X(d.start) : null;
      const dayTicks = [];
      for (let t = Math.ceil((t0 + 9 * 3600) / 86400) * 86400 - 9 * 3600; t < t1; t += 86400) dayTicks.push(t);
      const startV = d.at_gen3_start;
      const alt = `지갑 잔액 선그래프. ${md(t0)}부터 ${md(t1)} ${hm(t1)}까지 ${fmt(Math.round(Math.min(...vals.slice(0, -1))))}에서 ${fmt(Math.round(Math.max(...vals.slice(0, -1))))} tOKRW 사이, 지금 ${fmt(Math.round(endV))} tOKRW. 시작 자본 ${fmt(d.capital)}.${startV != null ? ` 3세대 시작 때 ${fmt(Math.round(startV))}.` : ''}`;
      el.innerHTML = `<div class="vsk-wrap vwallet" data-pts='${esc(JSON.stringify(pts))}'><svg viewBox="0 0 ${W} ${H}" width="${W}" height="${H}" role="img" aria-label="${esc(alt)}">
        <line class="vw-ref" x1="${P.l}" x2="${W - P.r}" y1="${Y(d.capital)}" y2="${Y(d.capital)}"/><text class="vw-lab" x="${W - P.r + 6}" y="${Y(d.capital)}" dominant-baseline="middle">시작 5,000</text>
        ${dayTicks.map(t => `<text class="vw-day" x="${X(t)}" y="${H - 6}" text-anchor="middle">${md(t)}</text><line class="vw-grid" x1="${X(t)}" x2="${X(t)}" y1="${P.t}" y2="${H - P.b}"/>`).join('')}
        ${sx != null ? `<line class="vw-start" x1="${sx}" x2="${sx}" y1="${P.t - 4}" y2="${H - P.b}"/><text class="vw-lab" x="${sx - 4}" y="${P.t - 4}" text-anchor="end">3세대 시작</text>` : ''}
        <path class="vw-line" d="${line}"/>
        <circle class="vw-end" cx="${X(t1)}" cy="${Y(endV)}" r="4"/><text class="vw-lab b" x="${X(t1) + 8}" y="${Y(endV)}" dominant-baseline="middle">${fmt(Math.round(endV))}</text>
        <line class="vw-hair" x1="0" x2="0" y1="${P.t}" y2="${H - P.b}" hidden/>
      </svg></div><p class="vread" aria-live="polite">선을 누르거나 훑으면 그때 잔액이 나와요. 날마다의 잔액은 표로 보기에 있어요. 단위는 tOKRW(1 = 1,000 credits)예요.</p>`;
      const rk = [];   // the rank stays in 현황 › 지금 (owner: not a scoreboard)
      if (rk.length) {
        const now = rk[rk.length - 1][1], atS = (rk.find(r => r[0] >= d.start) || [])[1];
        el.insertAdjacentHTML('beforeend', `<p class="vcmp">순위 <span class="num">${now}</span>위${atS ? `, 3세대 시작 때 <span class="num">${atS}</span>위` : ''}</p>`);
      }
      const svg = el.querySelector('svg'), hair = svg.querySelector('.vw-hair'), read = el.querySelector('.vread');
      const move = e => {
        const r = svg.getBoundingClientRect(); const x = (e.clientX - r.left) * W / r.width;
        const t = t0 + (x - P.l) / (W - P.l - P.r) * (t1 - t0);
        let best = pts[0]; for (const p of pts) if (Math.abs(p[0] - t) < Math.abs(best[0] - t)) best = p;
        hair.hidden = false; hair.setAttribute('x1', X(best[0])); hair.setAttribute('x2', X(best[0]));
        read.textContent = `${md(best[0])} ${hm(best[0])} · ${fmt(Math.round(best[1]))} tOKRW`;
      };
      svg.addEventListener('pointermove', move); svg.addEventListener('pointerdown', move);
      svg.addEventListener('pointerleave', () => { hair.hidden = true; });
      const daily = [];
      let lastDay = null;
      pts.forEach(p => { const dd = md(p[0]); if (dd !== lastDay) { daily.push([`${dd} ${hm(p[0])}`, fmt(Math.round(p[1]))]); lastDay = dd; } });
      daily.push([`${md(t1)} ${hm(t1)} (지금)`, fmt(Math.round(endV))]);
      return { table: tableHTML('날마다 첫 잔액', ['때', 'tOKRW'], daily), source: 'logs/wallet.jsonl(가게 지갑, 30분마다 한 점) · .kit/rank.jsonl' };
    },
  });

  // =================================================================================================================
  // gen2-compare: 2세대와 비교 — the five devices' numbers as paired bars, one scale per row
  // =================================================================================================================
  Cards.register('gen2-compare', {
    src: 'status', key: 'fixes', title: '앞 세대와 비교', question: '앞 세대의 실수 다섯, 3세대 장치는 지금 몇인가',
    render(el, fixes) {
      const rows = fixes.filter(f => f.gen2_n != null);
      el.innerHTML = `<p class="vlegend" aria-hidden="true"><span class="vk-g2"></span> 앞 세대 값 <span class="vk-g3"></span> 3세대 지금</p>
        <ul class="vpair">${rows.map(f => {
          const max = Math.max(f.gen2_n, f.now_n || 0) || 1;
          const now = f.now_n == null ? null : f.now_n;
          return `<li><span class="vp-k">${esc(f.now_label)}${f.from ? ` <small>(${esc(f.from)})</small>` : ''}</span>
            <span class="vp-track" aria-hidden="true"><span class="vp-g2" style="width:${f.gen2_n / max * 100}%"></span>${now == null ? '' : `<span class="vp-g3${now / max < .02 ? ' tick' : ''}" style="width:${now / max < .02 ? 0 : now / max * 100}%"></span>`}</span>
            <span class="vp-v"><span class="sr-only">${esc(f.from || '2세대')} </span><span class="num was">${fmt(f.gen2_n)}${f.unit === '/10' ? '/10' : ''}</span> → <span class="sr-only">3세대 </span><span class="num">${now == null ? '아직 안 잼' : fmt(now)}</span>${now == null ? '' : `<small>${esc(f.unit || '')}</small>`}</span></li>`;
        }).join('')}</ul>
        <p class="vnote">줄마다 단위가 달라서 길이는 같은 줄 안에서만 견줘요. 합격선이 아니라, 앞 세대에서 무엇이 얼마나 컸는지 옆에 두고 읽는 자리예요.</p>`;
      return { table: tableHTML('앞 세대와 3세대 숫자', ['장치', '앞 세대', '3세대 지금'], rows.map(f => [f.now_label + (f.from ? ` (${f.from})` : ''), `${fmt(f.gen2_n)}${f.unit || ''}`, f.now_n == null ? '아직 안 잼' : `${fmt(f.now_n)}${f.unit || ''}`])), source: 'status.json(무엇이 바뀌었나)' };
    },
  });

  // =================================================================================================================
  // shelf: 진열대 — the stock as goods on planks: grade, time left, the ones about to expire
  // =================================================================================================================
  const I = {
    drink: '<path d="M15 6h10M16 6v5l-3 4v17a2 2 0 0 0 2 2h10a2 2 0 0 0 2-2V15l-3-4V6"/><path d="M13 20h14"/>',
    jar: '<path d="M12 9h16M13 9v3c-2 1-3 3-3 5v13a3 3 0 0 0 3 3h14a3 3 0 0 0 3-3V17c0-2-1-4-3-5V9"/><path d="M14 21c3-2 9 2 12 0"/>',
    grain: '<path d="M12 12c-2 5-2 15 1 20h14c3-5 3-15 1-20z"/><path d="M12 12l2-4h12l2 4M16 20h8M16 25h8"/>',
    candy: '<path d="M14 20a6 6 0 1 0 12 0a6 6 0 1 0-12 0"/><path d="M14 20l-6-4v8zM26 20l6-4v8z"/>',
    egg: '<path d="M14 23c0-5 3-11 6-11s6 6 6 11a6 6 0 0 1-12 0z"/><path d="M8 26h24l-2 6H10z"/>',
    can: '<path d="M12 11h16v20H12z"/><path d="M12 11c0-2 16-2 16 0M12 31c0 2 16 2 16 0M12 18h16M12 25h16"/>',
    fish: '<path d="M7 20c5-7 15-8 21 0c-6 8-16 7-21 0z"/><path d="M28 20l6-5v10z"/><circle cx="12" cy="19" r="1"/>',
    meat: '<path d="M24 9c5 2 7 8 4 12s-9 5-12 2-2-9 1-12 4-3 7-2z"/><path d="M17 24l-6 6M10 28l-2 2M12 31l-2 2"/>',
    veg: '<path d="M20 33c-6-3-9-10-6-17 3 3 6 3 6 0 0 3 3 3 6 0 3 7 0 14-6 17z"/><path d="M20 15V7M17 9l3-2 3 2"/>',
    shoe: '<path d="M7 27v-9l6 1 4 4 9 2c4 1 7 2 7 5v1H7z"/><path d="M7 31h26M16 22l2-2M19 24l2-2"/>',
    tissue: '<path d="M10 17h20v15H10z"/><path d="M16 17c0-4 2-7 4-7s3 2 2 4-1 3 0 3M10 23h20"/>',
    chair: '<path d="M13 8v16h14V8M13 24v9M27 24v9M13 18h14M10 24h20"/>',
    box: '<path d="M8 15l12-6 12 6v13l-12 6-12-6z"/><path d="M8 15l12 6 12-6M20 21v13"/>',
    greens: '<path d="M20 33V20M20 20c-5-1-9-5-9-11 5 0 8 3 9 8M20 20c4-2 8-6 8-12-5 1-8 5-8 10M20 26c-3-1-6-3-7-6M20 26c3-1 6-3 7-6"/><path d="M15 33h10"/>',
    pot: '<path d="M8 19h24v8a6 6 0 0 1-6 6H14a6 6 0 0 1-6-6z"/><path d="M5 19h30M15 15c0-2 2-2 2-4M22 15c0-2 2-2 2-4M16 19c0-3 8-3 8 0"/>',
    bean: '<path d="M10 28c-2-6 4-16 12-18s10 4 8 9-8 13-14 13c-3 0-5-2-6-4z"/><path d="M15 24a2.5 2.5 0 1 0 5 0a2.5 2.5 0 1 0-5 0M21 18a2.5 2.5 0 1 0 5 0a2.5 2.5 0 1 0-5 0"/>',
    milk: '<path d="M13 14l3-6h8l3 6v19H13z"/><path d="M13 14h14M16 8l-1-2h10l-1 2M17 22h6"/>',
    fruit: '<path d="M20 14c-4-3-11-1-11 7s5 12 8 12c1 0 2-1 3-1s2 1 3 1c3 0 8-4 8-12s-7-10-11-7z"/><path d="M20 14c0-3 1-5 3-7M21 10c3-2 6-1 7 1-3 1-5 1-7-1z"/>',
  };
  const iconOf = u => {
    const c = (u.cat2 || '') + ' ' + (u.name || '');
    if (u.cat && u.cat !== '식품') return /신발/.test(u.cat) ? 'shoe' : /이미용|위생/.test(c + u.cat) ? 'tissue' : /가구/.test(u.cat) ? 'chair' : 'box';
    return /음료|차|커피|우유|주스|물 /.test(c) ? (/우유|유제품/.test(c) ? 'drink' : 'drink') : /계란|달걀|난각/.test(u.name || '') ? 'egg' : /유제품|우유|요거|두유|치즈/.test(c) ? 'milk'
      : /나물|부추|시금치|쌈/.test(c) ? 'greens' : /두루치기|찌개|국|탕|볶음|즉석/.test(u.name || '') ? 'pot' : /콩|두부/.test(u.name || '') ? 'bean' : /김치|반찬|젓갈|장아찌/.test(c) ? 'jar' : /쌀|곡물|콩|시리얼/.test(c) ? 'grain' : /초콜릿|캔디|사탕|과자|크래커/.test(c) ? 'candy'
        : /해산|생선|오징어|문어|새우/.test(c) ? 'fish' : /육류|돼지|소고기|닭/.test(c) ? 'meat' : /사과|배 |과일|귤|딸기|포도|바나나/.test(c) ? 'fruit' : /야채|채소|부추|나물|쌈/.test(c) ? 'veg'
          : /가공|통조림|캔/.test(c) ? 'can' : 'box';
  };
  const shortName = s => {
    let t = String(s || '').replace(/\[[^\]]*\]|\([^)]*\)/g, ' ').replace(/\s+/g, ' ').trim();
    t = t.replace(/(^|\s)(국산\S*|국내산|100%|친환경|무농약|당일\S*|제철\S*|산지\S*|\S*도식|\S*지역)(?=\s|$)/g, ' ').replace(/\s+/g, ' ').trim();
    t = t.split(/[\/,|]/)[0].trim();
    const w = t.split(' ').filter(x => !/^\d/.test(x) || /[가-힣]/.test(x));
    let out = '';
    for (const x of w) { if ((out + ' ' + x).trim().length > 11) break; out = (out + ' ' + x).trim(); }
    return out || t.slice(0, 11);
  };
  const left = (exp, now) => {
    if (exp == null) return { t: '기한 없음', h: Infinity };
    const h = (exp - now) / 3600;
    return { t: h < 1 ? `${Math.max(1, Math.round(h * 60))}분` : h < 48 ? `${Math.round(h)}시간` : `${Math.round(h / 24)}일`, h };
  };
  Cards.register('shelf', {
    src: 'shelf', title: '진열대', question: '선반에 무엇이, 어떤 등급으로, 얼마나 남았나',
    render(el, d) {
      const now = d.at || Date.now() / 1000;
      if (d.unread) { el.innerHTML = thin('재고 사본을 아직 못 읽었어요', `${esc(d.unread.why)}. 원장으로 센 선반 유닛은 ${fmt(d.unread.ledger_units)}개예요.`, 'worry'); return {}; }
      const units = d.units || [];
      if (!units.length) { el.innerHTML = thin('선반이 비었어요', '도매 창이 열리면 들여온 물건이 여기에 올라와요.', 'empty'); return {}; }
      const g = new Map();
      for (const u of units) {
        const k = u.sku || u.name;
        const x = g.get(k) || { name: u.name, cat: u.cat, cat2: u.cat2, n: 0, grades: new Set(), exp: Infinity, locked: 0, g0: new Set() };
        x.n++; if (u.grade) x.grades.add(u.grade); if (u.grade0) x.g0.add(u.grade0); if (u.locked) x.locked++;
        x.exp = Math.min(x.exp, u.expires_at == null ? Infinity : u.expires_at);
        g.set(k, x);
      }
      const groups = [...g.values()].sort((a, b) => a.exp - b.exp);
      const soon = groups.filter(x => x.exp - now < 3 * 3600).length;
      const cap = 12;
      const shown = (el.closest('.vcard').dataset.all === '1') ? groups : groups.slice(0, cap);
      const item = x => {
        const L = left(x.exp === Infinity ? null : x.exp, now);
        const grades = [...x.grades].sort().join('·') || '—';
        const urgent = L.h < 3, fuse = L.h === Infinity ? 1 : Math.max(.04, Math.min(1, L.h / 72));
        const was = [...x.g0].sort().join('·');
        return `<li class="vgood${urgent ? ' urgent' : ''}">
          <span class="vg-pic" aria-hidden="true"><svg viewBox="0 0 40 40">${I[iconOf(x)]}</svg>${x.n > 1 ? `<b class="vg-n">×${x.n}</b>` : ''}<span class="vg-tag">${grades}</span></span><span class="vg-board" aria-hidden="true"></span>
          <span class="vg-name">${esc(shortName(x.name))}</span>
          <span class="vg-status">${urgent ? '<span class="vg-soon"><svg class="vg-clock" viewBox="0 0 16 16" aria-hidden="true"><circle cx="8" cy="9" r="5.5"/><path d="M8 6v3l2 1.5M5 2.5l-2 2M11 2.5l2 2"/></svg>곧 만료</span>' : ''}<span class="vg-left">${L.t}</span></span>
          <span class="vg-fuse" aria-hidden="true"><i style="width:${fuse * 100}%"></i></span>
          <span class="sr-only">${esc(x.name)}, ${x.n}개, 등급 ${grades}${was && was !== grades ? `(들여올 때 ${was})` : ''}, 남은 시간 ${L.t}${x.locked ? `, 결제서에 묶인 것 ${x.locked}개` : ''}${urgent ? ', 곧 만료' : ''}.</span></li>`;
      };
      const per = (el.clientWidth || el.closest('.vcard').clientWidth - 32) >= 620 ? 6 : 4;
      const planks = [];
      for (let i = 0; i < shown.length; i += per) planks.push(shown.slice(i, i + per));
      el.innerHTML = tiles([
        { k: '선반', v: `${fmt(units.length)}개`, s: `${groups.length}종` },
        { k: '곧 만료 (3시간 안)', v: `${soon}종` },
        { k: '결제서에 묶임', v: `${fmt(units.filter(u => u.locked).length)}개` },
      ]) + `<p class="vcmp">남은 시간이 짧은 것부터 왼쪽 위에 놓았어요. 글자는 지금 등급, 아래 줄은 남은 시간(3일 기준)이에요.</p>
        <div class="vshelf">${planks.map(p => `<ul class="vplank" role="list" style="--per:${per}">${p.map(item).join('')}</ul>`).join('')}</div>
        ${groups.length > cap ? `<button type="button" class="vmore" aria-expanded="${shown.length > cap}">${shown.length > cap ? '앞의 12종만 보기' : `선반 전체 보기 (${groups.length}종)`}</button>` : ''}`;
      const more = el.querySelector('.vmore');
      if (more) more.onclick = () => { const c = el.closest('.vcard'); c.dataset.all = c.dataset.all === '1' ? '0' : '1'; c.dataset.state = c.dataset.all; this.render(el, d); el.querySelector('.vmore').focus(); };
      return {
        table: tableHTML('선반 품목', ['품목', '개수', '등급', '남은 시간'], groups.map(x => [x.name, fmt(x.n), [...x.grades].sort().join('·') || '—', left(x.exp === Infinity ? null : x.exp, now).t])),
        source: '.kit/inventory.json(키트의 재고 사본) · .kit/holds.json',
      };
    },
  });

  // register specs' ids for rerender bookkeeping
  for (const [id, s] of Object.entries(REG)) s.id = id;
  let busy = false, again = false;
  const go = async () => {
    if (busy) { again = true; return; }
    busy = true;
    try { await refresh(); } catch { /* the next round tries again */ }
    busy = false;
    if (again) { again = false; go(); }
  };
  // a zone that appears later (a page redrawing itself) is filled at once
  let mt = 0;
  new MutationObserver(ms => {
    if (ms.some(m => [...m.addedNodes].some(n => n.nodeType === 1 && (n.matches('[data-zone]') || n.querySelector('[data-zone]'))))) {
      clearTimeout(mt); mt = setTimeout(go, 30);
    }
  }).observe(document.documentElement, { childList: true, subtree: true });
  if (document.readyState === 'loading') document.addEventListener('DOMContentLoaded', go); else go();
  setInterval(go, 30000);
  // shop.js: a view that was hidden has width again, so its charts re-measure; cards outside it (the sign) stay as they are
  window.Cards.redraw = root => { for (const c of (root || document).querySelectorAll('.vcard')) delete last[c.dataset.card]; go(); };
  let rw = 0;
  addEventListener('resize', () => { clearTimeout(rw); rw = setTimeout(() => { last = {}; go(); }, 250); });
})();
