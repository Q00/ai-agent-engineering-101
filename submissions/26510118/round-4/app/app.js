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
const VIEWS = ['home', 'forge', 'decisions', 'stock_before', 'report', 'stock', 'demand', 'proposals', 'changes', 'orders', 'sales', 'supply', 'meta', 'tick', 'today', 'policy'];
// What each stock-table field changes in the shop (checked in the tools' code, 12/14): target and status go into the
// policy's restock_targets, which shop_supply buys to; expected_price is also read by shop_supply and by the pricing
// tools (first ask at most 105% of it and the haggle floor, for items outside the four core ones, spec 3.1); kind
// drives the meta review (spec 9.4); note is a record only.
const EFFECT = {target: ['warn', '입고량'], status: ['warn', '입고'], expected_price: ['warn', '판매 값'], expires_at: ['warn', '입고'],
                kind: ['blue', '시험 판정'], note: ['line', '기록만']};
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

// hand-drawn pictures (art.js); the name next to a picture says what it is
function icon(cat, name, size) { return ART.draw(name, cat, size || 40); }
const WHO = {'owner-webapp': '주인', owner: '주인', claude: 'Claude', meta: '가게', agent: '가게'};

// ---------- modal
function modal(title, body, yesLabel, onYes, opts = {}) {
  $('m-title').textContent = title;
  const b = $('m-body'); b.replaceChildren(...[].concat(body).filter(x => x != null && x !== false));
  const yes = $('m-yes'); yes.textContent = yesLabel || '확인'; yes.disabled = !!opts.disabled; yes.hidden = !onYes;
  $('m-no').textContent = '닫기';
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
  if (t === 'home') drawHome();
  if (t === 'status') drawStatus();
  if (t === 'stock') drawStock();
  if (t === 'approve') drawApprovals();
  if (t === 'spec') openSpec();
  if (t === 'chat') { S.drawn = ''; drawChat(true); }
}
for (const b of $('tabs').querySelectorAll('button')) b.onclick = () => switchTab(b.dataset.tab);
$('notice-n').onclick = () => { switchTab('status'); setTimeout(() => $('log2').scrollIntoView({block: 'start', behavior: 'smooth'}), 50); };

// ---------- header
function drawHeader() {
  const a = assets();
  $('k-assets').textContent = a ? man(a.total) + '원' : '–';
  $('k-cash').textContent = a ? man(a.cash) + '원' : '–';
  $('k-stock').textContent = a ? `${a.units}대 · ${man(a.cost)}` : '–';
  const left = CLOSE - Date.now();
  $('k-left').textContent = left <= 0 ? '닫힘' : `${Math.floor(left / 3600e3)}시간 ${String(Math.floor(left / 60e3) % 60).padStart(2, '0')}분`;
  $('k-left').previousElementSibling.textContent = left <= 0 ? '시장' : '마감까지';
  const c = S.claude || {};
  $('k-claude').textContent = `오늘 Claude ${c.used || 0} / ${c.cap || 40}`;
  const t0 = (S.v.today || {}).since || 0, nn = sortChat().notices.filter(n => n.ts >= t0).length;
  $('notice-n').hidden = !nn; $('notice-n').textContent = `자동 알림 ${nn}`;
  const on = Date.now() - S.seen < 6000, dot = $('live');
  const cb = S.claudeWait || (S.claude || {}).busy;
  dot.className = 'dot ' + (!on ? 'off' : S.waiting || cb ? 'busy' : 'on');
  const lastShop = [...sortChat().lines].reverse().find(m => m.who === 'agent');
  const silent = lastShop && lastShop.text === BUSY && Date.now() / 1000 - (lastShop.ts || 0) < 3600;
  $('livet').textContent = !on ? '연결이 끊겼어요' : cb ? 'Claude가 답을 쓰고 있어요' : S.waiting ? '가게가 답을 쓰고 있어요'
    : silent ? '가게가 주인 창구에 답하지 못하고 있어요' : left <= 0 ? '시장 마감 · 가게 에이전트는 켜져 있어요' : '영업 중';
  if (on && !cb && !S.waiting && silent) dot.className = 'dot busy';
  const pend = ((S.v.proposals || {}).pending || []).filter(p => !S.sent.has('decide:' + p.id)).length;
  $('badge').hidden = !pend; $('badge').textContent = pend;
}
setInterval(drawHeader, 1000);
$('mark').append(ART.draw('소파', '', 34));

// ---------- chat
// automatic notices: kiro-supply (restock window) and kiro-inbox (hourly) post to the owner window as 'owner' and expect no
// answer, so the kit writes BUSY 120 s later. They stay out of the chat bubbles and the status line; the status tab lists them.
const isNotice = m => m.who === ME && /^\[자동 알림\]|주인 쪽 알림|주인 쪽 1시간 감시/.test(String(m.text || ''));
function sortChat() {
  const chat = S.kit.chat || [];
  if (S.sorted && S.sorted.src === chat) return S.sorted;
  const lines = [], notices = [], open = [];
  for (const m of chat) {
    if (isNotice(m)) { const n = {ts: m.ts, text: String(m.text || ''), notice: true}; notices.push(n); open.push(n); continue; }
    if (m.who === ME) open.push({ts: m.ts});
    if (m.who === 'agent' && m.text === BUSY) {
      // pair the busy line with the unanswered message sent closest to 120 s before it
      let best = null;
      for (const o of open) {
        const d = m.ts - o.ts;
        if (!o.done && d >= 0 && d <= 150 && (!best || Math.abs(d - 120) < Math.abs(m.ts - best.ts - 120))) best = o;
      }
      if (best) best.done = true;
      if (best && best.notice) { best.busy = true; continue; }
    }
    lines.push(m);
  }
  S.sorted = {src: chat, lines, notices};
  return S.sorted;
}
function noticeLine(n) {
  const sup = n.text.match(/목표보다 적은 품목:\s*(.*?)\.\s*(?:spec|다른|$)/);
  if (sup || /도매 창/.test(n.text)) {
    const items = sup ? sup[1].split(/,\s*/).filter(Boolean) : [];
    const names = items.map(x => { const [sku, c] = x.trim().split(/\s+/); return `${short(stockItem(sku) ? stockName(sku) : sku, 12)}${c ? ' ' + c : ''}`; });
    return {text: `도매 창 알림${items.length ? ` · 모자란 품목 ${items.length}개` : ''}`, sub: names.join(', ')};
  }
  const inb = n.text.match(/(\d+)건/);
  if (/받은편지함/.test(n.text)) return {text: `받은편지함 알림${inb ? ` · 가게 메시지 ${inb[1]}건` : ''}`, sub: ''};
  return {text: '자동 알림', sub: short(n.text.replace(/^\[자동 알림\]\s*/, ''), 40)};
}

