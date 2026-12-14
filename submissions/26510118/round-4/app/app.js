// app.js: the Kiro Select owner app (2026-12-14). Three parties in one page: the owner, the shop agent (the kit's
// chat) and Claude (claude -p on the VM, through app-data files). Data comes from app-data/view_*.json, which the
// root timer kiro-appview copies once a minute from the shop's records.
//
// What the page may do (and nothing else):
//   - chat with the shop (miniapp.chat, user "owner"),
//   - ask Claude (miniapp.save("claude_in")); Claude's words reach the shop only when the owner presses
//     [가게에 전달], as "Claude: ...",
//   - save an edited stock table (miniapp.save("stock_edit")) after showing the changed cells, then ask the shop to
//     import it (spec 4.3),
//   - send "승인 m-..." / "거절 m-..." for a pending meta request (spec 9.5).
'use strict';
const $ = id => document.getElementById(id);
const SHOP = 'Kiro Select 가구·가전';
const ME = 'owner';
const CLOSE = Date.parse('2026-12-14T23:59:00+09:00');
const ACTIONS = new Set(['forward_to_shop', 'open_stock_edit', 'approve', 'reject', 'ask_claude']);
const BUSY = '(the agent is busy; ask again)';   // what the kit writes when the agent gives no answer in 120 s
const VIEWS = ['report', 'stock', 'demand', 'proposals', 'orders', 'sales', 'supply', 'board', 'meta', 'tick', 'today', 'policy'];
// What each stock-table field changes in the shop (checked in the tools' code, 12/14): target and status go into the
// policy's restock_targets, which shop_supply buys to; expected_price is also read by shop_supply and by the pricing
// tools (first ask at most 105% of it and the haggle floor, for items outside the four core ones, spec 3.1); kind
// drives the meta review (spec 9.4); note is a record only.
const EFFECT = {target: ['warn', '입고'], status: ['warn', '입고'], expected_price: ['warn', '판매 값·입고'], expires_at: ['warn', '입고'],
                kind: ['blue', '메타 판정'], note: ['line', '기록만']};
const FIELDS = [['kind', '유형'], ['target', '목표'], ['expected_price', '기대가'], ['status', '상태'], ['note', '메모'], ['expires_at', '만료']];
const KINDS = ['정식', '시험', '임시'];

const store = {
  get(k, d) { try { const v = localStorage.getItem('kiro-' + k); return v == null ? d : JSON.parse(v); } catch (e) { return d; } },
  set(k, v) { try { localStorage.setItem('kiro-' + k, JSON.stringify(v)); } catch (e) {} },
};

const S = {
  tab: store.get('tab', 'chat'), to: 'shop',
  kit: {chat: []}, seen: 0, v: {}, claude: {messages: [], used: 0, cap: 40, busy: null},
  conv: store.get('conv', null) || newConvId(), convAt: store.get('convAt', 0), claudeWait: null, attach: null,
  savedEdit: store.get('savedEdit', null),
  pendingShop: [], waiting: 0, cards: store.get('cards', []), sent: new Set(store.get('sent', [])),
  base: null, baseSig: '', draft: [], dirty: false, catalog: null, drawn: '',
};
store.set('conv', S.conv);

// ---------- small helpers
function h(tag, props, ...kids) {
  const e = document.createElement(tag);
  for (const [k, v] of Object.entries(props || {})) {
    if (v == null || v === false) continue;
    if (k === 'class') e.className = v;
    else if (k === 'text') e.textContent = v;
    else if (k.startsWith('on')) e[k] = v;
    else e.setAttribute(k, v === true ? '' : v);
  }
  for (const k of kids.flat()) if (k != null && k !== false) e.append(k instanceof Node ? k : String(k));
  return e;
}
const clone = x => JSON.parse(JSON.stringify(x));
const won = n => n == null || isNaN(n) ? '–' : Math.round(n).toLocaleString('ko-KR') + '원';
const man = n => n == null || isNaN(n) ? '–' : (Math.round(n / 1e4)).toLocaleString('ko-KR') + '만';
const tz = {timeZone: 'Asia/Seoul'};
const hhmm = ts => ts ? new Date(ts * 1000).toLocaleTimeString('ko-KR', {...tz, hour: '2-digit', minute: '2-digit', hour12: false}) : '–';
const dayhm = ts => ts ? new Date(ts * 1000).toLocaleString('ko-KR', {...tz, month: 'numeric', day: 'numeric', hour: '2-digit', minute: '2-digit', hour12: false}) : '–';
const toTs = v => typeof v === 'number' ? v : (Date.parse(v) / 1000 || null);
function isoKst(offsetMs = 0) { return new Date(Date.now() + offsetMs + 9 * 3600e3).toISOString().slice(0, 19) + '+09:00'; }
function newConvId() { return 'c-' + Date.now().toString(36) + '-' + Math.random().toString(36).slice(2, 6); }
let toastT;
function toast(text) { const t = $('toast'); t.textContent = text; t.hidden = false; clearTimeout(toastT); toastT = setTimeout(() => t.hidden = true, 3200); }
function markSent(key) { S.sent.add(key); store.set('sent', [...S.sent].slice(-300)); }
function stockItem(sku) { return (S.draft || []).find(x => x.sku === sku) || ((S.v.stock || {}).items || []).find(x => x.sku === sku); }
function stockName(sku) { const it = stockItem(sku); return it ? it.name : sku; }

const ICONS = {
  fridge: '<rect x="6" y="2.5" width="12" height="19" rx="2"/><path d="M6 10h12M9 6v2M9 13v3"/>',
  bed: '<path d="M3 18v-7h18v7M3 14h18M6 11V8h5v3"/>',
  vacuum: '<path d="M7 20h7M10.5 20V9a4 4 0 0 1 8 0v1"/><circle cx="6" cy="19" r="1.5"/>',
  sofa: '<path d="M4 12V9a2 2 0 0 1 2-2h12a2 2 0 0 1 2 2v3M3 12h18v5H3zM5 17v2M19 17v2"/>',
  screen: '<rect x="3" y="4" width="18" height="12" rx="1.5"/><path d="M9 20h6M12 16v4"/>',
  microwave: '<rect x="3" y="5" width="18" height="14" rx="2"/><rect x="6" y="8" width="9" height="8" rx="1"/><path d="M18 9v1M18 13v1"/>',
  blanket: '<path d="M4 6h16v12H4zM4 10c3 2 5-2 8 0s5-2 8 0"/>',
  desk: '<path d="M3 8h18M5 8v12M19 8v12M5 13h14"/>',
  box: '<path d="M3 7l9-4 9 4-9 4zM3 7v10l9 4 9-4V7M12 11v10"/>',
};
function iconKey(s) {
  if (/냉장|냉동/.test(s)) return 'fridge'; if (/매트리스|침대/.test(s)) return 'bed'; if (/청소기/.test(s)) return 'vacuum';
  if (/소파|스툴/.test(s)) return 'sofa'; if (/TV|모니터|텔레비전/.test(s)) return 'screen'; if (/레인지|오븐/.test(s)) return 'microwave';
  if (/이불|침구/.test(s)) return 'blanket'; if (/책상|테이블|식탁/.test(s)) return 'desk'; return 'box';
}
function icon(cat, name) {
  const d = h('div', {class: 'icon', 'aria-hidden': 'true'});
  d.innerHTML = `<svg viewBox="0 0 24 24">${ICONS[iconKey((name || '') + ' ' + (cat || ''))]}</svg>`;   // static shapes only
  return d;
}