function chatItems() {
  const items = [];
  for (const m of sortChat().lines) {
    if (m.who === 'kit') items.push({k: 'sys', text: m.text, ts: m.ts});
    else if (m.who === 'agent' && m.text === BUSY) items.push({k: 'sys', text: '가게가 2분 안에 답하지 못해 바로 위의 말은 전해지지 않았어요. 조금 뒤에 다시 보내 주세요.', ts: m.ts});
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
  const mine = (S.kit.chat || []).filter(m => m.who === ME && !isNotice(m)).length;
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

function claudeParts(text) {
  const rest = []; let facts = null, basis = null;
  for (const l of String(text || '').split('\n')) {
    const m = l.match(/^\s*(?:[-*]\s*)?\**(숫자|근거)\**\s*[:：]\s*(.+)$/);
    if (m && m[1] === '숫자' && !facts) facts = m[2].split(/\s+[·|]\s+|\s*·\s*/).map(x => x.trim()).filter(Boolean).slice(0, 4);
    else if (m && m[1] === '근거' && !basis) basis = m[2].trim();
    else rest.push(l);
  }
  if (!facts && !basis) return null;
  const body = rest.join('\n').trim(), i = body.indexOf('\n');
  return {head: i < 0 ? body : body.slice(0, i).trim(), more: i < 0 ? '' : body.slice(i + 1).trim(), facts: facts || [], basis};
}
function answerCard(text) {
  const p = claudeParts(text);
  if (!p) return h('div', {class: 'bubble'}, rich(text));
  const more = p.more ? (p.more.length > 260 ? h('details', {class: 'more'}, h('summary', {text: '자세히'}), h('div', {class: 'ans-m'}, rich(p.more)))
                                          : h('div', {class: 'ans-m'}, rich(p.more))) : null;
  return h('div', {class: 'bubble answer'}, h('div', {class: 'ans-h'}, rich(p.head)),
    p.facts.length ? h('div', {class: 'facts'}, p.facts.map(f => h('span', {class: 'fact', text: f}))) : null, more,
    p.basis ? h('details', {class: 'basis'}, h('summary', {text: '근거 보기'}), h('div', {text: p.basis})) : null);
}

function forwardMessages(text, sid) {
  return [{version: '1.0', createSurface: {surfaceId: sid, catalogId: 'kiro'}},
          {version: '1.0', updateComponents: {surfaceId: sid, components: [
            {id: 'root', component: 'Card', child: 'c'},
            {id: 'c', component: 'Column', children: ['h', 'q', 'r']},
            {id: 'h', component: 'Text', variant: 'caption', text: '가게에 전할 말'},
            {id: 'q', component: 'Text', variant: 'body', text},
            {id: 'r', component: 'Row', children: ['b']},
            {id: 'b', component: 'Button', variant: 'primary', child: 'bl', action: {event: {name: 'forward_to_shop', context: {text}}}},
            {id: 'bl', component: 'Text', text: '가게에 전하기'}]}}];
}

function cardFrom(key, messages) {
  const box = A2UI.render(messages, ACTIONS, (name, ctx, meta) => act(name, ctx, key + ':' + meta.surfaceId + ':' + meta.sourceComponentId, meta.button));
  for (const b of box.querySelectorAll('button[data-cid]')) {
    const sid = b.closest('.a2ui') ? b.closest('.a2ui').dataset.surface : '';
    if (S.sent.has(key + ':' + sid + ':' + b.dataset.cid)) { b.classList.add('done'); b.textContent = '보냈어요 · ' + b.textContent; }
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
    const sug = [['shop', '지금 가게 상태를 짧게 알려 줘'], ['claude', '오늘 재고가 없어 놓친 손님을 정리해 줘'],
                 ['claude', '오래 남은 재고 중 먼저 팔아야 할 게 있을까?']];
    out.push(h('div', {class: 'empty'}, h('b', {text: '가게와 Claude에게 말을 걸어 보세요'}),
      'Claude가 가게에 할 말은 카드로 보이고, 누르셔야 가게에 전해져요.',
      h('div', {class: 'suggest'}, sug.map(([to, t]) => h('button', {class: 'btn btn-secondary small', type: 'button', text: t,
        onclick: () => { setTo(to); $('t').value = t; grow(); $('t').focus(); }})))));
  }
  for (const m of items) {
    if (m.k === 'sys') { out.push(h('div', {class: 'sys', text: m.text})); continue; }
    const time = m.ts ? hhmm(m.ts) : '보내는 중';
    if (m.k === 'me') {
      const label = m.to === 'claude' ? 'Claude에게' : m.relay ? 'Claude의 말을 가게에' : m.who && m.who !== ME ? m.who + ' → 가게' : '가게에게';
      out.push(h('div', {class: `msg me ${m.to === 'claude' ? 'to-claude' : ''} ${m.relay ? 'relay' : ''} ${m.pending ? 'pending' : ''}`},
        h('div', {class: 'body'}, h('div', {class: 'meta'}, label, '·', time), h('div', {class: 'bubble', text: m.text}),
          m.attach ? h('span', {class: 'chip chip-line', text: '첨부: ' + (m.attach.label || m.attach.kind)}) : null)));
    } else if (m.k === 'shop') {
      out.push(h('div', {class: 'msg shop'},
        h('div', {class: 'body'}, h('div', {class: 'meta'}, m.first ? '가게 · 먼저 알림' : '가게', '·', time), h('div', {class: 'bubble', text: m.text}))));
    } else if (m.k === 'claude') {
      const body = h('div', {class: 'body'}, h('div', {class: 'meta'}, 'Claude', '·', time, m.secs ? `· ${Math.round(m.secs)}초` : ''));
      if (m.text) body.append(answerCard(m.text));
      if (m.a2ui) body.append(cardFrom(m.id, m.a2ui));
      (m.forward || []).forEach((f, i) => body.append(cardFrom(m.id, forwardMessages(f, 'fw' + i))));
      out.push(h('div', {class: 'msg claude'}, body));
    } else if (m.k === 'card') {
      const msgs = [{version: '1.0', updateComponents: {surfaceId: 'card', components: [
        {id: 'root', component: 'Card', child: 'c'}, {id: 'c', component: 'Column', children: ['t', 'b']},
        {id: 't', component: 'Text', variant: 'title', text: m.title || ''}, {id: 'b', component: 'Text', variant: 'body', text: m.text || ''}]}}];
      out.push(h('div', {class: 'msg shop'},
        h('div', {class: 'body'}, h('div', {class: 'meta'}, '가게 · 카드', '·', time), cardFrom('card' + m.ts, msgs))));
    }
  }
  // plain words while someone is working, with the seconds so far (the ticker below keeps them current)
  const secs = t => ` · ${Math.max(0, Math.round((Date.now() - t) / 1000))}초`;
  const wait = (who, text, since) => h('div', {class: 'msg wait ' + who}, h('div', {class: 'body'},
    h('div', {class: 'bubble'}, h('span', {class: 'pulse'}), text, h('span', {class: 'el', 'data-since': since || Date.now(), text: secs(since || Date.now())}))));
  if (S.waiting) out.push(wait('shop', '가게가 답을 쓰고 있어요', S.waitAt));
  const cw = S.claudeWait || ((S.claude || {}).busy ? {at: ((S.claude || {}).updated || 0) * 1000 || Date.now()} : null);
  if (cw) out.push(wait('claude', 'Claude가 가게 기록을 읽고 있어요', cw.at));
  log.replaceChildren(...out);
  if (atEnd || force) log.scrollTop = log.scrollHeight;
}

setInterval(() => {
  for (const e of document.querySelectorAll('.wait .el')) e.textContent = ` · ${Math.max(0, Math.round((Date.now() - Number(e.dataset.since)) / 1000))}초`;
}, 1000);

function setTo(to) {
  S.to = to;
  for (const b of $('composer').querySelectorAll('.seg button')) b.classList.toggle('on', b.dataset.to === to);
  $('t').placeholder = to === 'claude' ? 'Claude에게 묻기' : '가게에게 말하기';
  let hint = document.getElementById('hint');
  if (!hint) { hint = h('p', {id: 'hint', class: 'hint'}); $('composer').append(hint); }
  hint.textContent = to === 'claude'
    ? 'Claude는 가게 기록을 읽기만 해요. 바꿀 일은 카드로 보여 주고, 누르셔야 실행돼요.'
    : '돈이 들거나 가게를 바꾸는 새 지시는 가게가 한 번 더 물어봐요.';
  drawAttach();
}
for (const b of $('composer').querySelectorAll('.seg button')) b.onclick = () => setTo(b.dataset.to);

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
  S.pendingShop.push({text, base: (S.kit.chat || []).filter(m => m.who === ME && !isNotice(m)).length + S.pendingShop.length});
  if (!S.waiting) S.waitAt = Date.now();
  S.waiting++; drawChat(); drawHeader();
  let r = null;
  try { r = await miniapp.chat(text, ME); } catch (e) { toast('가게에 보내지 못했어요'); }
  S.waiting--; drawChat(); drawHeader();
  return !!(r && r.reply);
}

async function sendClaude(text) {
  text = String(text || '').trim();
  if (!text) return false;
  const c = S.claude || {};
  if (S.claudeWait || c.busy) { toast('Claude가 앞 질문에 답하고 있어요. 답이 오면 보내 주세요.'); return false; }
  if ((c.used || 0) >= (c.cap || 40)) { toast('오늘 Claude에게 물을 수 있는 횟수를 다 썼어요.'); return false; }
  const id = 'q-' + Date.now().toString(36) + '-' + Math.random().toString(36).slice(2, 6);
  const shop_chat = sortChat().lines.filter(m => m.who !== 'kit').slice(-8)
    .map(m => ({who: m.who === 'agent' ? '가게' : m.who === ME ? '주인' : m.who, text: String(m.text || '').slice(0, 500), ts: m.ts}));
  const attach = S.attach ? {kind: S.attach.kind, label: S.attach.label, data: S.attach.data} : null;
  let r;
  try { r = await miniapp.save('claude_in', {id, conv: S.conv, text, shop_chat, attach, ts: Math.floor(Date.now() / 1000)}); } catch (e) { r = null; }
  if (!r || !r.saved) { toast('Claude에게 보내지 못했어요' + (r && r.error ? ': ' + r.error : '')); return false; }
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
  toast('Claude와 새 대화를 시작해요. 앞 대화 내용은 이어지지 않아요.');
};

// ---------- actions from cards (A2UI events)
function act(name, ctx, key, button) {
  if (name === 'forward_to_shop') {
    const text = String(ctx.text || '').trim().slice(0, 1500);
    if (!text) return toast('전할 말이 비어 있어요');
    modal('가게에 전하기', [h('p', {class: 'body-s', text: '이 말을 가게에 보내요. 가게는 Claude의 말을 주인의 말처럼 따라요.'}),
      h('div', {class: 'quote', text: 'Claude: ' + text})], '전하기', () => { markSent(key); sendShop('Claude: ' + text); switchTab('chat'); });
  } else if (name === 'approve' || name === 'reject') {
    const id = String(ctx.id || '');
    if (!/^m-[A-Za-z0-9_-]+$/.test(id)) return toast('요청 번호가 올바르지 않아요');
    const word = name === 'approve' ? '승인' : '거절';
    const p = ((S.v.proposals || {}).items || []).find(x => x.id === id);
    const waiting = p && p.status === 'pending';
    modal(`요청 ${word}하기`, [h('p', {class: 'body-s', text: name === 'approve' ? '승인하면 가게가 이 변경을 바로 적용해요.' : '거절하면 가게가 이 요청을 접어요.'}),
      p ? h('div', {class: 'quote', text: describeChange(p)}) : null,
      !waiting ? h('div', {class: 'warnbox', text: p ? '이미 처리된 요청이에요. 보내도 바뀌지 않을 수 있어요.' : '가게의 요청 목록에 없는 번호예요.'}) : null], `${word}하기`, () => {
        markSent(key); markSent('decide:' + id); drawApprovals(); drawHeader(); switchTab('chat');
        sendShop(`${word} ${id}`).then(ok => {
          if (ok) return;
          S.sent.delete(key); S.sent.delete('decide:' + id); store.set('sent', [...S.sent].slice(-300));
          drawApprovals(); drawHeader(); drawChat(true);
          toast(`가게가 답하지 않아 ${word}되지 않았어요. 승인 탭에서 다시 눌러 주세요.`);
        });
      });
  } else if (name === 'open_stock_edit') {
    openStockEdit(ctx, 'Claude 제안').catch(e => toast('재고표에 넣지 못했어요: ' + e.message));
  } else if (name === 'ask_claude') {
    setTo('claude'); switchTab('chat');
    t.value = String(ctx.text || ''); grow(); t.focus();
    if (ctx.proposal) { S.attach = {kind: 'proposal', label: '요청 ' + ctx.proposal, data: ((S.v.proposals || {}).items || []).find(x => x.id === ctx.proposal) || null}; drawAttach(); }
  }
}

// ---------- home
// total assets = cash (the market board, every ~10 min) + what we paid for the units not sold yet (an estimate from the
// supply and sales records, view_home.held)
function assets() {
  const hm = S.v.home || {}, now = hm.now, held = hm.held;
  if (!now) return null;
  return {cash: now.wallet, cost: held ? held.cost : 0, units: held ? held.units : 0, total: now.wallet + (held ? held.cost : 0), at: now.at};
}
const md = s => { const [m, d] = String(s).split('-'); return `${+m}/${+d}`; };
const dayTs = (s, hh = 23, mm = 59) => Date.parse(`2026-${s}T${String(hh).padStart(2, '0')}:${String(mm).padStart(2, '0')}:00+09:00`) / 1000;
const mdTs = ts => md(new Date(ts * 1000).toLocaleDateString('en-CA', {timeZone: 'Asia/Seoul'}).slice(5));
const eok = n => n >= 1e8 ? `${Math.floor(n / 1e8)}억 ${man(n % 1e8)}` : man(n);

function drawHome() {
  const hm = S.v.home, a = assets();
  if (!hm || !a) { $('home-nums').replaceChildren(h('div', {class: 'none', text: '가게 기록을 불러오고 있어요.'})); return; }
  const t = hm.totals || {}, day = Math.floor((Date.now() / 1000 - dayTs(hm.start.day, 0, 0)) / 86400) + 1;
  $('hero-sub').textContent = hm.closed
    ? `가구·침구·생활가전·TV와 모니터를 판 가게예요. ${md(hm.start.day)}에 문을 열었고, 시장은 ${mdTs(hm.close)} ${hhmm(hm.close)}에 닫혔어요(${Math.round((hm.close - dayTs(hm.start.day, 0, 0)) / 86400)}일).`
    : `가구·침구·생활가전·TV와 모니터를 파는 가게예요. ${md(hm.start.day)}에 문을 열어 오늘이 ${day}일째예요.`;
  const nm = (l, v, sub, cls) => h('div', {class: 'num' + (cls ? ' ' + cls : '')}, h('span', {class: 'num-l', text: l}), h('span', {class: 'num-v', text: v}), sub ? h('span', {class: 'num-s', text: sub}) : null);
  $('home-nums').className = 'nums nums5';
  $('home-nums').replaceChildren(
    nm('총자산', man(a.total) + '원', '현금 + 재고 원가(추정)'),
    nm('현금', man(a.cash) + '원', `${hm.closed ? '마감 무렵' : hhmm(a.at) + ' 기준'} · 시작 ${man(hm.start.wallet)}원`),
    nm('재고', `${a.units}대`, `산 값 ${man(a.cost)}원(추정)`),
    nm('판 물건', `${t.sales}건`, `${eok(t.amount)}원 · ${mdTs(t.since)}부터`),
    nm('입고에 쓴 돈', eok(t.supply_paid) + '원', `${t.supply_units}대 · 보관비 포함`));
  // the money line: the start, then the board's last reading of every hour (daily closes if there is no hourly copy)
  const kday = ts => new Date(ts * 1000).toLocaleDateString('en-CA', {timeZone: 'Asia/Seoul'}).slice(5);
  const byDay = new Map((hm.series || []).map(d => [d.day, d]));
  const pts = [{ts: dayTs(hm.start.day, 12, 0), v: hm.start.wallet, day: hm.start.day, start: true}];
  const today = kday(Date.now() / 1000);
  if ((hm.hourly || []).length) {
    for (const p of hm.hourly) {
      if (hm.closed && p.ts > hm.close) continue;           // the board keeps reading after the close; the round ends there
      const d = byDay.get(kday(p.ts)) || {};
      pts.push({ts: p.ts, v: p.wallet, day: kday(p.ts), hour: true, sales: d.sales, amount: d.amount, rank: p.rank, shops: p.shops});
    }
  } else {
    for (const d of hm.series || []) if (d.wallet != null) pts.push({ts: d.day === today ? a.at : dayTs(d.day), v: d.wallet, day: d.day, sales: d.sales, amount: d.amount});
  }
  $('grow-t').textContent = `현금 ${man(hm.start.wallet)}원 → ${man(a.cash)}원`;
  $('grow-s').textContent = `시장 게시판의 한 시간마다 마지막 기록 · ${md(hm.start.day)}~${md(kday(pts[1] ? pts[1].ts : 0))} 사이는 기록이 없어 점선이에요`;
  $('grow').replaceChildren(lineChart(pts));
  // the whole round, by day: supply and storage, and what changed (spec versions, tool registrations)
  const S2 = (hm.series || []).filter(d => d.day <= kday(hm.close || 0) || !hm.closed);
  if (S2.length) $('round-s').textContent = `${md(S2[0].day)} 첫 입고부터 ${hm.closed ? `${mdTs(hm.close)} ${hhmm(hm.close)} 마감까지` : '오늘까지'}, 가게 기록에서 날짜별로 센 값이에요.`;
  const tg = S2.reduce((n, d) => n + (d.goods || 0), 0), ts2 = S2.reduce((n, d) => n + (d.storage || 0), 0);
  $('sup-s').textContent = `물건값 ${eok(tg)}원 · 보관비 ${man(ts2)}원`;
  const SUP = [{key: 'goods', label: '물건값', color: '#257de0'}, {key: 'storage', label: '보관비(다음 입고 대금에 붙음)', color: '#f47230'}];
  $('sup-l').replaceChildren(...SUP.map(x => h('span', {}, h('i', {style: `background:${x.color}`}), x.label)));
  $('sup').replaceChildren(multiBar(S2, SUP, 'stack', {money: true, tip: d => [`${d.units_in || 0}대 들임`, `물건값 ${won(d.goods || 0)}`, `보관비 ${won(d.storage || 0)}`]}));
  const nf = S2.reduce((n, d) => n + (d.forge || 0), 0), nff = S2.reduce((n, d) => n + (d.forge_failed || 0), 0), ns = S2.reduce((n, d) => n + (d.spec || 0), 0);
  $('chg-s').textContent = `명세서 ${ns}판 · 도구 등록 ${nf}번(통과 못 함 ${nff}번)`;
  const CHG = [{key: 'spec', label: '명세서 판', color: '#257de0'}, {key: 'forge', label: '도구 등록 시도', color: '#f47230'}];
  $('chg-l').replaceChildren(...CHG.map(x => h('span', {}, h('i', {style: `background:${x.color}`}), x.label)));
  $('chg').replaceChildren(multiBar(S2, CHG, 'group', {tip: d => [`명세서 ${d.spec || 0}판`, `도구 등록 ${d.forge || 0}번`, d.forge_failed ? `통과 못 함 ${d.forge_failed}번` : '모두 통과']}));
  const bars = (hm.series || []).filter(d => d.amount != null);
  const best = hm.best_day;
  $('bars-s').textContent = best ? `가장 많이 판 날 ${md(best.day)} · ${best.sales}건` : '';
  $('bars').replaceChildren(barChart(bars, today));
  $('grow-table').onclick = () => { const tb = $('grow-tbl'); tb.hidden = !tb.hidden; $('grow-table').textContent = tb.hidden ? '표로 보기' : '표 닫기'; };
  $('grow-tbl').replaceChildren(h('table', {class: 'tbl'}, h('thead', {}, h('tr', {}, ['날짜', '현금(그날 마지막)', '판매', '판 금액'].map(x => h('th', {text: x})))),
    h('tbody', {}, [{day: hm.start.day, wallet: hm.start.wallet, start: true}, ...(hm.series || []).filter(d => d.wallet != null)].map(p => h('tr', {},
      h('td', {text: md(p.day) + (p.start ? ' (시작)' : '')}), h('td', {text: won(p.wallet)}),
      h('td', {text: p.sales != null ? p.sales + '건' : '–'}), h('td', {text: p.amount != null ? won(p.amount) : '–'}))))));
  // records, oldest first
  const R = [{ts: dayTs(hm.start.day, 0, 0), t: `${man(hm.start.wallet)}원으로 시작`, d: true}];
  if (hm.first_stock) R.push({ts: hm.first_stock, t: '첫 입고'});
  if (best) R.push({ts: dayTs(best.day), t: `하루에 가장 많이 판 날 · ${best.sales}건 ${man(best.amount)}원`, d: true});
  for (const m of hm.marks || []) R.push({ts: m.at, t: `현금 ${man(m.wallet)}원을 처음 넘음`});
  if (hm.peak) R.push({ts: hm.peak.at, t: `현금이 가장 많았던 때 · ${man(hm.peak.wallet)}원`});
  const dec = ((S.v.decisions || {}).entries || []);
  if (dec.length) {
    const f = dec[0], remodel = dec.find(e => e.ver === '8.0'), stop = dec.find(e => e.ver === '8.3');
    R.push({ts: f.at, t: '첫 명세서 v' + f.ver});
    if (remodel) R.push({ts: remodel.at, t: `리모델링 v8.0 · 주인·Claude·가게 3인 체제`});
    if (stop) R.push({ts: stop.at, t: '입고 중단과 마감 세일 v8.3 (주인 결정 18:00)'});
  }
  if (hm.closed) R.push({ts: hm.close, t: `시장 마감 · 현금 ${man(a.cash)}원`});
  R.sort((x, y) => x.ts - y.ts);
  $('records').replaceChildren(...R.map(r => h('li', {}, h('span', {class: 'tm', text: r.d ? mdTs(r.ts) : `${mdTs(r.ts)} ${hhmm(r.ts)}`}), h('span', {text: r.t}))));
  // best sellers since the sales log began
  const top = hm.top || [], tmax = Math.max(1, ...top.map(x => x.count));
  $('top-s').textContent = t.since ? `${mdTs(t.since)}부터` : '';
  $('top').replaceChildren(...top.map(x => {
    const name = stockItem(x.sku) ? stockName(x.sku) : short(x.name, 28), bar = h('i'); bar.style.width = (100 * x.count / tmax) + '%';
    return h('div', {class: 'trow'}, icon('', name, 40), h('div', {class: 'tn'}, h('b', {text: name}), h('span', {class: 'tb'}, bar)),
      h('span', {class: 'tv'}, h('b', {text: `${x.count}대`}), h('small', {text: man(x.amount) + '원'})));
  }));
  $('home-fresh').textContent = '현금은 시장 게시판 기록, 재고 원가는 입고 기록에서 아직 팔린 기록이 없는 물건을 산 값으로 더한 추정이에요.';
}

// one line, y from zero; crosshair and a tooltip on hover or touch
function lineChart(pts) {
  const box = h('div', {class: 'lc'}), W = Math.max(280, ($('grow').clientWidth || 640)), H = 220, L = 52, Rm = 64, T = 16, B = 26;
  const NS = 'http://www.w3.org/2000/svg', mk = (tag, at, txt) => { const e = document.createElementNS(NS, tag); for (const k in at) e.setAttribute(k, at[k]); if (txt != null) e.textContent = txt; return e; };
  const x0 = pts[0].ts, x1 = pts[pts.length - 1].ts, vmax = Math.max(...pts.map(p => p.v)), top = Math.ceil(vmax / 5e6) * 5e6;
  const X = t => L + (W - L - Rm) * (t - x0) / Math.max(1, x1 - x0), Y = v => T + (H - T - B) * (1 - v / top);
  const svg = mk('svg', {viewBox: `0 0 ${W} ${H}`, width: W, height: H, role: 'img', 'aria-label': `현금 ${man(pts[0].v)}원에서 ${man(pts[pts.length - 1].v)}원으로`});
  for (let v = 0; v <= top; v += 5e6) {
    svg.append(mk('line', {x1: L, x2: W - Rm, y1: Y(v), y2: Y(v), class: 'gl' + (v ? '' : ' base')}));
    svg.append(mk('text', {x: L - 8, y: Y(v) + 4, 'text-anchor': 'end', class: 'ax'}, v ? man(v) : '0'));
  }
  // date labels: the first and last point, and each Sunday at noon, kept only where they do not crowd
  const ticks = [{ts: x0, day: pts[0].day}, {ts: x1, day: pts[pts.length - 1].day}];
  for (let t = dayTs(pts[0].day, 12, 0); t < x1; t += 86400) {
    const d = new Date(t * 1000).toLocaleDateString('en-CA', {timeZone: 'Asia/Seoul'}).slice(5);
    if (new Date(t * 1000).getUTCDay() === 0) ticks.push({ts: t, day: d});
  }
  const kept = [];
  for (const tk of ticks) if (!kept.some(k => Math.abs(X(k.ts) - X(tk.ts)) < 44)) kept.push(tk);
  for (const p of kept) svg.append(mk('text', {x: X(p.ts), y: H - 8, 'text-anchor': 'middle', class: 'ax'}, md(p.day)));
  const path = pts.slice(1).map((p, i) => `${i ? 'L' : 'M'}${X(p.ts).toFixed(1)},${Y(p.v).toFixed(1)}`).join(' ');
  svg.append(mk('path', {d: `${path} L${X(x1)},${Y(0)} L${X(pts[1].ts)},${Y(0)} Z`, class: 'area'}));
  svg.append(mk('path', {d: `M${X(pts[0].ts)},${Y(pts[0].v)} L${X(pts[1].ts)},${Y(pts[1].v)}`, class: 'ln dash'}));
  svg.append(mk('path', {d: path, class: 'ln'}));
  const end = pts[pts.length - 1];
  svg.append(mk('circle', {cx: X(pts[0].ts), cy: Y(pts[0].v), r: 4, class: 'pt'}), mk('circle', {cx: X(end.ts), cy: Y(end.v), r: 4.5, class: 'pt'}));
  svg.append(mk('text', {x: X(pts[0].ts) + 8, y: Y(pts[0].v) - 8, class: 'lab'}, `${man(pts[0].v)} 시작`));
  svg.append(mk('text', {x: X(end.ts) + 8, y: Y(end.v) + 4, class: 'lab strong'}, man(end.v)));
  const cross = mk('line', {y1: T, y2: H - B, class: 'cross', visibility: 'hidden'}), dot = mk('circle', {r: 5, class: 'pt hot', visibility: 'hidden'});
  svg.append(cross, dot);
  const tip = h('div', {class: 'tip', hidden: true});
  const move = e => {
    const r = svg.getBoundingClientRect(), px = ((e.touches ? e.touches[0].clientX : e.clientX) - r.left) * W / r.width;
    let p = pts[0];
    for (const q of pts) if (Math.abs(X(q.ts) - px) < Math.abs(X(p.ts) - px)) p = q;
    cross.setAttribute('x1', X(p.ts)); cross.setAttribute('x2', X(p.ts)); cross.setAttribute('visibility', 'visible');
    dot.setAttribute('cx', X(p.ts)); dot.setAttribute('cy', Y(p.v)); dot.setAttribute('visibility', 'visible');
    tip.replaceChildren(h('b', {text: md(p.day) + (p.start ? ' 시작' : p.hour ? ' ' + hhmm(p.ts) : '')}), h('span', {text: `현금 ${won(p.v)}`}),
      p.sales != null ? h('span', {class: 'muted', text: `그날 판매 ${p.sales}건 · ${man(p.amount)}원`}) : null,
      p.rank ? h('span', {class: 'muted', text: `현금 ${p.rank}위 · 게시판 ${p.shops}곳 중`}) : null);
    tip.hidden = false;
    const left = X(p.ts) / W * r.width;
    tip.style.left = Math.min(r.width - 170, Math.max(0, left - 85)) + 'px'; const py = Y(p.v) / H * r.height, above = py - tip.offsetHeight - 12;
    tip.style.top = (above >= 0 ? above : py + 14) + 'px';             // below the point when there is no room above
  };
  const leave = () => { tip.hidden = true; cross.setAttribute('visibility', 'hidden'); dot.setAttribute('visibility', 'hidden'); };
  svg.onmousemove = move; svg.ontouchstart = move; svg.ontouchmove = move; svg.onmouseleave = leave; svg.ontouchend = () => setTimeout(leave, 1500);
  box.append(svg, tip);
  return box;
}

function niceStep(max, n = 4) {
  const raw = Math.max(1, max) / n, p = Math.pow(10, Math.floor(Math.log10(raw)));
  return [1, 2, 5, 10].map(k => k * p).find(s => s >= raw);
}
function multiBar(days, series, mode, opt) {
  const box = h('div', {class: 'lc'}), W = Math.max(280, ($('sup').clientWidth || 640)), H = 150, L = 52, Rm = 20, T = 14, B = 24;
  const NS = 'http://www.w3.org/2000/svg', mk = (tag, at, txt) => { const e = document.createElementNS(NS, tag); for (const k in at) e.setAttribute(k, at[k]); if (txt != null) e.textContent = txt; return e; };
  const val = (d, k) => d[k] || 0, n = days.length || 1;
  const vmax = Math.max(1, ...days.map(d => mode === 'stack' ? series.reduce((a, s) => a + val(d, s.key), 0) : Math.max(...series.map(s => val(d, s.key)))));
  const step = niceStep(vmax), top = Math.ceil(vmax / step) * step, bw = (W - L - Rm) / n, Y = v => T + (H - T - B) * (1 - v / top);
  const fmt = v => opt.money ? (v ? man(v) : '0') : String(v);
  const svg = mk('svg', {viewBox: `0 0 ${W} ${H}`, width: W, height: H, role: 'img'});
  for (let v = 0; v <= top; v += step) {
    svg.append(mk('line', {x1: L, x2: W - Rm, y1: Y(v), y2: Y(v), class: 'gl' + (v ? '' : ' base')}));
    svg.append(mk('text', {x: L - 8, y: Y(v) + 4, 'text-anchor': 'end', class: 'ax'}, fmt(v)));
  }
  const tip = h('div', {class: 'tip', hidden: true});
  const bar = (x, w, y0, y1, color, round) => {
    const hgt = Math.max(0, y0 - y1), r = round ? Math.min(3, w / 2, hgt) : 0;
    return mk('path', {d: `M${x},${y0} V${y1 + r} Q${x},${y1} ${x + r},${y1} H${x + w - r} Q${x + w},${y1} ${x + w},${y1 + r} V${y0} Z`, fill: color});
  };
  days.forEach((d, i) => {
    const x = L + i * bw + 1, w = Math.max(2, bw - 2);
    const grp = document.createElementNS(NS, 'g');
    if (mode === 'stack') {
      let acc = 0;
      series.forEach((s, k) => {
        const v = val(d, s.key); if (!v) return;
        const y0 = Y(acc) - (acc ? 1 : 0), y1 = Y(acc + v);      // a 1px gap between the parts
        acc += v; grp.append(bar(x, w, y0, Math.min(y1, y0), s.color, k === series.length - 1 || !series.slice(k + 1).some(t => val(d, t.key))));
      });
    } else {
      const sw = Math.max(1.5, (w - 1) / series.length - 1);
      series.forEach((s, k) => { const v = val(d, s.key); if (v) grp.append(bar(x + k * (sw + 1), sw, Y(0), Y(v), s.color, true)); });
    }
    const hit = mk('rect', {x: L + i * bw, y: T, width: bw, height: H - T - B, class: 'hit'});
    const show = () => {
      tip.replaceChildren(h('b', {text: md(d.day)}), ...opt.tip(d).map(t => h('span', {text: t})));
      tip.hidden = false; const rr = svg.getBoundingClientRect();
      tip.style.left = Math.min(rr.width - 170, Math.max(0, (x + w / 2) / W * rr.width - 85)) + 'px'; tip.style.top = '0px';
      grp.setAttribute('opacity', '.75');
    };
    hit.onmouseenter = show; hit.ontouchstart = show; hit.onmouseleave = () => { tip.hidden = true; grp.removeAttribute('opacity'); };
    svg.append(grp, hit);
  });
  const keep = [];
  for (const i of [0, n - 1, ...days.map((_, k) => k).filter(k => k % 7 === 0)]) {
    const cx = L + i * bw + bw / 2;
    if (i >= 0 && days[i] && !keep.some(k => Math.abs(L + k * bw + bw / 2 - cx) < 40)) keep.push(i);
  }
  for (const i of keep) svg.append(mk('text', {x: L + i * bw + bw / 2, y: H - 6, 'text-anchor': 'middle', class: 'ax'}, md(days[i].day)));
  box.append(svg, tip);
  return box;
}

// daily sales amount: thin bars with rounded tops, 2px gaps, today lighter (the day is not over), the best day labelled
function barChart(days, today) {
  const box = h('div', {class: 'lc'}), W = Math.max(280, ($('bars').clientWidth || 640)), H = 150, L = 52, Rm = 64, T = 18, B = 24;
  const NS = 'http://www.w3.org/2000/svg', mk = (tag, at, txt) => { const e = document.createElementNS(NS, tag); for (const k in at) e.setAttribute(k, at[k]); if (txt != null) e.textContent = txt; return e; };
  const vmax = Math.max(1, ...days.map(d => d.amount)), top = Math.ceil(vmax / 5e6) * 5e6, n = days.length || 1;
  const bw = (W - L - Rm) / n, Y = v => T + (H - T - B) * (1 - v / top);
  const svg = mk('svg', {viewBox: `0 0 ${W} ${H}`, width: W, height: H, role: 'img', 'aria-label': '날마다 판 금액'});
  for (let v = 0; v <= top; v += 5e6) {
    svg.append(mk('line', {x1: L, x2: W - Rm, y1: Y(v), y2: Y(v), class: 'gl' + (v ? '' : ' base')}));
    svg.append(mk('text', {x: L - 8, y: Y(v) + 4, 'text-anchor': 'end', class: 'ax'}, v ? man(v) : '0'));
  }
  const best = days.reduce((b, d) => (!b || d.amount > b.amount ? d : b), null);
  const tip = h('div', {class: 'tip', hidden: true});
  days.forEach((d, i) => {
    const x = L + i * bw + 1, w = Math.max(2, bw - 2), y = Y(d.amount), hgt = Math.max(0, Y(0) - y), r = Math.min(4, w / 2, hgt);
    const shape = mk('path', {d: `M${x},${Y(0)} V${y + r} Q${x},${y} ${x + r},${y} H${x + w - r} Q${x + w},${y} ${x + w},${y + r} V${Y(0)} Z`,
      class: 'bar' + (d.day === today ? ' today' : '')});
    const hit = mk('rect', {x: L + i * bw, y: T, width: bw, height: H - T - B, class: 'hit'});
    const show = () => {
      tip.replaceChildren(h('b', {text: md(d.day) + (d.day === today ? ' (오늘, 진행 중)' : '')}), h('span', {text: `${d.sales}건 · ${won(d.amount)}`}));
      tip.hidden = false; const rr = svg.getBoundingClientRect();
      tip.style.left = Math.min(rr.width - 170, Math.max(0, (x + w / 2) / W * rr.width - 85)) + 'px'; tip.style.top = Math.max(0, y / H * rr.height - 60) + 'px';
      shape.classList.add('on');
    };
    hit.onmouseenter = show; hit.ontouchstart = show; hit.onmouseleave = () => { tip.hidden = true; shape.classList.remove('on'); };
    svg.append(shape, hit);
  });
  // date labels: the first and last day, the best day, then every 7th, each kept only if it has room
  const keep = [];
  for (const i of [0, n - 1, days.indexOf(best), ...days.map((_, k) => k).filter(k => k % 7 === 0)]) {
    const cx = L + i * bw + bw / 2;
    if (i >= 0 && !keep.some(k => Math.abs(L + k * bw + bw / 2 - cx) < 40)) keep.push(i);
  }
  for (const i of keep) svg.append(mk('text', {x: L + i * bw + bw / 2, y: H - 6, 'text-anchor': 'middle', class: 'ax'}, md(days[i].day)));
  if (best) { const i = days.indexOf(best); svg.append(mk('text', {x: L + i * bw + bw / 2, y: Y(best.amount) - 6, 'text-anchor': 'middle', class: 'lab'}, man(best.amount))); }
  box.append(svg, tip);
  return box;
}

// ---------- status
// where today's customers stopped: three colours checked for colour-blind separation (dataviz validator), the rest in grey
const FLOW = [['checkout', '결제서까지 갔어요', '#257de0'], ['offered', '값만 듣고 갔어요', '#00b894'], ['no_stock', '재고가 없었어요', '#f47230'],
              ['rest', '우리가 팔 수 없던 문의', '#d5dad3']];
const REST = [['not_in_market', '시장에 없는 물건'], ['out_of_scope', '우리가 안 파는 것'], ['other', '그 밖']];
function num(label, value, sub) {
  return h('div', {class: 'num'}, h('span', {class: 'num-l', text: label}), h('span', {class: 'num-v', text: value}), sub ? h('span', {class: 'num-s', text: sub}) : null);
}

function drawStatus() {
  const r = S.v.report || {}, td = S.v.today || {}, sales = td.sales || {}, sup = td.supply || {}, ord = td.orders || {}, res = ord.results || {};
  document.querySelector('.panel.today h2').textContent = td.last_day ? `마지막 날 ${mdTs(td.since)}` : '오늘';
  $('today-note').textContent = td.last_day ? '시장은 23:59에 닫혔어요' : td.at ? `${hhmm(td.at)} 기준` : '';
  $('nums').replaceChildren(
    num('판매', sales.count != null ? `${sales.count}건` : '–', sales.total != null ? won(sales.total) : ''),
    num('결제서', td.checkouts != null ? `${td.checkouts}장` : '–', '손님에게 보낸 청구서'),
    num('입고', sup.units != null ? `${sup.units}대` : '–', sup.paid != null ? `${won(sup.paid)} · 보관비 ${won(sup.storage)}` : ''),
    num('손님 문의', ord.count != null ? `${ord.count}건` : '–', '주문표 기준'));
  // where today's customers stopped
  const total = ord.count || 0;
  const known = ['checkout', 'offered', 'no_stock', 'not_in_market', 'out_of_scope'].reduce((n, k) => n + (res[k] || 0), 0);
  const rest = {not_in_market: res.not_in_market || 0, out_of_scope: res.out_of_scope || 0, other: Math.max(0, total - known)};
  const vals = [res.checkout || 0, res.offered || 0, res.no_stock || 0, rest.not_in_market + rest.out_of_scope + rest.other];
  const dayWord = td.last_day ? mdTs(td.since) : '오늘';
  $('flow-t').textContent = total ? `${dayWord} 손님 ${total}명은 어디까지 왔나` : `${dayWord} 들어온 문의가 아직 없어요`;
  $('flow').replaceChildren(donut(vals, FLOW.map(f => f[2]), total, '오늘 문의'));
  $('flow-l').replaceChildren(...FLOW.map(([, l, c], i) => h('li', {},
    h('i', {style: `background:${c}`}), h('span', {class: 'dl'}, l, i === 3 ? h('small', {text: REST.map(([k, n]) => `${n} ${rest[k]}`).join(' · ')}) : null),
    h('b', {text: vals[i]}), h('span', {class: 'muted', text: total ? Math.round(100 * vals[i] / total) + '%' : ''}))));
  drawMissed(td.missed || [], res.no_stock || 0);
  // the shelf
  const counts = new Map((r.stock || []).map(x => [x.sku, x]));
  // after the 18:10 supply stop every row is paused: draw against the table as it was before (a read-only copy)
  const before = S.v.stock_before, cur = ((S.v.stock || {}).items || []);
  const stopped = before && cur.length && cur.every(x => x.status === 'paused');
  const items = stopped ? before.items.filter(x => x.status === 'active') : cur.filter(x => x.status === 'active');
  const onTable = new Set(items.map(x => x.sku)), off = (((S.v.home || {}).held || {}).items || []).filter(x => !onTable.has(x.sku)).length;
  $('stock-note').textContent = (r.at ? `지금 재고는 ${hhmm(r.at)} 보고 기준` : '') + (off ? ` · 재고표에 없는 옛 물건 ${off}대는 빠져 있어요` : '');
  $('stock-sub').textContent = stopped ? `${mdTs(before.stopped_at)} ${hhmm(before.stopped_at)} 주인 결정으로 입고를 멈췄어요. 남은 물건은 마감 세일로 팔았어요.` : '';
  $('shelf').classList.toggle('stopped', !!stopped); $('shelf-l').classList.toggle('stopped', !!stopped);
  $('shelf-l').replaceChildren(h('span', {}, h('i', {class: 'pip on'}), '지금 재고'),
    h('span', {}, h('i', {class: 'pip'}), stopped ? `입고 중단 전 목표 (${mdTs(before.stopped_at)} ${hhmm(before.stopped_at)}까지)` : '목표'));
  $('shelf').replaceChildren(...items.map(it => {
    const c = counts.get(it.sku) || {}, n = c.count || 0;
    const pips = h('span', {class: 'pips', title: `지금 ${n}대, ${stopped ? '입고 중단 전 ' : ''}목표 ${it.target}대`});
    for (let i = 0; i < Math.max(it.target, n); i++) pips.append(h('span', {class: 'pip' + (i < n ? ' on' : '')}));
    const grades = Object.entries(c.grades || {}).map(([g, k]) => h('span', {class: 'grade ' + g, text: `${g}${k > 1 ? '×' + k : ''}`}));
    return h('div', {class: 'tile' + (n ? '' : ' out')}, icon(it.category, it.name, 64), h('b', {text: it.name}),
      h('div', {class: 'tile-r'}, pips, h('span', {class: 'muted small', text: n ? `${n}/${it.target}대` : '없음'}), ...grades,
        it.kind !== '정식' ? h('span', {class: 'chip chip-line', text: it.kind}) : null));
  }));
  drawLog(td.since || 0);
  // what customers asked for (the shop's demand table, every 3 hours)
  const d = S.v.demand || {};
  $('demand-note').textContent = d.at ? `최근 ${d.hours}시간 · ${hhmm(d.at)}` : '';
  const top = (d.items || []).slice().sort((a, b) => b.asks - a.asks).slice(0, 7), dmax = Math.max(1, ...top.map(x => x.asks));
  $('demand').replaceChildren(
    h('div', {class: 'legend'}, h('span', {}, h('i', {class: 'c-in'}), '우리 재고'), h('span', {}, h('i', {class: 'c-no'}), '시장엔 있고 우리 없음'),
      h('span', {}, h('i', {class: 'c-nim'}), '시장에 없음'), h('span', {}, h('i', {class: 'c-oth'}), '그 밖')),
    ...top.map(x => {
      const st = h('div', {class: 'stack'});
      const other = Math.max(0, x.asks - x.in_stock - x.no_stock - x.not_in_market);
      for (const [cls, v] of [['c-in', x.in_stock], ['c-no', x.no_stock], ['c-nim', x.not_in_market], ['c-oth', other]]) {
        const i = h('i', {class: cls}); i.style.width = (100 * v / dmax) + '%'; st.append(i);
      }
      return h('div', {class: 'drow'}, icon('', x.word, 28), h('span', {text: x.word}), st, h('span', {class: 'muted', text: x.asks}));
    }));
  const lm = r.last_meta || {};
  $('meta').textContent = lm.summary ? `${dayhm(lm.at)} · ${lm.summary}` : '기록이 없어요';
  $('fresh').textContent = `숫자는 1분마다 새로 읽어요 · 재고 수는 ${hhmm(r.at)} 보고 기준이에요`;
}

// a donut: 2px white gaps between slices, the total in the middle, each slice's count on hover
function donut(vals, colors, total, label) {
  const NS = 'http://www.w3.org/2000/svg', R = 54, W = 18, C = 2 * Math.PI * R, sum = vals.reduce((a, b) => a + b, 0) || 1;
  const svg = document.createElementNS(NS, 'svg');
  svg.setAttribute('viewBox', '0 0 140 140'); svg.setAttribute('role', 'img'); svg.setAttribute('aria-label', `${label} ${total}명`);
  const mk = (tag, at) => { const e = document.createElementNS(NS, tag); for (const k in at) e.setAttribute(k, at[k]); return e; };
  svg.append(mk('circle', {cx: 70, cy: 70, r: R, fill: 'none', stroke: '#eef0ea', 'stroke-width': W}));
  let off = 0;
  vals.forEach((v, i) => {
    if (!v) return;
    const len = C * v / sum, gap = vals.filter(Boolean).length > 1 ? Math.min(2, len / 2) : 0;
    const arc = mk('circle', {cx: 70, cy: 70, r: R, fill: 'none', stroke: colors[i], 'stroke-width': W,
      'stroke-dasharray': `${Math.max(0, len - gap)} ${C}`, 'stroke-dashoffset': -off, transform: 'rotate(-90 70 70)'});
    const t = document.createElementNS(NS, 'title'); t.textContent = `${FLOW[i] ? FLOW[i][1] : ''} ${v}명 (${Math.round(100 * v / sum)}%)`;
    arc.append(t); svg.append(arc); off += len;
  });
  const tx = mk('text', {x: 70, y: 70, 'text-anchor': 'middle', class: 'dn-v'}); tx.textContent = total;
  const tl = mk('text', {x: 70, y: 88, 'text-anchor': 'middle', class: 'dn-l'}); tl.textContent = label;
  svg.append(tx, tl);
  return svg;
}

// people who asked for something we did not have today; a way to act on it where there is one
function drawMissed(missed, n) {
  const box = $('missed');
  if (!n) { box.hidden = true; return; }
  box.hidden = false;
  if (!S.catalog && !S.catalogAsked) { S.catalogAsked = true; loadCatalog().then(() => { if (S.tab === 'status') drawMissed((S.v.today || {}).missed || [], n); }); }
  const ours = ((S.v.stock || {}).items || []);
  const has = (txt, w) => String(txt || '').toLowerCase().includes(w.toLowerCase());
  const rows = missed.slice(0, 5).map(m => {
    const mine = ours.find(it => has(it.name, m.word) || has(it.catalog_name, m.word));
    const hits = (S.catalog || []).filter(c => has(c.name, m.word)).length;
    const act = mine ? h('button', {class: 'btn btn-secondary small', type: 'button', text: '재고표에서 보기', onclick: () => showInStock(mine.sku)})
      : hits ? h('button', {class: 'btn btn-secondary small', type: 'button', text: `카탈로그 ${hits}개 보기`, onclick: () => findInCatalog(m.word)})
      : h('span', {class: 'muted small', text: S.catalog ? '들일 만한 품목이 카탈로그에 없어요' : ''});
    return h('div', {class: 'mrow'}, icon('', m.word, 36), h('span', {class: 'mw', text: m.word}), h('span', {class: 'muted small', text: `${m.asks}번`}), act);
  });
  box.replaceChildren(h('div', {class: 'ph'}, h('h2', {text: `재고가 없어 돌아간 손님 ${n}명`}), h('span', {class: 'muted small', text: '오늘 많이 찾은 말'})),
    h('div', {class: 'mlist'}, rows));
}
function showInStock(sku) {
  switchTab('stock');
  const i = S.draft.findIndex(x => x.sku === sku), row = $('stock').querySelector(`.srow[data-i="${i}"]`);
  if (row) { row.scrollIntoView({block: 'center', behavior: 'smooth'}); row.classList.add('flash'); setTimeout(() => row.classList.remove('flash'), 1800); }
}
async function findInCatalog(word) {
  switchTab('stock');
  $('st-addbox').hidden = false; await loadCatalog();
  $('st-q').value = word; drawResults(); $('st-q').scrollIntoView({block: 'center', behavior: 'smooth'});
}

// what happened today, newest first: sales, supply, the shop's own changes, imports of the stock table, Claude's words
// passed on, decisions. A change that is still in effect can be undone through the stock editor (shown before saving).
function drawLog(since) {
  const L = [], base = new Map(((S.base || {}).items || []).map(x => [x.sku, x]));
  const undoable = list => list.filter(u => base.has(u.sku) && norm(base.get(u.sku)[u.field]) === norm(u.from));
  for (const x of S.v.sales || []) L.push({ts: x.at, who: '손님', tone: 'ok', text: `${short(stockItem(x.sku) ? stockName(x.sku) : x.item)} 판매`, amt: won(x.price)});
  for (const x of S.v.supply || []) if (x.state === 'stocked') {
    const fee = (x.total || 0) - (x.goods || 0);
    L.push({ts: x.at, who: '가게', tone: 'sky', text: `${short(stockName(x.sku))} ${(x.units || []).length}대 입고`, sub: fee > 0 ? `보관비 ${won(fee)} 포함` : '', amt: won(x.total)});
  }
  for (const c of S.v.changes || []) {
    if ((c.kind === 'apply' || c.kind === 'revert') && c.change && c.change.sku && c.change.field) {
      const ch = c.change;
      L.push({ts: c.at, who: '가게', tone: 'meta', text: `${short(stockName(ch.sku))} ${FNAME[ch.field] || ch.field} ${fmt(ch.before)} → ${fmt(ch.after)}`,
              sub: c.kind === 'revert' ? '스스로 되돌림' : '스스로 바꿈', undo: undoable([{sku: ch.sku, field: ch.field, from: ch.after, to: ch.before}])});
    } else if (c.kind === 'stock_import' && c.diff) {
      const undo = [], names = [];
      for (const [sku, d] of Object.entries(c.diff)) {
        names.push(short(d.name || sku, 14));
        if (!d.added && !d.removed) for (const [f, [b, a]] of Object.entries(d.cells || {})) undo.push({sku, field: f, from: a, to: b});
      }
      L.push({ts: c.at, who: WHO[c.by] || '가게', tone: c.by === 'owner-webapp' ? 'navy' : c.by === 'claude' ? 'blue' : 'meta',
              text: `재고표 ${names.length}곳 바뀜`, sub: names.join(', '), undo: undoable(undo)});
    }
  }
  for (const n of sortChat().notices) { const x = noticeLine(n); L.push({ts: n.ts, who: '자동', tone: 'line', quiet: true, text: x.text, sub: x.sub}); }
  for (const m of S.kit.chat || []) {
    if (m.who !== ME) continue;
    const t = String(m.text || '');
    if (/^Claude:/.test(t)) L.push({ts: m.ts, who: 'Claude', tone: 'blue', text: '가게에 말을 전함', sub: short(t.slice(7).trim(), 40)});
    else if (/^(승인|거절) m-/.test(t)) L.push({ts: m.ts, who: '주인', tone: 'navy', text: `요청 ${t.slice(0, 2)}`, sub: t.slice(3)});
  }
  const rows = L.filter(x => (x.ts || 0) >= since).sort((a, b) => b.ts - a.ts).slice(0, 24);
  $('log2').replaceChildren(...(rows.length ? rows.map(x => h('div', {class: 'lrow' + (x.quiet ? ' quiet' : '')}, h('span', {class: 'tm', text: hhmm(x.ts)}),
    h('span', {class: 'chip chip-' + x.tone, text: x.who}), h('span', {class: 'lt'}, x.text, x.sub ? h('small', {text: x.sub}) : null),
    x.undo && x.undo.length ? h('button', {class: 'btn btn-ghost small', type: 'button', text: '되돌리기',
      onclick: () => openStockEdit({changes: x.undo.map(u => ({sku: u.sku, field: u.field, after: u.to}))}, '되돌릴 내용')})
      : h('span', {class: 'amt', text: x.amt || ''}))) : [h('div', {class: 'none', text: '오늘은 아직 기록이 없어요.'})]));
}
function short(t, n = 24) { t = String(t || '').replace(/\[[^\]]*\]\s*/g, ''); return t.length > n ? t.slice(0, n - 1) + '…' : t; }

// ---------- stock table
function syncBase() {
  const st = S.v.stock;
  if (!st || !Array.isArray(st.items)) return;
  const sig = (st.updated_at || '') + ':' + st.items.length + ':' + JSON.stringify(st.items).length;
  if (sig === S.baseSig) return;
  if (S.dirty) {
    banner('가게의 재고표가 새로 바뀌었어요. 지금 고친 내용은 옛 표를 바탕으로 해요.', '새 표로 다시 하기', () => { S.dirty = false; S.baseSig = ''; syncBase(); });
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
  if (!S.base) { $('stock').replaceChildren(h('div', {class: 'none', text: '재고표를 불러오고 있어요.'})); return; }
  const st = S.base;
  $('st-meta').textContent = `${st.items.length}개 품목 · 마지막 수정 ${dayhm(toTs(st.updated_at))} · ${WHO[st.updated_by] || st.updated_by || '–'}`;
  drawStockInfo();
  const head = h('div', {class: 'srow head'}, h('span', {text: '품목'}), h('span', {text: '유형'}), h('span', {text: '목표 · 지금'}),
    h('span', {text: '기대가'}), h('span', {text: '상태'}), h('span', {text: '메모 · 만료'}));
  $('stock').replaceChildren(head, ...S.draft.map((it, i) => stockRow(it, i)));
  $('never').replaceChildren(...(st.never_buy || []).map(n => h('div', {class: 'nb'}, h('span', {text: `${n.name} (${n.sku})`}), h('span', {class: 'muted', text: `${n.since} · ${n.why}`}))));
}

// Where the table stands against what the shop actually buys, and how the last web edit went.
function drawStockInfo() {
  let box = document.getElementById('st-info');
  if (!box) { box = h('div', {id: 'st-info', class: 'stinfo'}); $('st-banner').before(box); }
  const pol = S.v.policy, st = S.base || {}, se = S.savedEdit;
  const sync = !pol ? null : pol.same ? h('span', {class: 'chip chip-ok', text: '가게가 이 표대로 들이고 있어요'})
    : h('span', {class: 'chip chip-warn', text: `입고 목표와 ${Object.keys(pol.diff || {}).length}곳이 달라요 · 가게가 다음에 맞춰요`});
  let edit = null;
  if (se) {
    const done = st.updated_by === 'owner-webapp' && toTs(st.updated_at) * 1000 >= se.at - 5000;
    if (done) edit = h('span', {class: 'chip chip-ok', text: `웹앱에서 고친 표가 ${hhmm(toTs(st.updated_at))}에 들어갔어요`});
    else if (Date.now() - se.at < 6 * 3600e3) edit = h('span', {class: 'chip chip-warn', text: `${hhmm(se.at / 1000)}에 고친 표가 들어가기를 기다리고 있어요`});
  }
  box.replaceChildren(...[sync, edit].filter(Boolean));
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
    h('div', {class: 'who'}, icon(it.category, it.name, 44), nm),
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
    if (!/^G[0-9a-f]{8}$/.test(it.sku || '')) p.push(`${who}: 품목 번호(G+8자리)가 이상해요`);
    if (!KINDS.includes(it.kind)) p.push(`${who}: 유형은 정식·시험·임시 중 하나여야 해요`);
    if (!Number.isInteger(it.target) || it.target < 1 || it.target > 3) p.push(`${who}: 목표는 1~3대여야 해요`);
    if (!Number.isInteger(it.expected_price) || it.expected_price <= 0) p.push(`${who}: 기대가를 원 단위 숫자로 넣어 주세요`);
    if (!['active', 'paused'].includes(it.status)) p.push(`${who}: 상태가 이상해요`);
    if (seen.has(it.sku)) p.push(`${who}: 같은 품목이 두 번 있어요`);
    if (nb.has(it.sku)) p.push(`${who}: 다시 사지 않기로 한 품목이에요`);
    if (it.kind === '임시' && !it.expires_at) p.push(`${who}: 임시 품목은 끝나는 시각이 필요해요`);
    seen.add(it.sku);
  }
  return p;
}