// ---------- modal
function modal(title, body, yesLabel, onYes, opts = {}) {
  $('m-title').textContent = title;
  const b = $('m-body'); b.replaceChildren(...[].concat(body).filter(x => x != null && x !== false));
  const yes = $('m-yes'); yes.textContent = yesLabel || '확인'; yes.disabled = !!opts.disabled; yes.hidden = !onYes;
  $('m-no').textContent = onYes ? '취소' : '닫기';
  $('modal').hidden = false;
  yes.onclick = () => { $('modal').hidden = true; onYes && onYes(); };
  $('m-no').onclick = () => { $('modal').hidden = true; };
}
$('modal').onclick = e => { if (e.target === $('modal')) $('modal').hidden = true; };

// ---------- tabs
function switchTab(t) {
  S.tab = t; store.set('tab', t);
  for (const b of $('tabs').querySelectorAll('button')) b.classList.toggle('on', b.dataset.tab === t);
  for (const s of document.querySelectorAll('main > .tab')) s.hidden = s.id !== 'tab-' + t;
  if (t === 'status') drawStatus();
  if (t === 'stock') drawStock();
  if (t === 'approve') drawApprovals();
  if (t === 'chat') { S.drawn = ''; drawChat(true); }
}
for (const b of $('tabs').querySelectorAll('button')) b.onclick = () => switchTab(b.dataset.tab);

// ---------- header
function drawHeader() {
  const b = S.v.board || {}, us = (b.cash || []).find(x => x.us);
  $('k-cash').textContent = us ? won(us.wallet) : '–';
  const r = $('k-rank'); r.textContent = b.cash_rank ? `${b.cash_rank}위` : '–'; r.classList.toggle('good', b.cash_rank === 1);
  const left = CLOSE - Date.now();
  $('k-left').textContent = left <= 0 ? '마감' : `${Math.floor(left / 3600e3)}시간 ${String(Math.floor(left / 60e3) % 60).padStart(2, '0')}분`;
  const c = S.claude || {};
  $('k-claude').textContent = `${c.used || 0} / ${c.cap || 40}`;
  const on = Date.now() - S.seen < 6000, dot = $('live');
  const cb = S.claudeWait || (S.claude || {}).busy;
  dot.className = 'dot ' + (!on ? 'off' : S.waiting || cb ? 'busy' : 'on');
  const lastShop = [...(S.kit.chat || [])].reverse().find(m => m.who === 'agent');
  const silent = lastShop && lastShop.text === BUSY && Date.now() / 1000 - (lastShop.ts || 0) < 3600;
  $('livet').textContent = !on ? '연결 끊김' : cb ? 'Claude가 답을 쓰는 중' : S.waiting ? '가게가 답을 쓰는 중'
    : silent ? '가게가 주인 창구에 답하지 못하는 중' : '시장에서 거래 중';
  if (on && !cb && !S.waiting && silent) dot.className = 'dot busy';
  const pend = ((S.v.proposals || {}).pending || []).filter(p => !S.sent.has('decide:' + p.id)).length;
  $('badge').hidden = !pend; $('badge').textContent = pend;
}
setInterval(drawHeader, 1000);

// ---------- chat
function chatItems() {
  const items = [];
  for (const m of S.kit.chat || []) {
    if (m.who === 'kit') items.push({k: 'sys', text: m.text, ts: m.ts});
    else if (m.who === 'agent' && m.text === BUSY) items.push({k: 'sys', text: '가게가 2분 안에 답하지 못해 바로 위의 말은 처리되지 않았습니다. 가게가 깨어 있을 때 다시 보내 주세요.', ts: m.ts});
    else if (m.who === 'agent') items.push({k: 'shop', text: m.text, ts: m.ts, first: m.first});
    else items.push({k: 'me', to: 'shop', text: m.text, ts: m.ts, who: m.who, relay: /^Claude:/.test(m.text || '')});
  }
  let conv = null;
  for (const m of (S.claude || {}).messages || []) {
    if (m.role === 'owner' && conv && m.conv !== conv) items.push({k: 'sys', text: 'Claude와 새 대화', ts: m.ts - 0.1});
    if (m.conv) conv = m.conv;
    if (m.role === 'owner') items.push({k: 'me', to: 'claude', text: m.text, ts: m.ts, id: m.id, attach: m.attach});
    else if (m.role === 'claude') items.push({k: 'claude', text: m.text, ts: m.ts, id: m.id, a2ui: m.a2ui, forward: m.forward, turns: m.turns, secs: m.secs});
    else items.push({k: 'sys', text: m.text, ts: m.ts});
  }
  for (const c of S.cards) items.push({k: 'card', ...c});
  items.sort((a, b) => (a.ts || 0) - (b.ts || 0));
  const mine = (S.kit.chat || []).filter(m => m.who === ME).length;
  S.pendingShop = S.pendingShop.filter(p => mine <= p.base);
  for (const p of S.pendingShop) items.push({k: 'me', to: 'shop', text: p.text, pending: true, relay: /^Claude:/.test(p.text)});
  const w = S.claudeWait;
  if (w && !((S.claude || {}).messages || []).some(m => m.id === w.id)) items.push({k: 'me', to: 'claude', text: w.text, pending: true});
  return items;
}