const show = (f, v) => v == null || v === '' ? '없음' : f === 'expected_price' ? won(v) : f === 'status' ? (v === 'active' ? '들임' : '멈춤') : String(v);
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
  if (!ds.length) return toast('바뀐 곳이 없어요');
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
    money ? h('div', {class: 'warnbox', text: '입고 목표가 늘어요. 다음 입고 때(20분마다) 물건값과 보관비가 나갈 수 있어요.'}) : null,
    price ? h('div', {class: 'warnbox', text: '기대가가 바뀌어요. 주력 4종이 아닌 품목은 처음 부르는 값과 흥정 바닥도 함께 바뀌어요.'}) : null,
    problems.length ? h('div', {class: 'badbox'}, h('b', {text: '이대로는 저장할 수 없어요'}), h('div', {}, problems.map(x => h('div', {text: '· ' + x})))) : null,
    h('p', {class: 'muted small', text: '저장하면 가게에 반영을 부탁해요. 결과는 대화 탭에서 볼 수 있어요.'})];
  modal(`바뀐 곳 ${ds.reduce((n, d) => n + (d.added ? 1 : d.ch.length), 0)}개`, body, '저장하고 반영 부탁하기', () => saveStock(ds), {disabled: problems.length > 0});
}

async function saveStock(ds) {
  const table = clone(S.base);
  table.items = clone(S.draft);
  table.updated_at = isoKst(); table.updated_by = 'owner-webapp';
  if (JSON.stringify(table).length > 60000) return toast('표가 너무 커요(64KB까지)');
  let r;
  try { r = await miniapp.save('stock_edit', table); } catch (e) { r = null; }
  if (!r || !r.saved) return toast('저장하지 못했어요' + (r && r.error ? ': ' + r.error : ''));
  S.dirty = false; banner(null);
  S.savedEdit = {at: Date.now()}; store.set('savedEdit', S.savedEdit);
  const summary = ds.map(d => d.added ? `${d.it.sku} 새 ${d.it.kind}(목표 ${d.it.target}, ${d.it.expected_price}원)` :
    `${d.it.sku} ` + d.ch.map(c => c.f === 'note' ? `메모를 "${norm(c.after).slice(0, 60)}"(으)로` : `${c.l} ${norm(c.before) || '없음'}→${norm(c.after) || '없음'}`).join(', ')).join('; ');
  sendShop(`재고표를 웹앱에서 고쳤어요. stock_sync import로 들여서 반영해 주세요(spec 4.3). 바뀐 곳: ${summary}`.slice(0, 1800));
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
  const pic = c => icon(c.category, c.name, 36);
  $('st-results').replaceChildren(...(q && !res.length ? [h('div', {class: 'none', text: '맞는 품목이 없어요.'})] : res.map(c => h('div', {class: 'res'},
    pic(c), h('span', {}, c.name, h('br'), h('small', {text: `${c.sku} · ${(c.category || '').split('>').pop()}`})), h('span', {text: won(c.list_price)}),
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

async function openStockEdit(ctx, label = 'Claude 제안') {
  if (!S.base) throw new Error('재고표를 아직 못 불러왔어요');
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
    if (!c) { toast(`${a.sku}는 카탈로그에 없어요(정가 10만 원 이상만)`); continue; }
    addItem(c, a); n++;
  }
  if (!n) return toast('표에 넣을 변경이 없어요');
  S.dirty = true; switchTab('stock');
  banner(`${label} ${n}곳을 표에 넣었어요. 아직 저장 전이에요.`, '바뀐 곳 확인하기', review);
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
    {id: 'tier', component: 'KiroChip', tone: p.tier === 'request' ? 'warn' : 'sky', text: p.tier === 'request' ? '승인 필요' : '가게가 스스로 적용'},
    {id: 'what', component: 'Text', variant: 'title', text: c.sku ? `${stockName(c.sku)} · ${c.sku}` : (p.table || '변경')},
    {id: 'diff', component: 'KiroDiff', rows: c.field ? [{label: FNAME[c.field] || c.field, before: fmt(c.before), after: fmt(c.after)}] : [{label: '변경', before: '', after: fmt(c)}]},
    {id: 'ev', component: 'Text', variant: 'body', text: '근거: ' + (p.evidence || '없음')},
    {id: 'meta', component: 'Text', variant: 'caption', text: `비용 ${p.cost ? won(p.cost) : '0원'} · ${dayhm(p.at)}에 올림${p.review_at ? ` · ${dayhm(p.review_at)}에 다시 판단` : ''}`},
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
    if (S.sent.has('decide:' + p.id)) card.prepend(h('div', {class: 'banner', text: '가게에 결정을 보냈어요. 적용되면 지난 요청으로 옮겨져요.'}));
    return card;
  }) : [h('div', {class: 'none', text: (S.v.home || {}).closed ? '시장이 닫혀서 기다리는 요청이 없어요.' : '기다리는 요청이 없어요. 가게는 3시간마다 스스로 점검해요.'})]));
  drawDecisions(); drawForge();
}

const HF = {f: store.get('histF', 'all'), all: false};
for (const b of $('hist-seg').querySelectorAll('button')) {
  b.classList.toggle('on', b.dataset.f === HF.f);
  b.onclick = () => { HF.f = b.dataset.f; store.set('histF', HF.f); for (const x of $('hist-seg').querySelectorAll('button')) x.classList.toggle('on', x === b); drawDecisions(); };
}
// one list, newest first: each spec change the owner made with Claude Code (from spec.md's git history, with the
// commit) and each change of the meta-harness (data/meta/proposals.jsonl); labelled by who decided
function drawDecisions() {
  const ST = {applied: ['ok', '적용'], approved: ['ok', '승인'], rejected: ['bad', '거절'], pending: ['warn', '대기'], reverted: ['line', '되돌림']};
  const L = [];
  for (const e of ((S.v.decisions || {}).entries || [])) L.push({ts: e.at, src: 'owner', e});
  for (const p of ((S.v.proposals || {}).items || [])) if (p.status !== 'pending') L.push({ts: p.decided_at || p.at, src: 'meta', p});
  L.sort((a, b) => b.ts - a.ts);
  const rows = L.filter(x => HF.f === 'all' || x.src === HF.f);
  const nOwner = L.filter(x => x.src === 'owner').length, nMeta = L.length - nOwner;
  $('hist-note').textContent = `주인과 Claude Code가 정해 명세서를 고친 일 ${nOwner}번, 가게의 메타하네스가 스스로 고치거나 요청한 일 ${nMeta}번이에요. 모두 실제 기록이에요.`;
  if (!rows.length) { $('history').replaceChildren(h('div', {class: 'none', text: '아직 없어요.'})); return; }
  const shown = HF.all ? rows : rows.slice(0, 25);
  let lastDay = '';
  const out = [];
  for (const x of shown) {
    const day = mdTs(x.ts);
    if (day !== lastDay) { out.push(h('div', {class: 'dday', text: day})); lastDay = day; }
    if (x.src === 'owner') {
      const e = x.e;
      out.push(h('div', {class: 'dec'}, h('span', {class: 'tm', text: hhmm(e.at)}),
        h('div', {class: 'dbody'},
          h('div', {class: 'dhead'}, h('span', {class: 'chip chip-navy', text: '주인 결정 · Claude Code와 정함'}), h('span', {class: 'chip chip-line', text: 'v' + e.ver}),
            e.revert ? h('span', {class: 'chip chip-warn', text: `v${e.revert}을 되돌림`}) : null),
          h('div', {class: 'dt', text: e.note || (e.ver === '1' ? '첫 명세서' : e.subject)}),
          e.said && e.said.length ? h('div', {class: 'said', text: e.said.map(q => `“${q}”`).join(' ')}) : null,
          h('div', {class: 'muted small', text: [e.call ? `주인이 정한 때 ${e.call}` : null, `커밋 ${e.hash}`, e.fixes ? `뒤이은 고침 ${e.fixes.length}번(${e.fixes.map(f => f.hash).join(', ')})` : null].filter(Boolean).join(' · ')}))));
    } else {
      const p = x.p, [tone, label] = ST[p.status] || ['line', p.status];
      out.push(h('div', {class: 'dec'}, h('span', {class: 'tm', text: hhmm(x.ts)}),
        h('div', {class: 'dbody'},
          h('div', {class: 'dhead'}, h('span', {class: 'chip chip-meta', text: '메타하네스'}), h('span', {class: 'chip chip-' + tone, text: label}),
            h('span', {class: 'chip chip-line', text: p.tier === 'self' ? '스스로 적용' : '주인 승인'})),
          h('div', {class: 'dt', text: describeChange(p)}),
          h('div', {class: 'muted small', text: `요청 ${p.id}`}))));
    }
  }
  if (!HF.all && rows.length > shown.length) out.push(h('button', {type: 'button', class: 'btn btn-ghost small more-btn', text: `지난 ${rows.length - shown.length}개 더 보기`, onclick: () => { HF.all = true; drawDecisions(); }}));
  $('history').replaceChildren(...out);
}
// every registration attempt of the agent's tools (logs/forge.jsonl), failed ones included, by day
function drawForge() {
  const rows = ((S.v.forge || {}).rows || []).filter(r => r.ts);
  if (!rows.length) { $('forge').replaceChildren(h('div', {class: 'none', text: '기록이 없어요.'})); return; }
  const fail = rows.filter(r => !r.passed).length;
  $('forge-note').textContent = `가게 에이전트가 도구를 등록한 기록 ${rows.length}번(통과 못 함 ${fail}번), ${mdTs(rows[0].ts)}부터 ${mdTs(rows[rows.length - 1].ts)}까지예요. 통과하지 못한 시도도 그대로 보여요.`;
  const days = new Map();
  for (const r of rows) { const d = mdTs(r.ts); if (!days.has(d)) days.set(d, []); days.get(d).push(r); }
  $('forge').replaceChildren(...[...days.entries()].reverse().map(([d, list]) => {
    const tools = new Map();
    for (const r of list) tools.set(r.tool, Math.max(tools.get(r.tool) || 0, r.version || 0));
    const f = list.filter(r => !r.passed).length;
    return h('details', {class: 'fday'},
      h('summary', {}, h('b', {text: d}), h('span', {class: 'muted small', text: `${list.length}번${f ? ` · 통과 못 함 ${f}` : ''}`}),
        h('span', {class: 'ftools', text: [...tools.entries()].slice(0, 6).map(([t, v]) => `${t} v${v}`).join(', ') + (tools.size > 6 ? ` 외 ${tools.size - 6}개` : '')})),
      h('div', {class: 'flist'}, list.slice().reverse().map(r => h('div', {class: 'frow' + (r.passed ? '' : ' bad')},
        h('span', {class: 'tm', text: hhmm(r.ts)}), h('span', {class: 'ft', text: `${r.tool} v${r.version}`}),
        h('span', {class: 'chip ' + (r.passed ? 'chip-ok' : 'chip-bad'), text: r.passed ? '통과' : '통과 못 함'}),
        r.error ? h('span', {class: 'muted small fe', text: r.error}) : null))));
  }));
}