// Claude writes a little markdown: show **bold** and `code` as such, everything else as plain text (no HTML).
function rich(text) {
  return String(text).split(/(\*\*[^*\n]+\*\*|`[^`\n]+`)/).map(p =>
    /^\*\*.+\*\*$/.test(p) ? h('b', {text: p.slice(2, -2)}) : /^`.+`$/.test(p) ? h('code', {text: p.slice(1, -1)}) : document.createTextNode(p));
}

function forwardMessages(text, sid) {
  return [{version: '1.0', createSurface: {surfaceId: sid, catalogId: 'kiro'}},
          {version: '1.0', updateComponents: {surfaceId: sid, components: [
            {id: 'root', component: 'Card', child: 'c'},
            {id: 'c', component: 'Column', children: ['h', 'q', 'r']},
            {id: 'h', component: 'Text', variant: 'caption', text: '가게에 전할 말 · 누르면 "Claude: …"로 갑니다'},
            {id: 'q', component: 'Text', variant: 'body', text},
            {id: 'r', component: 'Row', children: ['b']},
            {id: 'b', component: 'Button', variant: 'primary', child: 'bl', action: {event: {name: 'forward_to_shop', context: {text}}}},
            {id: 'bl', component: 'Text', text: '가게에 전달'}]}}];
}

function cardFrom(key, messages) {
  const box = A2UI.render(messages, ACTIONS, (name, ctx, meta) => act(name, ctx, key + ':' + meta.surfaceId + ':' + meta.sourceComponentId, meta.button));
  for (const b of box.querySelectorAll('button[data-cid]')) {
    const sid = b.closest('.a2ui') ? b.closest('.a2ui').dataset.surface : '';
    if (S.sent.has(key + ':' + sid + ':' + b.dataset.cid)) { b.classList.add('done'); b.textContent = '보냄 · ' + b.textContent; }
  }
  return box;
}

function drawChat(force) {
  const items = chatItems();
  const key = JSON.stringify([items.length, items.at(-1), S.waiting, !!S.claudeWait, (S.claude || {}).busy, S.sent.size, (S.claude || {}).used]);
  if (!force && key === S.drawn) return;
  S.drawn = key;
  const log = $('log'), atEnd = log.scrollHeight - log.scrollTop - log.clientHeight < 120;
  const out = [];
  if (!items.length) {
    const sug = [['shop', '지금 가게 상태를 짧게 알려 줘'], ['claude', '오늘 놓친 수요 중 시험해 볼 만한 품목이 있을까?'],
                 ['claude', '현금 1위를 지키려면 마감까지 무엇을 조심해야 할까?']];
    out.push(h('div', {class: 'empty'}, h('b', {text: '세 사람이 함께 운영하는 대화창'}),
      '주인이 가게와 Claude에게 말을 겁니다. Claude가 가게에 할 말은 카드로 보이고, 주인이 눌러야 전달됩니다.',
      h('div', {class: 'suggest'}, sug.map(([to, t]) => h('button', {class: 'btn btn-secondary small', type: 'button', text: t,
        onclick: () => { setTo(to); $('t').value = t; grow(); $('t').focus(); }})))));
  }
  for (const m of items) {
    if (m.k === 'sys') { out.push(h('div', {class: 'sys', text: m.text})); continue; }
    const time = m.ts ? hhmm(m.ts) : '보내는 중';
    if (m.k === 'me') {
      const label = m.to === 'claude' ? 'Claude에게' : m.relay ? 'Claude의 말 → 가게' : m.who && m.who !== ME ? m.who + ' → 가게' : '가게에게';
      out.push(h('div', {class: `msg me ${m.to === 'claude' ? 'to-claude' : ''} ${m.relay ? 'relay' : ''} ${m.pending ? 'pending' : ''}`},
        h('div', {class: 'body'}, h('div', {class: 'meta'}, label, '·', time), h('div', {class: 'bubble', text: m.text}),
          m.attach ? h('span', {class: 'chip chip-line', text: '첨부: ' + (m.attach.label || m.attach.kind)}) : null)));
    } else if (m.k === 'shop') {
      out.push(h('div', {class: 'msg shop'}, h('div', {class: 'av', text: '가게'}),
        h('div', {class: 'body'}, h('div', {class: 'meta'}, m.first ? '가게 · 먼저 알림' : '가게', '·', time), h('div', {class: 'bubble', text: m.text}))));
    } else if (m.k === 'claude') {
      const body = h('div', {class: 'body'}, h('div', {class: 'meta'}, 'Claude', '·', time, m.turns ? `· ${m.turns}턴` : '', m.secs ? `· ${Math.round(m.secs)}초` : ''));
      if (m.text) body.append(h('div', {class: 'bubble'}, rich(m.text)));
      if (m.a2ui) body.append(cardFrom(m.id, m.a2ui));
      (m.forward || []).forEach((f, i) => body.append(cardFrom(m.id, forwardMessages(f, 'fw' + i))));
      out.push(h('div', {class: 'msg claude'}, h('div', {class: 'av', text: 'C'}), body));
    } else if (m.k === 'card') {
      const msgs = [{version: '1.0', updateComponents: {surfaceId: 'card', components: [
        {id: 'root', component: 'Card', child: 'c'}, {id: 'c', component: 'Column', children: ['t', 'b']},
        {id: 't', component: 'Text', variant: 'title', text: m.title || ''}, {id: 'b', component: 'Text', variant: 'body', text: m.text || ''}]}}];
      out.push(h('div', {class: 'msg shop'}, h('div', {class: 'av', text: '가게'}),
        h('div', {class: 'body'}, h('div', {class: 'meta'}, '가게 · 카드', '·', time), cardFrom('card' + m.ts, msgs))));
    }
  }
  if (S.waiting) out.push(h('div', {class: 'msg shop typing'}, h('div', {class: 'av', text: '가게'}), h('div', {class: 'body'}, h('div', {class: 'bubble'}, h('i'), h('i'), h('i')))));
  if (S.claudeWait || (S.claude || {}).busy) out.push(h('div', {class: 'msg claude typing'}, h('div', {class: 'av', text: 'C'}), h('div', {class: 'body'}, h('div', {class: 'bubble'}, h('i'), h('i'), h('i')))));
  log.replaceChildren(...out);
  if (atEnd || force) log.scrollTop = log.scrollHeight;
}

function setTo(to) {
  S.to = to;
  for (const b of document.querySelectorAll('.seg button')) b.classList.toggle('on', b.dataset.to === to);
  $('t').placeholder = to === 'claude' ? 'Claude에게 물을 말 (가게 기록 사본을 읽고 답합니다)' : '가게에게 보낼 말';
  let hint = document.getElementById('hint');
  if (!hint) { hint = h('p', {id: 'hint', class: 'hint'}); $('composer').append(hint); }
  hint.textContent = to === 'claude'
    ? 'Claude는 읽기만 합니다. 가게에 할 말과 표 변경은 카드로 제안하고, 누르셔야 실행됩니다. 오늘 남은 호출은 위쪽에 보입니다.'
    : '운영 질문과 명세서에 있는 일은 가게가 바로 합니다. 돈이 들거나 가게를 바꾸는 새 지시는 가게가 확인을 먼저 묻습니다(spec 14). 재고표와 승인은 해당 탭에서 하세요.';
  drawAttach();
}
for (const b of document.querySelectorAll('.seg button')) b.onclick = () => setTo(b.dataset.to);

function drawAttach() {
  let a = document.getElementById('attach');
  if (!S.attach || S.to !== 'claude') { if (a) a.remove(); return; }
  if (!a) { a = h('div', {id: 'attach', class: 'a2-row'}); $('composer').insertBefore(a, $('composer').querySelector('.inrow')); }
  a.replaceChildren(h('span', {class: 'chip chip-blue', text: '첨부: ' + S.attach.label}),
    h('button', {class: 'btn btn-ghost small', type: 'button', text: '빼기', onclick: () => { S.attach = null; drawAttach(); }}));
}

async function sendShop(text) {
  text = String(text || '').trim();
  if (!text) return;
  S.pendingShop.push({text, base: (S.kit.chat || []).filter(m => m.who === ME).length + S.pendingShop.length});
  S.waiting++; drawChat(); drawHeader();
  let r = null;
  try { r = await miniapp.chat(text, ME); } catch (e) { toast('가게에 보내지 못했습니다'); }
  S.waiting--; drawChat(); drawHeader();
  return !!(r && r.reply);
}

async function sendClaude(text) {
  text = String(text || '').trim();
  if (!text) return false;
  const c = S.claude || {};
  if (S.claudeWait || c.busy) { toast('Claude가 앞 질문에 답하는 중입니다. 답이 오면 보내 주세요.'); return false; }
  if ((c.used || 0) >= (c.cap || 40)) { toast('오늘 Claude 호출 한도를 다 썼습니다.'); return false; }
  const id = 'q-' + Date.now().toString(36) + '-' + Math.random().toString(36).slice(2, 6);
  const shop_chat = (S.kit.chat || []).filter(m => m.who !== 'kit').slice(-8)
    .map(m => ({who: m.who === 'agent' ? '가게' : m.who === ME ? '주인' : m.who, text: String(m.text || '').slice(0, 500), ts: m.ts}));
  const attach = S.attach ? {kind: S.attach.kind, label: S.attach.label, data: S.attach.data} : null;
  let r;
  try { r = await miniapp.save('claude_in', {id, conv: S.conv, text, shop_chat, attach, ts: Math.floor(Date.now() / 1000)}); } catch (e) { r = null; }
  if (!r || !r.saved) { toast('Claude에게 보내지 못했습니다' + (r && r.error ? ': ' + r.error : '')); return false; }
  S.claudeWait = {id, text, at: Date.now()}; S.attach = null; drawAttach();
  drawChat(); drawHeader(); pollClaude(1500);
  return true;
}

const t = $('t');
const touch = matchMedia('(pointer: coarse)').matches;
function grow() { t.style.height = 'auto'; t.style.height = Math.min(t.scrollHeight, 140) + 'px'; $('go').disabled = !t.value.trim(); }
t.addEventListener('input', grow);
t.addEventListener('keydown', e => { if (e.key === 'Enter' && !e.shiftKey && !e.isComposing && !touch) { e.preventDefault(); $('composer').requestSubmit(); } });
$('composer').onsubmit = async e => {
  e.preventDefault();
  const v = t.value;
  if (!v.trim()) return;
  if (S.to === 'claude') { if (await sendClaude(v)) { t.value = ''; grow(); } }
  else { t.value = ''; grow(); sendShop(v); }
  if (!touch) t.focus();
};
$('newconv').onclick = () => {
  S.conv = newConvId(); S.convAt = Date.now(); store.set('conv', S.conv); store.set('convAt', S.convAt); setTo('claude');
  toast('Claude와 새 대화를 시작합니다. 앞 대화의 기억은 넘어가지 않습니다.');
};

// ---------- actions from cards (A2UI events)
function act(name, ctx, key, button) {
  if (name === 'forward_to_shop') {
    const text = String(ctx.text || '').trim().slice(0, 1500);
    if (!text) return toast('전할 말이 비어 있습니다');
    modal('가게에 전달', [h('p', {class: 'body-s', text: '이 말을 주인 창구로 가게에 보냅니다. 가게는 주인 창구로 온 Claude의 말을 주인의 말과 같게 다룹니다(spec 1.3).'}),
      h('div', {class: 'quote', text: 'Claude: ' + text})], '보내기', () => { markSent(key); sendShop('Claude: ' + text); switchTab('chat'); });
  } else if (name === 'approve' || name === 'reject') {
    const id = String(ctx.id || '');
    if (!/^m-[A-Za-z0-9_-]+$/.test(id)) return toast('요청 id가 올바르지 않습니다');
    const word = name === 'approve' ? '승인' : '거절';
    const p = ((S.v.proposals || {}).items || []).find(x => x.id === id);
    const waiting = p && p.status === 'pending';
    modal(`요청 ${word}`, [h('p', {class: 'body-s', text: `가게에 "${word} ${id}"를 보냅니다. ${name === 'approve' ? '가게가 meta_review apply로 적용하고, 재고표가 바뀌면 입고 목표에 반영합니다.' : '가게가 거절로 적어 둡니다.'}`}),
      p ? h('div', {class: 'quote', text: describeChange(p)}) : null,
      !waiting ? h('div', {class: 'warnbox', text: p ? `이 요청은 지금 대기 중이 아닙니다(상태 ${p.status}). 보내도 가게가 적용하지 않을 수 있습니다.` : '이 id는 가게의 요청 목록에 없습니다. 보내도 가게가 적용하지 않습니다.'}) : null], word, () => {
        markSent(key); markSent('decide:' + id); drawApprovals(); drawHeader(); switchTab('chat');
        sendShop(`${word} ${id}`).then(ok => {
          if (ok) return;
          S.sent.delete(key); S.sent.delete('decide:' + id); store.set('sent', [...S.sent].slice(-300));
          drawApprovals(); drawHeader(); drawChat(true);
          toast(`가게가 답하지 않아 ${word}이 처리되지 않았습니다. 승인 탭에서 다시 눌러 주세요.`);
        });
      });
  } else if (name === 'open_stock_edit') {
    openStockEdit(ctx).catch(e => toast('재고표에 넣지 못했습니다: ' + e.message));
  } else if (name === 'ask_claude') {
    setTo('claude'); switchTab('chat');
    t.value = String(ctx.text || ''); grow(); t.focus();
    if (ctx.proposal) { S.attach = {kind: 'proposal', label: '요청 ' + ctx.proposal, data: ((S.v.proposals || {}).items || []).find(x => x.id === ctx.proposal) || null}; drawAttach(); }
  }
}

// ---------- status
function metric(l, v, s, hero) { return h('div', {class: 'metric' + (hero ? ' hero' : '')}, h('div', {class: 'l', text: l}), h('div', {class: 'v', text: v}), s ? h('div', {class: 's', text: s}) : null); }
const RESULT = {checkout: ['ok', '결제서'], offered: ['blue', '값 안내'], no_stock: ['warn', '재고 없음'], not_in_market: ['line', '시장에 없음'],
                out_of_scope: ['line', '취급 밖'], deferred: ['line', '보류'], other: ['line', '기타']};

function drawStatus() {
  const r = S.v.report || {}, b = S.v.board || {}, us = (b.cash || []).find(x => x.us), second = (b.cash || []).find(x => !x.us);
  const td = S.v.today || {}, sales = td.sales || r.sales_today || {}, sup = td.supply || {};
  const ord = (td.orders || {}).results || {};
  $('metrics').replaceChildren(
    metric('현금', us ? won(us.wallet) : '–', b.kst ? `${b.kst} 순위 보드 기준` : '', true),
    metric('현금 순위', b.cash_rank ? `${b.cash_rank}위 / ${b.shops_compared}곳` : '–', us && second && b.cash_rank === 1 ? `2위 ${second.name}보다 ${man(us.wallet - second.wallet)}원 많음` : `대시보드 ${b.dashboard_rank || '–'}위`),
    metric('오늘 판매', sales.count != null ? `${sales.count}건` : '–', sales.total != null ? `${won(sales.total)} · 결제서 ${td.checkouts ?? r.checkouts_today ?? '–'}장` : ''),
    metric('오늘 입고 · 보관비', sup.units != null ? `${sup.units}대` : '–', sup.paid != null ? `${won(sup.paid)} · 보관비 ${won(sup.storage)}` : ''),
    metric('오늘 손님 주문표', (td.orders || {}).count != null ? `${td.orders.count}건` : '–',
      `결제서 ${ord.checkout || 0} · 값 안내 ${ord.offered || 0} · 재고 없음 ${ord.no_stock || 0} · 시장에 없음 ${ord.not_in_market || 0}`));
  // cash board
  const list = b.cash || [], max = Math.max(1, ...list.map(x => x.wallet || 0));
  $('board-note').textContent = b.shops_compared ? `대시보드 상위 가게와 비교 · ${b.kst}` : '';
  $('board').replaceChildren(h('div', {class: 'bars'}, list.map(x => {
    const bar = h('div', {class: 'bar' + (x.us ? ' us' : '')}, h('span', {class: 'n', text: x.name}), h('div', {class: 't'}, h('i')), h('span', {class: 'x', text: man(x.wallet) + '원'}));
    bar.querySelector('i').style.width = Math.round(100 * (x.wallet || 0) / max) + '%';
    return bar;
  })));
  drawSpark(b.history || []);
  // stock vs target
  const counts = new Map((r.stock || []).map(x => [x.sku, x]));
  const items = ((S.v.stock || {}).items || []).filter(x => x.status === 'active');
  $('stock-note').textContent = r.at ? `현황 보고 ${hhmm(r.at)}` : '';
  $('stockfit').replaceChildren(h('div', {class: 'fit'}, items.map(it => {
    const c = counts.get(it.sku) || {}, n = c.count || 0;
    const pips = h('div', {class: 'pips'});
    for (let i = 0; i < Math.max(it.target, n); i++) pips.append(h('span', {class: 'pip' + (i < n ? ' on' : '')}));
    for (const [g, k] of Object.entries(c.grades || {})) pips.append(h('span', {class: 'grade ' + g, text: `${g}${k > 1 ? '×' + k : ''}`}));
    return h('div', {class: 'fitrow'}, icon(it.category, it.name), h('span', {class: 'nm', text: `${it.name} `}, h('small', {class: 'muted', text: it.kind})), pips);
  })));
  // demand
  const d = S.v.demand || {};
  $('demand-note').textContent = d.at ? `최근 ${d.hours}시간 · 손님 말 ${d.messages}건 · ${hhmm(d.at)}` : '';
  const top = (d.items || []).slice().sort((a, b) => b.asks - a.asks).slice(0, 7), dmax = Math.max(1, ...top.map(x => x.asks));
  $('demand').replaceChildren(
    h('div', {class: 'legend'}, h('span', {}, h('i', {class: 'c-in'}), '우리 재고'), h('span', {}, h('i', {class: 'c-no'}), '시장엔 있고 우리 없음'),
      h('span', {}, h('i', {class: 'c-nim'}), '시장에 없음'), h('span', {}, h('i', {class: 'c-oth'}), '기타')),
    ...top.map(x => {
      const st = h('div', {class: 'stack'});
      const other = Math.max(0, x.asks - x.in_stock - x.no_stock - x.not_in_market);
      for (const [cls, v] of [['c-in', x.in_stock], ['c-no', x.no_stock], ['c-nim', x.not_in_market], ['c-oth', other]]) {
        const i = h('i', {class: cls}); i.style.width = (100 * v / dmax) + '%'; st.append(i);
      }
      return h('div', {class: 'drow'}, h('span', {text: x.word}), st, h('span', {class: 'muted', text: x.asks}));
    }));
  // feed
  const feed = [];
  for (const o of (S.v.orders || []).slice(-25)) {
    const [tone, label] = RESULT[o.result] || ['line', o.result || '기타'];
    feed.push({ts: o.at, chip: [tone, label], text: `${o.from || '손님'} · ${(o.items || []).map(i => i.word).filter(Boolean).join(', ') || '(품목 없음)'}`});
  }
  for (const s of S.v.sales || []) feed.push({ts: s.at, chip: ['navy', '판매'], text: `${s.name} · ${stockName(s.sku)} · ${won(s.price)}`});
  for (const s of S.v.supply || []) if (s.state === 'stocked') feed.push({ts: s.at, chip: ['sky', '입고'], text: `${stockName(s.sku)} ${(s.units || []).length}대 · ${won(s.total)}`});
  feed.sort((a, b) => b.ts - a.ts);
  $('feed').replaceChildren(h('div', {class: 'feed'}, feed.slice(0, 16).map(f => h('div', {class: 'fe'}, h('span', {class: 'tm', text: hhmm(f.ts)}),
    h('span', {class: 'tx'}, h('span', {class: 'chip chip-' + f.chip[0], text: f.chip[1]}), f.text)))));
  // meta
  const lm = r.last_meta || {};
  $('meta-note').textContent = lm.at ? dayhm(lm.at) : '';
  $('meta').textContent = lm.summary || '기록 없음';
  const tick = S.v.tick || {};
  $('fresh').textContent = `오늘 숫자 ${hhmm(td.at)}(1분마다) · 재고 수 ${hhmm(r.at)}(현황 보고, 3시간마다) · 순위 보드 ${b.kst || '–'}(10분마다) · 화면 사본 ${hhmm(tick.at)}`;
}

function drawSpark(hist) {
  const pts = hist.filter(x => x.wallet != null);
  const box = $('spark');
  if (pts.length < 2) { box.replaceChildren(); return; }
  const vs = pts.map(p => p.wallet), lo = Math.min(...vs), hi = Math.max(...vs), W = 300, H = 50;
  const xy = pts.map((p, i) => [Math.round(i * W / (pts.length - 1)), Math.round(H - 4 - (hi === lo ? 0.5 : (p.wallet - lo) / (hi - lo)) * (H - 10))]);
  const ns = 'http://www.w3.org/2000/svg';
  const svg = document.createElementNS(ns, 'svg'); svg.setAttribute('viewBox', `0 0 ${W} ${H}`); svg.setAttribute('preserveAspectRatio', 'none');
  const area = document.createElementNS(ns, 'path');
  area.setAttribute('d', `M0 ${H} L${xy.map(p => p.join(' ')).join(' L')} L${W} ${H} Z`); area.setAttribute('fill', '#9CD5FF'); area.setAttribute('opacity', '.35');
  const line = document.createElementNS(ns, 'polyline');
  line.setAttribute('points', xy.map(p => p.join(',')).join(' ')); line.setAttribute('fill', 'none'); line.setAttribute('stroke', '#355872'); line.setAttribute('stroke-width', '2');
  line.setAttribute('vector-effect', 'non-scaling-stroke');
  svg.append(area, line);
  box.className = 'spark';
  box.replaceChildren(h('div', {class: 'muted small', text: `우리 현금 최근 ${Math.round((pts.at(-1).ts - pts[0].ts) / 3600)}시간 · ${man(lo)}~${man(hi)}원`}), svg);
}

// ---------- stock table
function syncBase() {
  const st = S.v.stock;
  if (!st || !Array.isArray(st.items)) return;
  const sig = (st.updated_at || '') + ':' + st.items.length + ':' + JSON.stringify(st.items).length;
  if (sig === S.baseSig) return;
  if (S.dirty) {
    banner(`가게의 재고표가 새로 바뀌었습니다(${st.updated_at || ''}). 지금 고친 내용은 옛 표 기준입니다.`, '새 표로 다시 시작', () => { S.dirty = false; S.baseSig = ''; syncBase(); });
    return;
  }
  S.base = clone(st); S.baseSig = sig; S.draft = clone(st.items); S.dirty = false;
  if (S.tab === 'stock') drawStock();
}

function banner(text, btnLabel, onBtn) {
  const b = $('st-banner');
  if (!text) { b.hidden = true; return; }
  b.replaceChildren(h('span', {text}), btnLabel ? h('button', {class: 'btn btn-secondary small', type: 'button', text: btnLabel, onclick: onBtn}) : null);
  b.hidden = false;
}

function norm(v) { return v == null ? '' : String(v); }
function fieldChanged(it, f) {
  const b = S.base && S.base.items.find(x => x.sku === it.sku);
  return b ? norm(b[f]) !== norm(it[f]) : true;
}

function drawStock() {
  if (!S.base) { $('stock').replaceChildren(h('div', {class: 'none', text: '재고표를 불러오는 중입니다.'})); return; }
  const st = S.base;
  $('st-meta').textContent = `${st.items.length}개 품목 · 마지막 변경 ${dayhm(toTs(st.updated_at))} (${st.updated_by || '–'})`;
  drawStockInfo();
  const head = h('div', {class: 'srow head'}, h('span'), h('span', {text: '품목'}), h('span', {text: '유형'}), h('span', {text: '목표 · 지금'}),
    h('span', {text: '기대가'}), h('span', {text: '상태'}), h('span', {text: '메모 · 만료'}));
  $('stock').replaceChildren(head, ...S.draft.map((it, i) => stockRow(it, i)));
  $('never').replaceChildren(...(st.never_buy || []).map(n => h('div', {class: 'nb'}, h('span', {text: `${n.name} (${n.sku})`}), h('span', {class: 'muted', text: `${n.since} · ${n.why}`}))));
}

// Where the table stands against what the shop actually buys, and how the last web edit went.
function drawStockInfo() {
  let box = document.getElementById('st-info');
  if (!box) { box = h('div', {id: 'st-info', class: 'stinfo'}); $('st-banner').before(box); }
  const pol = S.v.policy, st = S.base || {}, se = S.savedEdit;
  const sync = !pol ? h('span', {class: 'chip chip-line', text: '입고 목표 비교 전'})
    : pol.same ? h('span', {class: 'chip chip-ok', text: '입고 목표 = 재고표'})
    : h('span', {class: 'chip chip-warn', text: `입고 목표와 재고표가 ${Object.keys(pol.diff || {}).length}개 다름 · 가게가 다음 실행에서 맞춥니다`});
  let edit = null;
  if (se) {
    const done = st.updated_by === 'owner-webapp' && toTs(st.updated_at) * 1000 >= se.at - 5000;
    if (done) edit = h('span', {class: 'chip chip-ok', text: `웹앱 편집 반영됨 ${hhmm(toTs(st.updated_at))}`});
    else if (Date.now() - se.at < 6 * 3600e3) edit = h('span', {class: 'chip chip-warn', text: `웹앱 편집 반영 대기 · 저장 ${hhmm(se.at / 1000)} · 가게가 다음 실행 첫머리에 들입니다(spec 4.3)`});
  }
  box.replaceChildren(sync, edit || '',
    h('span', {class: 'muted small', text: '목표·상태는 입고에, 기대가는 판매 값(주력 4종 밖: 첫 제시 상한·흥정 하한)과 입고 판단에, 유형은 메타 판정에 쓰입니다. 메모는 기록만 합니다.'}));
}

function stockRow(it, i) {
  const have = new Map(((S.v.report || {}).stock || []).map(x => [x.sku, x])).get(it.sku);
  const isNew = !S.base.items.some(x => x.sku === it.sku);
  const changed = !isNew && FIELDS.some(([f]) => fieldChanged(it, f));
  const set = (f, v, redraw) => { it[f] = v; S.dirty = true; if (redraw) redrawRow(i); else row.classList.toggle('changed', FIELDS.some(([g]) => fieldChanged(it, g))); };
  const cell = (label, f, ...kids) => h('div', {class: 'f' + (f && !isNew && fieldChanged(it, f) ? ' changed' : '')}, h('span', {class: 'cell-l', text: label}), ...kids);

  const kind = h('select', {'aria-label': '유형'}, KINDS.map(k => h('option', {value: k, text: k})));
  kind.value = it.kind; kind.onchange = () => set('kind', kind.value, true);
  const step = h('div', {class: 'step'},
    h('button', {type: 'button', text: '−', 'aria-label': '목표 줄이기', disabled: it.target <= 1, onclick: () => set('target', Math.max(1, (it.target | 0) - 1), true)}),
    h('span', {text: it.target}),
    h('button', {type: 'button', text: '+', 'aria-label': '목표 늘리기', disabled: it.target >= 3, onclick: () => set('target', Math.min(3, (it.target | 0) + 1), true)}));
  const price = h('input', {type: 'number', inputmode: 'numeric', min: '1', step: '1000', value: it.expected_price, 'aria-label': '기대가'});
  price.oninput = () => set('expected_price', price.value === '' ? null : Math.round(Number(price.value)));
  const tog = h('button', {type: 'button', class: 'toggle' + (it.status === 'active' ? ' on' : ''), 'aria-pressed': it.status === 'active' ? 'true' : 'false',
    onclick: () => set('status', it.status === 'active' ? 'paused' : 'active', true)}, h('i'), it.status === 'active' ? '들임' : '멈춤');
  const note = h('input', {type: 'text', value: it.note || '', placeholder: '메모', 'aria-label': '메모'});
  note.oninput = () => set('note', note.value);
  const memo = [note];
  if (it.kind === '임시') {
    const exp = h('input', {type: 'datetime-local', 'aria-label': '만료', value: it.expires_at ? String(it.expires_at).slice(0, 16) : ''});
    exp.onchange = () => set('expires_at', exp.value ? exp.value + ':00+09:00' : null);
    memo.push(exp);
  }
  const nm = h('div', {class: 'nm'}, h('b', {text: it.name}), h('small', {text: `${it.sku} · 정가 ${won(it.list_price)} · ${(it.category || '').split('>').pop()}`}));
  if (isNew) nm.append(h('button', {type: 'button', class: 'btn btn-ghost small', text: '빼기', onclick: () => { S.draft.splice(i, 1); drawStock(); }}));
  const row = h('div', {class: 'srow' + (isNew ? ' new' : changed ? ' changed' : '')},
    icon(it.category, it.name), nm,
    cell('유형', 'kind', kind),
    cell('목표 · 지금', 'target', step, h('span', {class: 'have', text: have ? ` 지금 ${have.count}대` : ' 지금 0대'})),
    cell('기대가', 'expected_price', price),
    cell('상태', 'status', tog),
    h('div', {class: 'f wide' + (!isNew && (fieldChanged(it, 'note') || fieldChanged(it, 'expires_at')) ? ' changed' : '')}, h('span', {class: 'cell-l', text: '메모 · 만료'}), ...memo));
  row.dataset.i = i;
  return row;
}
function redrawRow(i) {
  const old = $('stock').querySelector(`.srow[data-i="${i}"]`);
  if (old) old.replaceWith(stockRow(S.draft[i], i)); else drawStock();
}

function validate(items, never) {
  const p = [], seen = new Set(), nb = new Set((never || []).map(n => n.sku));
  for (const it of items) {
    const who = it.name || it.sku;
    if (!/^G[0-9a-f]{8}$/.test(it.sku || '')) p.push(`${who}: SKU 형식(G+8자리)이 아닙니다`);
    if (!KINDS.includes(it.kind)) p.push(`${who}: 유형은 정식·시험·임시 중 하나`);
    if (!Number.isInteger(it.target) || it.target < 1 || it.target > 3) p.push(`${who}: 목표는 1~3`);
    if (!Number.isInteger(it.expected_price) || it.expected_price <= 0) p.push(`${who}: 기대가는 양의 정수`);
    if (!['active', 'paused'].includes(it.status)) p.push(`${who}: 상태가 이상합니다`);
    if (seen.has(it.sku)) p.push(`${who}: 같은 SKU가 두 번`);
    if (nb.has(it.sku)) p.push(`${who}: 다시 사지 않는 품목과 겹칩니다`);
    if (it.kind === '임시' && !it.expires_at) p.push(`${who}: 임시 품목은 만료 시각이 필요합니다`);
    seen.add(it.sku);
  }
  return p;
}

const show = (f, v) => v == null || v === '' ? '없음' : f === 'expected_price' ? won(v) : f === 'status' ? (v === 'active' ? '들임(active)' : '멈춤(paused)') : String(v);
function diffs() {
  const base = new Map(S.base.items.map(x => [x.sku, x])), out = [];
  for (const it of S.draft) {
    const b = base.get(it.sku);
    if (!b) { out.push({it, added: true}); continue; }
    const ch = FIELDS.filter(([f]) => norm(b[f]) !== norm(it[f])).map(([f, l]) => ({f, l, before: b[f], after: it[f]}));
    if (ch.length) out.push({it, b, ch});
  }
  return out;
}

function review() {
  if (!S.base) return;
  const ds = diffs();
  if (!ds.length) return toast('바뀐 칸이 없습니다');
  const problems = validate(S.draft, S.base.never_buy);
  const money = ds.some(d => d.added || d.ch.some(c => (c.f === 'target' && c.after > c.before) || (c.f === 'status' && c.after === 'active')));
  const price = ds.some(d => !d.added && d.ch.some(c => c.f === 'expected_price'));
  const eff = f => { const [tone, label] = EFFECT[f] || ['line', '']; return label ? h('span', {class: 'chip chip-' + tone, text: label}) : ''; };
  const body = [h('div', {class: 'dl'}, ds.map(d => h('div', {class: 'item'},
    h('b', {text: d.it.name}), ' ', h('small', {text: d.it.sku}),
    d.added ? h('div', {class: 'a2-diff'}, h('div', {class: 'a2-diff-row'}, h('span', {class: 'a2-diff-l', text: '새 품목'}), h('span'), h('span', {class: 'a2-diff-arrow', text: '+'}),
      h('span', {class: 'a2-diff-a', text: `${d.it.kind} · 목표 ${d.it.target} · ${won(d.it.expected_price)}`}), eff('target')))
      : h('div', {class: 'a2-diff'}, d.ch.map(c => h('div', {class: 'a2-diff-row'}, h('span', {class: 'a2-diff-l', text: c.l}),
        h('span', {class: 'a2-diff-b', text: show(c.f, c.before)}), h('span', {class: 'a2-diff-arrow', text: '→'}), h('span', {class: 'a2-diff-a', text: show(c.f, c.after)}), eff(c.f))))))),
    money ? h('div', {class: 'warnbox', text: '입고 목표가 늘어납니다. 다음 입고 창(20분마다)에서 매입 대금과 보관비가 나갈 수 있습니다.'}) : null,
    price ? h('div', {class: 'warnbox', text: '기대가가 바뀝니다. 주력 4종 밖 품목은 첫 제시 상한(기대가의 105%)과 흥정 하한이 함께 바뀌고, 입고 도구의 이익 판단에도 쓰입니다(spec 3.1).'}) : null,
    problems.length ? h('div', {class: 'badbox'}, h('b', {text: '저장할 수 없습니다'}), h('div', {}, problems.map(x => h('div', {text: '· ' + x})))) : null,
    h('p', {class: 'muted small', text: '확인을 누르면 고친 표를 app-data/stock_edit.json에 저장하고, 가게에 "stock_sync import 후 spec 4.3대로 반영"을 부탁합니다. 반영 결과는 대화 탭에 옵니다.'})];
  modal(`바뀌는 칸 ${ds.reduce((n, d) => n + (d.added ? 1 : d.ch.length), 0)}개`, body, '확인하고 반영 요청', () => saveStock(ds), {disabled: problems.length > 0});
}

async function saveStock(ds) {
  const table = clone(S.base);
  table.items = clone(S.draft);
  table.updated_at = isoKst(); table.updated_by = 'owner-webapp';
  if (JSON.stringify(table).length > 60000) return toast('표가 너무 큽니다(64KB 한도)');
  let r;
  try { r = await miniapp.save('stock_edit', table); } catch (e) { r = null; }
  if (!r || !r.saved) return toast('저장하지 못했습니다' + (r && r.error ? ': ' + r.error : ''));
  S.dirty = false; banner(null);
  S.savedEdit = {at: Date.now()}; store.set('savedEdit', S.savedEdit);
  const summary = ds.map(d => d.added ? `${d.it.sku} 새 ${d.it.kind}(목표 ${d.it.target}, ${d.it.expected_price}원)` :
    `${d.it.sku} ` + d.ch.map(c => c.f === 'note' ? `메모를 "${norm(c.after).slice(0, 60)}"(으)로` : `${c.l} ${norm(c.before) || '없음'}→${norm(c.after) || '없음'}`).join(', ')).join('; ');
  sendShop(`재고표를 웹앱에서 고쳤습니다. stock_sync import 후 spec 4.3대로 반영해 주세요. 바뀐 칸: ${summary}`.slice(0, 1800));
  switchTab('chat');
}

$('st-review').onclick = review;
$('st-reset').onclick = () => { if (!S.base) return; S.draft = clone(S.base.items); S.dirty = false; banner(null); drawStock(); };
$('st-add').onclick = async () => {
  const box = $('st-addbox'); box.hidden = !box.hidden;
  if (!box.hidden) { await loadCatalog(); $('st-q').focus(); drawResults(); }
};
async function loadCatalog() { if (!S.catalog) { try { S.catalog = await miniapp.load('view_catalog') || []; } catch (e) { S.catalog = []; } } return S.catalog; }
$('st-q').oninput = () => drawResults();
function drawResults() {
  const q = $('st-q').value.trim().toLowerCase(), have = new Set(S.draft.map(x => x.sku)), nb = new Set(((S.base || {}).never_buy || []).map(n => n.sku));
  const res = q.length < 1 ? [] : (S.catalog || []).filter(c => !have.has(c.sku) && ((c.name || '').toLowerCase().includes(q) || c.sku.toLowerCase().includes(q))).slice(0, 20);
  $('st-results').replaceChildren(...(q && !res.length ? [h('div', {class: 'none', text: '맞는 품목이 없습니다.'})] : res.map(c => h('div', {class: 'res'},
    h('span', {}, c.name, h('br'), h('small', {text: `${c.sku} · ${(c.category || '').split('>').pop()}`})), h('span', {text: won(c.list_price)}),
    nb.has(c.sku) ? h('span', {class: 'chip chip-bad', text: '다시 사지 않음'}) :
      h('button', {type: 'button', class: 'btn btn-secondary small', text: '넣기', onclick: () => { addItem(c); $('st-q').value = ''; drawResults(); }})))));
}
function addItem(c, over = {}) {
  const it = {sku: c.sku, category: c.category, name: String(over.name || c.name || '').replace(/\[[^\]]*\]\s*/g, '').slice(0, 26), catalog_name: c.name,
              list_price: c.list_price, kind: '시험', target: 1, expected_price: Math.round(c.list_price * 0.9), status: 'active',
              added_by: 'owner', added_at: isoKst(), review_at: isoKst(48 * 3600e3), expires_at: null, note: '웹앱에서 추가'};
  for (const f of ['kind', 'target', 'expected_price', 'note', 'expires_at']) if (over[f] != null) it[f] = f === 'target' || f === 'expected_price' ? Math.round(Number(over[f])) : over[f];
  S.draft.push(it); S.dirty = true; drawStock();
}

async function openStockEdit(ctx) {
  if (!S.base) throw new Error('재고표를 아직 못 불러왔습니다');
  let n = 0;
  for (const c of Array.isArray(ctx.changes) ? ctx.changes : []) {
    const it = S.draft.find(x => x.sku === c.sku), f = String(c.field || '');
    if (!it || !FIELDS.some(([g]) => g === f)) continue;
    it[f] = f === 'target' || f === 'expected_price' ? Math.round(Number(c.after)) : c.after; n++;
  }
  const adds = Array.isArray(ctx.add) ? ctx.add : [];
  if (adds.length) await loadCatalog();
  for (const a of adds) {
    if (S.draft.some(x => x.sku === a.sku)) continue;
    const c = (S.catalog || []).find(x => x.sku === a.sku);
    if (!c) { toast(`${a.sku}는 카탈로그(정가 10만 원 이상)에 없습니다`); continue; }
    addItem(c, a); n++;
  }
  if (!n) return toast('편집기에 넣을 변경이 없습니다');
  S.dirty = true; switchTab('stock');
  banner(`Claude 제안 ${n}건을 편집기에 넣었습니다. 아직 저장하지 않았습니다.`, '바뀌는 칸 보기', review);
}

// ---------- approvals
const FNAME = Object.fromEntries(FIELDS.concat([['focus', '홍보 focus'], ['skip', '홍보 skip']]));
function fmt(v) { return v == null ? '없음' : typeof v === 'object' ? JSON.stringify(v) : String(v); }
function describeChange(p) {
  const c = p.change || {};
  if (c.sku && c.field) return `${stockName(c.sku)} (${c.sku}) ${FNAME[c.field] || c.field}: ${fmt(c.before)} → ${fmt(c.after)}`;
  return fmt(c);
}
function proposalCard(p) {
  const c = p.change || {};
  const comps = [
    {id: 'root', component: 'Card', child: 'col'},
    {id: 'col', component: 'Column', children: ['top', 'what', 'diff', 'ev', 'meta', 'row']},
    {id: 'top', component: 'Row', children: ['id', 'mod', 'tier']},
    {id: 'id', component: 'Text', variant: 'mono', text: p.id},
    {id: 'mod', component: 'KiroChip', tone: 'blue', text: p.module || '모듈'},
    {id: 'tier', component: 'KiroChip', tone: p.tier === 'request' ? 'warn' : 'sky', text: p.tier === 'request' ? '주인 승인 필요' : '스스로 적용'},
    {id: 'what', component: 'Text', variant: 'title', text: c.sku ? `${stockName(c.sku)} · ${c.sku}` : (p.table || '변경')},
    {id: 'diff', component: 'KiroDiff', rows: c.field ? [{label: FNAME[c.field] || c.field, before: fmt(c.before), after: fmt(c.after)}] : [{label: '변경', before: '', after: fmt(c)}]},
    {id: 'ev', component: 'Text', variant: 'body', text: '근거: ' + (p.evidence || '없음')},
    {id: 'meta', component: 'Text', variant: 'caption', text: `비용 ${p.cost ? won(p.cost) : '0원'} · 올린 시각 ${dayhm(p.at)} · 판정 예정 ${dayhm(p.review_at)}`},
    {id: 'row', component: 'Row', children: ['ok', 'no', 'ask']},
    {id: 'ok', component: 'Button', variant: 'primary', child: 'okl', action: {event: {name: 'approve', context: {id: p.id}}}}, {id: 'okl', component: 'Text', text: '승인'},
    {id: 'no', component: 'Button', child: 'nol', action: {event: {name: 'reject', context: {id: p.id}}}}, {id: 'nol', component: 'Text', text: '거절'},
    {id: 'ask', component: 'Button', child: 'askl', action: {event: {name: 'ask_claude', context: {text: `가게의 요청 ${p.id}를 승인해도 될지 근거를 확인해 줘.`, proposal: p.id}}}},
    {id: 'askl', component: 'Text', text: 'Claude에게 묻기'}];
  return [{version: '1.0', createSurface: {surfaceId: p.id, catalogId: 'kiro'}}, {version: '1.0', updateComponents: {surfaceId: p.id, components: comps}}];
}
function drawApprovals() {
  const pv = S.v.proposals || {}, pend = pv.pending || [];
  $('pending').replaceChildren(...(pend.length ? pend.map(p => {
    const card = cardFrom('prop', proposalCard(p));
    if (S.sent.has('decide:' + p.id)) card.prepend(h('div', {class: 'banner', text: '결정을 가게에 보냈습니다. 가게가 적용하면 이 카드는 지난 요청으로 옮겨집니다.'}));
    return card;
  }) : [h('div', {class: 'none', text: '지금 대기 중인 요청이 없습니다. 메타하네스는 3시간마다 검토합니다.'})]));
  const ST = {applied: ['ok', '적용'], approved: ['ok', '승인'], rejected: ['bad', '거절'], pending: ['warn', '대기'], reverted: ['line', '되돌림']};
  $('history').replaceChildren(...((pv.items || []).filter(p => p.status !== 'pending').slice(0, 15).map(p => {
    const [tone, label] = ST[p.status] || ['line', p.status];
    return h('div', {class: 'hist'}, h('span', {}, h('span', {class: 'chip chip-' + tone, text: label}), ' ', describeChange(p)),
      h('span', {class: 'muted small', text: `${p.id} · ${dayhm(p.decided_at || p.at)} · ${p.tier === 'self' ? '스스로' : '요청'}`}));
  })));
  if (!(pv.items || []).some(p => p.status !== 'pending')) $('history').replaceChildren(h('div', {class: 'none', text: '아직 없습니다.'}));
}

// ---------- data loops
async function loadViews() {
  const res = await Promise.all(VIEWS.map(n => miniapp.load('view_' + n).catch(() => null)));
  VIEWS.forEach((n, i) => { if (res[i] != null) S.v[n] = res[i]; });
  syncBase(); drawHeader();
  if (S.tab === 'stock' && S.base) drawStockInfo();
  if (S.tab === 'status') drawStatus();
  if (S.tab === 'approve') drawApprovals();
}
let claudeT;
async function pollClaude(delay) {
  clearTimeout(claudeT);
  claudeT = setTimeout(async () => {
    try {
      const c = await miniapp.load('view_claude');
      if (c && typeof c === 'object') S.claude = c;
    } catch (e) {}
    const w = S.claudeWait, msgs = (S.claude || {}).messages || [];
    if (w && (msgs.some(m => m.reply_to === w.id) || Date.now() - w.at > 8 * 60e3)) S.claudeWait = null;
    // one Claude thread for every device: follow the conversation last used anywhere, unless this device started a
    // new one after it
    const last = [...msgs].reverse().find(m => m.role === 'owner' && m.conv);
    if (last && last.ts * 1000 > S.convAt && last.conv !== S.conv) { S.conv = last.conv; store.set('conv', S.conv); }
    drawChat(); drawHeader();
    pollClaude(S.claudeWait || (S.claude || {}).busy ? 2500 : 15000);
  }, delay);
}

miniapp.offer('show_card', 'show the person a card in the chat; args {title, body}', a => {
  S.cards.push({title: String((a || {}).title || '').slice(0, 200), text: String((a || {}).body || '').slice(0, 1500), ts: Date.now() / 1000});
  S.cards = S.cards.slice(-20); store.set('cards', S.cards); drawChat();
  return 'shown';
});
miniapp.onState(s => { S.seen = Date.now(); S.kit = s; if (S.tab === 'chat') drawChat(); });

// iOS keeps the layout height when the keyboard opens: follow the visible area
const vv = window.visualViewport;
if (vv) {
  const fit = () => { if (vv.scale > 1.01) return; document.body.style.height = vv.height + 'px'; window.scrollTo(0, 0); };
  vv.addEventListener('resize', fit); fit();
}
document.addEventListener('visibilitychange', () => { if (!document.hidden) { loadViews(); pollClaude(100); } });

setTo('shop');
switchTab(['chat', 'status', 'stock', 'approve'].includes(S.tab) ? S.tab : 'chat');
loadViews(); setInterval(loadViews, 30000);
pollClaude(200);