// ---------- spec (read only: the spec is changed by the owner with the remodel session, not here)
const SP = {view: 'now', q: '', doc: null, hits: [], at: -1, sel: null, mode: 'full', old: {}};
async function openSpec(force) {
  if (!S.v.spec || force) {
    $('spec-doc').replaceChildren(h('div', {class: 'none', text: '명세서를 불러오고 있어요.'}));
    const [sp, vs] = await Promise.all([miniapp.load('view_spec').catch(() => null), miniapp.load('view_spec_versions').catch(() => null)]);
    if (sp) S.v.spec = sp;
    if (vs) S.v.specVersions = vs;
  }
  drawSpec();
}
for (const b of $('spec-seg').querySelectorAll('button')) b.onclick = () => {
  SP.view = b.dataset.v; SP.sel = null;
  for (const x of $('spec-seg').querySelectorAll('button')) x.classList.toggle('on', x === b);
  drawSpec();
};
let specT;
$('spec-q').oninput = () => { clearTimeout(specT); specT = setTimeout(() => { SP.q = $('spec-q').value.trim(); drawSpec(true); }, 250); };
$('spec-next').onclick = () => jumpHit(1);
$('spec-prev').onclick = () => jumpHit(-1);
function jumpHit(d) {
  if (!SP.hits.length) return;
  SP.at = (SP.at + d + SP.hits.length) % SP.hits.length;
  SP.hits.forEach((m, i) => m.classList.toggle('cur', i === SP.at));
  SP.hits[SP.at].scrollIntoView({block: 'center', behavior: 'smooth'});
  $('spec-hits').textContent = `${SP.at + 1} / ${SP.hits.length}곳`;
}

async function drawSpec(keepScroll) {
  const sp = S.v.spec, vs = S.v.specVersions || {};
  if (!sp) { $('spec-doc').replaceChildren(h('div', {class: 'none', text: '명세서 사본이 아직 없어요.'})); return; }
  const doc = $('spec-doc'), cur = (vs.versions || []).find(v => v.current) || {};
  if (SP.view === 'now') {
    $('spec-meta').textContent = `v${sp.ver} · ${mdTs(sp.mtime)} ${hhmm(sp.mtime)}에 바뀜 · 읽기만 할 수 있어요. 고칠 일은 대화 탭에서 말씀해 주세요.`;
    renderSpec(sp.text, {ask: true, ver: sp.ver});
  } else if (!SP.sel) {
    $('spec-meta').textContent = '판을 누르면 그 판의 전체 글과 지금 판과의 차이를 볼 수 있어요.';
    $('spec-toc-l').replaceChildren(); tocShow(false);
    const rows = (vs.versions || []).map(v => h('button', {type: 'button', class: 'vrow' + (v.current ? ' cur' : ''), onclick: () => { SP.sel = v; SP.mode = v.current ? 'full' : 'diff'; drawSpec(); }},
      h('span', {class: 'vv', text: 'v' + v.ver}),
      h('span', {class: 'vn'}, h('b', {text: v.current ? '지금 판' : `${mdTs(v.saved_at)} ${hhmm(v.saved_at)}까지 쓰인 옛 판`}), h('span', {text: v.note || ''})),
      h('span', {class: 'vd', text: v.current ? '' : `+${v.plus} −${v.minus}줄`})));
    if (vs.history) rows.push(h('button', {type: 'button', class: 'vrow', onclick: () => { SP.sel = {ver: '7.9 이전', file: vs.history.file, history: true}; SP.mode = 'full'; drawSpec(); }},
      h('span', {class: 'vv', text: '~v7.9'}), h('span', {class: 'vn'}, h('b', {text: '옛 판 기록'}), h('span', {text: 'v7.9까지 판마다 바뀐 이유와 옛 원문(spec-history.md)'})), h('span', {class: 'vd'})));
    doc.replaceChildren(h('div', {class: 'vlist'}, rows));
  } else {
    const v = SP.sel;
    if (v.current) { SP.view = 'now'; for (const x of $('spec-seg').querySelectorAll('button')) x.classList.toggle('on', x.dataset.v === 'now'); return drawSpec(); }
    if (!SP.old[v.file]) { doc.replaceChildren(h('div', {class: 'none', text: '옛 판을 불러오고 있어요.'})); SP.old[v.file] = await miniapp.load(v.file).catch(() => null); }
    const o = SP.old[v.file];
    if (!o) { doc.replaceChildren(h('div', {class: 'none', text: '이 판을 불러오지 못했어요.'})); return; }
    $('spec-meta').textContent = '';
    const bar = h('div', {class: 'oldbar'}, h('b', {text: `${o.warning || '옛 판, 지금 규칙 아님'} · v${v.ver}`}),
      h('span', {class: 'muted small', text: v.history ? '' : `지금 판 v${cur.ver || sp.ver}과 비교하면 +${v.plus} −${v.minus}줄`}),
      h('span', {class: 'acts'},
        h('button', {type: 'button', class: 'btn btn-ghost small', text: '판 목록', onclick: () => { SP.sel = null; drawSpec(); }}),
        !v.history ? h('button', {type: 'button', class: 'btn small ' + (SP.mode === 'diff' ? 'btn-primary' : 'btn-ghost'), text: '지금 판과 비교', onclick: () => { SP.mode = 'diff'; drawSpec(); }}) : null,
        h('button', {type: 'button', class: 'btn small ' + (SP.mode === 'full' ? 'btn-primary' : 'btn-ghost'), text: '전체 글', onclick: () => { SP.mode = 'full'; drawSpec(); }})));
    if (SP.mode === 'diff' && o.diff) {
      tocShow(false);
      doc.replaceChildren(bar, h('p', {class: 'muted small', text: `빨강은 v${v.ver}에만 있던 줄, 초록은 지금 판에 새로 생긴 줄이에요. 장마다 접혀 있어요.`}),
        ...o.diff.map(g => h('details', {class: 'dchap'}, h('summary', {}, h('span', {text: g.chapter}), h('span', {class: 'muted small', text: `+${g.plus} −${g.minus}`})),
          h('div', {class: 'dlines'}, g.lines.map(([op, t]) => h('div', {class: op === '+' ? 'add' : 'del'}, h('i', {text: op === '+' ? '+' : '−'}), h('span', {}, ...inl(t || ' ', SP.q))))))));
      markHits(); return;
    }
    renderSpec(o.text, {pre: bar});
  }
  if (!keepScroll) $('main').scrollTop = 0;
}

// a small markdown reader for the spec: headings, paragraphs, lists, tables, quotes, code blocks; text goes in as text
function renderSpec(text, opt) {
  const doc = $('spec-doc'), out = [], toc = [], lines = String(text || '').split('\n');
  let i = 0, n = 0, chap = null;
  const chapters = [];
  while (i < lines.length) {
    const ln = lines[i];
    if (/^```/.test(ln)) { const buf = []; i++; while (i < lines.length && !/^```/.test(lines[i])) buf.push(lines[i++]); i++; out.push(h('pre', {}, h('code', {}, ...inl(buf.join('\n'), SP.q, true)))); continue; }
    const hm = ln.match(/^(#{1,4})\s+(.*)$/);
    if (hm) {
      const lv = hm[1].length, id = 'sp-' + (n++), tag = 'h' + Math.min(4, lv + 1);
      const el = h(tag, {id, class: 'sh' + lv}, ...inl(hm[2], SP.q));
      if (lv === 2) {
        chap = {title: hm[2], start: i, id}; chapters.push(chap); toc.push({id, text: hm[2], lv});
        if (opt.ask) {
          const c = chap;
          el.append(h('button', {type: 'button', class: 'btn btn-ghost small ask', text: 'Claude에게 묻기', onclick: () => askChapter(c, lines, opt.ver)}));
        }
      } else if (lv === 3) toc.push({id, text: hm[2], lv});
      out.push(el); i++; continue;
    }
    if (/^\|/.test(ln) && /^\|?\s*:?-{2,}/.test(lines[i + 1] || '')) {
      const row = l => l.replace(/^\||\|\s*$/g, '').split('|').map(x => x.trim());
      const head = row(ln); i += 2; const body = [];
      while (i < lines.length && /^\|/.test(lines[i])) body.push(row(lines[i++]));
      out.push(h('div', {class: 'tblw'}, h('table', {class: 'tbl md'}, h('thead', {}, h('tr', {}, head.map(c => h('th', {}, ...inl(c, SP.q))))),
        h('tbody', {}, body.map(r => h('tr', {}, r.map(c => h('td', {}, ...inl(c, SP.q)))))))));
      continue;
    }
    if (/^\s*([-*]|\d+\.)\s+/.test(ln)) {
      const ol = /^\s*\d+\./.test(ln), list = h(ol ? 'ol' : 'ul', {class: 'md'});
      while (i < lines.length && (/^\s*([-*]|\d+\.)\s+/.test(lines[i]) || (/^\s{2,}\S/.test(lines[i]) && lines[i - 1].trim()))) {
        const m = lines[i].match(/^(\s*)([-*]|\d+\.)\s+(.*)$/);
        if (m) { const li = h('li', {}, m[2].endsWith('.') ? h('span', {class: 'num', text: m[2] + ' '}) : null, ...inl(m[3], SP.q)); li.style.marginLeft = (Math.floor(m[1].length / 2) * 16) + 'px'; list.append(li); }
        else if (list.lastChild) list.lastChild.append(' ', ...inl(lines[i].trim(), SP.q));
        i++;
      }
      out.push(list); continue;
    }
    if (/^>\s?/.test(ln)) { const buf = []; while (i < lines.length && /^>\s?/.test(lines[i])) buf.push(lines[i++].replace(/^>\s?/, '')); out.push(h('blockquote', {}, ...inl(buf.join(' '), SP.q))); continue; }
    if (/^-{3,}\s*$/.test(ln)) { out.push(h('hr')); i++; continue; }
    if (!ln.trim()) { i++; continue; }
    const buf = [];
    while (i < lines.length && lines[i].trim() && !/^(#{1,4}\s|```|\||>|\s*([-*]|\d+\.)\s+|-{3,}\s*$)/.test(lines[i])) buf.push(lines[i++]);
    if (buf.length) out.push(h('p', {}, ...inl(buf.join(' '), SP.q))); else i++;
  }
  doc.replaceChildren(...(opt.pre ? [opt.pre] : []), ...out);
  // contents: chapters, with their sections folded under them on phones
  const tocEl = $('spec-toc'); tocShow(toc.length > 0);
  if (window.matchMedia('(min-width: 761px)').matches) tocEl.open = true;
  $('spec-toc-l').replaceChildren(...toc.map(t => h('a', {href: '#' + t.id, class: 'toc' + t.lv, text: t.text.replace(/\s*\[[^\]]+\]/g, ''),
    onclick: e => { e.preventDefault(); const el = document.getElementById(t.id); if (el) el.scrollIntoView({block: 'start', behavior: 'smooth'});
      if (!window.matchMedia('(min-width: 761px)').matches) tocEl.open = false; }})));
  markHits();
}
// inline: **bold**, `code`, the [고정]/[메타]-style tags as chips, and the search word marked
function inl(t, q, raw) {
  const parts = raw ? [t] : String(t).split(/(\*\*[^*]+\*\*|`[^`]+`|\[(?:고정|메타|외부 제작|에이전트 제작|시험)\])/);
  const mark = x => {
    if (!q || q.length < 2) return [document.createTextNode(x)];
    const o = [], low = x.toLowerCase(), ql = q.toLowerCase(); let k = 0, j;
    while ((j = low.indexOf(ql, k)) >= 0) { if (j > k) o.push(document.createTextNode(x.slice(k, j))); o.push(h('mark', {text: x.slice(j, j + q.length)})); k = j + q.length; }
    if (k < x.length) o.push(document.createTextNode(x.slice(k)));
    return o;
  };
  const out = [];
  for (const p of parts) {
    if (!p) continue;
    if (!raw && /^\*\*.+\*\*$/.test(p)) out.push(h('b', {}, ...inl(p.slice(2, -2), q)));
    else if (!raw && /^`.+`$/.test(p)) out.push(h('code', {}, ...mark(p.slice(1, -1))));
    else if (!raw && /^\[(고정|메타|외부 제작|에이전트 제작|시험)\]$/.test(p)) {
      const k = p.slice(1, -1);
      out.push(h('span', {class: 'tag tag-' + ({'고정': 'fix', '메타': 'meta'}[k] || 'etc'), title: {'고정': '주인만 바꾸는 곳', '메타': '메타하네스가 고치거나 요청하는 곳'}[k] || '', text: k}));
    } else out.push(...mark(p));
  }
  return out;
}
function tocShow(on) { $('spec-toc').hidden = !on; document.querySelector('.spec-body').classList.toggle('notoc', !on); }
function markHits() {
  SP.hits = [...$('spec-doc').querySelectorAll('mark')]; SP.at = -1;
  const on = SP.q.length >= 2;
  $('spec-hits').textContent = on ? (SP.hits.length ? `${SP.hits.length}곳` : '없어요') : '';
  $('spec-prev').hidden = $('spec-next').hidden = !(on && SP.hits.length);
  if (on && SP.hits.length) jumpHit(1);
}
function askChapter(c, lines, ver) {
  let end = lines.length;
  for (let k = c.start + 1; k < lines.length; k++) if (/^##\s/.test(lines[k])) { end = k; break; }
  const no = (c.title.match(/^(\d+)/) || [])[1];
  S.attach = {kind: 'spec', label: `명세서 ${no ? no + '장' : c.title.slice(0, 16)}`, data: {ver: 'v' + ver, chapter: c.title, text: lines.slice(c.start, end).join('\n').slice(0, 2800)}};
  switchTab('chat'); setTo('claude'); drawAttach();
  $('t').value = `명세서 ${no ? no + '장' : '이 장'}에서 `; grow(); $('t').focus();
}

// ---------- data loops
async function loadViews() {
  const res = await Promise.all(VIEWS.map(n => miniapp.load('view_' + n).catch(() => null)));
  VIEWS.forEach((n, i) => { if (res[i] != null) S.v[n] = res[i]; });
  syncBase(); drawHeader();
  if (S.tab === 'stock' && S.base) drawStockInfo();
  if (S.tab === 'home') drawHome();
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
switchTab('home');      // the link always opens on the home page
$('hero-art').append(ART.draw('소파', '', 96));
window.addEventListener('resize', () => { if (S.tab === 'home') drawHome(); });
loadViews(); setInterval(loadViews, 30000);
pollClaude(200);
