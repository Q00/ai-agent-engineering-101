

const $ = id => document.getElementById(id);
const esc = s => String(s ?? '').replace(/[&<>"']/g, c => ({'&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;'}[c]));
let me = 'guest-' + Math.random().toString(36).slice(2, 6);
try { me = localStorage.getItem('miniapp-user') || me; localStorage.setItem('miniapp-user', me) } catch (e) {}
const touch = matchMedia('(pointer: coarse)').matches;
let view = {chat: [], consents: [], moves: [], forged: {}, app_tools: {}}, cards = [], pending = [], waiting = 0, seen = 0, drawn = '';
const handled = new Set();

// An example page tool: the agent can show the person a card in the chat.
miniapp.offer('show_card', 'show the person a card in the chat; args {title, body}', a => {
  cards.push({who: 'card', title: a.title || '', text: a.body || '', ts: Date.now() / 1000}); draw(); return 'shown';
});

// 사장님 메모: kept in this browser's localStorage; the agent reads it with app_owner_memo.
const MEMO_KEY = 'owner-memo';
function loadMemo() {
  try { const m = JSON.parse(localStorage.getItem(MEMO_KEY) || 'null'); if (m && typeof m.memo === 'string') return m; } catch (e) {}
  return {memo: '', updated_at: null};
}
function showMemoTime(m) {
  $('memo-when').textContent = m.updated_at ? '저장 ' + new Date(m.updated_at).toLocaleString('ko-KR') : '저장된 메모 없음';
}
{
  const m = loadMemo();
  $('memo-t').value = m.memo;
  showMemoTime(m);
  $('memo-save').onclick = () => {
    const next = {memo: $('memo-t').value, updated_at: new Date().toISOString()};
    try {
      localStorage.setItem(MEMO_KEY, JSON.stringify(next));
      showMemoTime(next);
      $('memo-msg').textContent = '저장했습니다';
    } catch (e) {
      $('memo-msg').textContent = '저장 실패: 이 브라우저는 저장소를 쓸 수 없습니다';
    }
    setTimeout(() => { $('memo-msg').textContent = ''; }, 2500);
  };
}
// The owner's computer clock: the agent compares now_epoch with restock.opens_at / closes_at.
miniapp.offer('clock', "Current time from the owner's computer. Call before any restock or window decision.", () => {
  const now = new Date();
  return {
    now_epoch: Math.floor(now.getTime() / 1000),
    now_kst: now.toLocaleString('sv-SE', {timeZone: 'Asia/Seoul'}) + ' KST',
  };
});

// Detailed rules and tool specs: app/forge_spec.txt, read fresh every call.
miniapp.offer('forge_spec', 'Detailed rules and specs. Read before forging or fixing any tool.', async () => {
  try {
    const r = await fetch('forge_spec.txt?t=' + Date.now(), {cache: 'no-store'});
    if (!r.ok) throw new Error('HTTP ' + r.status);
    const text = (await r.text()).replace(/^﻿/, '');
    return {spec: text, version: text.split('\n', 1)[0].trim()};
  } catch (e) {
    return {error: 'forge_spec.txt could not be read: ' + e};
  }
});

// Reference tool code in app/ref/<name>/: the agent forges it as is.
miniapp.offer('ref_code', 'Reference code for a tool; args {name: "stock" | "offer" | "shop_handler" | "restock_list" | "checkout" | "sku_lookup" | "quote" | "set_intro", part (optional): "logic" | "rest"}. No part: returns {name, description, permission, permission_yml, logic_py, test_py}. part "logic": {name, part, logic_py} only. part "rest": {name, part, description, permission, test_py}. For a big tool call it twice (part "logic" and part "rest") and join the two. Call forge_tool with {name, description, permission, logic: logic_py, test: test_py} exactly as returned.', async a => {
  const name = String((a && a.name) || '');
  const part = String((a && a.part) || '');
  if (part && !['logic', 'rest'].includes(part)) return {error: 'part must be "logic", "rest" or left out'};
  if (!['stock', 'offer', 'shop_handler', 'restock_list', 'checkout', 'sku_lookup', 'quote', 'set_intro'].includes(name)) return {error: 'name must be "stock", "offer", "shop_handler", "restock_list", "checkout", "sku_lookup", "quote" or "set_intro"'};
  const get = async f => {
    const r = await fetch('ref/' + name + '/' + f + '?t=' + Date.now(), {cache: 'no-store'});
    if (!r.ok) throw new Error(f + ': HTTP ' + r.status);
    return (await r.text()).replace(/^﻿/, '');
  };
  try {
    const [permission_yml, logic_py, test_py] = await Promise.all([get('permission.yml'), get('logic.py'), get('test.py')]);
    const permission = {}; let description = '', inPerm = false;
    for (const line of permission_yml.split('\n')) {
      const m = line.match(/^(\s*)([a-z_]+):\s*(.*)$/);
      if (!m) continue;
      const [, indent, key, raw] = m, val = raw.trim();
      if (!indent) { inPerm = key === 'permission'; if (key === 'description') description = val; continue; }
      if (!inPerm) continue;
      permission[key] = val.startsWith('[') ? val.slice(1, -1).split(',').map(s => s.trim()).filter(Boolean)
                      : /^\d+$/.test(val) ? Number(val) : val;
    }
    if (part === 'logic') return {name, part, logic_py};
    if (part === 'rest') return {name, part, description, permission, test_py};
    return {name, description, permission, permission_yml, logic_py, test_py};
  } catch (e) {
    return {error: 'ref/' + name + ' could not be read: ' + e};
  }
});

// The memo file app/owner_memo.txt wins; its first line (the version header) is updated_at.
// If the file cannot be read, fall back to the memo saved in this browser.
miniapp.offer('owner_memo', "The shop owner's current instructions and strategy memo. Check it before pricing or buying.", async () => {
  try {
    const r = await fetch('owner_memo.txt?t=' + Date.now(), {cache: 'no-store'});
    if (!r.ok) throw new Error('HTTP ' + r.status);
    const text = (await r.text()).replace(/^﻿/, '');
    if (!text.trim()) throw new Error('empty');
    return {memo: text, updated_at: text.split('\n', 1)[0].trim(), source: 'owner_memo.txt'};
  } catch (e) {
    const m = loadMemo();
    return {memo: m.memo, updated_at: m.updated_at, source: 'localStorage'};
  }
});

function draw() {
  const items = view.chat.concat(cards).sort((a, b) => a.ts - b.ts);
  const mine = view.chat.filter(m => m.who === me).length;
  pending = pending.filter(p => mine <= p.base);
  const key = JSON.stringify([items.length, items.at(-1), pending, waiting, view.agent]);
  if (key === drawn) return;
  drawn = key;
  const sc = $('scroll'), atEnd = sc.scrollHeight - sc.scrollTop - sc.clientHeight < 80;
  const name = view.agent || 'Agent';
  if (!items.length && !pending.length) {
    $('log').innerHTML = `<div class="empty"><div class="avatar">${esc(name[0].toUpperCase())}</div><h2>${esc(name)}</h2>
      <p>이 앱에 사는 에이전트입니다. 대화하는 동안에도 시장에서 사고팝니다.</p>
      <div class="chips">${['지금 뭐 하고 있어?', '오늘 뭐 팔아?', '만든 도구 보여줘'].map(s => `<button class="chip" type="button">${s}</button>`).join('')}</div></div>`;
    $('log').querySelectorAll('.chip').forEach(b => b.onclick = () => send(b.textContent));
    return;
  }
  let html = '', last = '';
  for (const m of items) {
    if (m.who === 'card') {
      html += `<div class="card"><div class="k">${esc(name)}</div><b>${esc(m.title)}</b><div>${esc(m.text)}</div></div>`;
    } else if (m.who === 'kit') {
      html += `<div class="sys">${esc(m.text)}</div>`;
    } else if (m.who === me) {
      html += `<div class="row me"><div class="bubble">${esc(m.text)}</div></div>`;
    } else {
      const cls = m.who === 'agent' ? 'agent' : 'other';
      if (cls === 'other' && last !== m.who) html += `<div class="name">${esc(m.who)}</div>`;
      if (cls === 'agent' && last && last !== m.who && last !== me && last !== 'card' && last !== 'kit')
        html += `<div class="name">${esc(name)}</div>`;
      html += `<div class="row ${cls}"><div class="bubble">${esc(m.text)}</div></div>`;
    }
    last = m.who;
  }
  for (const p of pending) html += `<div class="row me pending"><div class="bubble">${esc(p.text)}</div></div>`;
  if (waiting) html += `<div class="row agent typing"><div class="bubble"><i></i><i></i><i></i></div></div>`;
  $('log').innerHTML = html;
  if (atEnd || pending.length) sc.scrollTop = sc.scrollHeight;
}

function status() {
  const st = $('st'), on = Date.now() - seen < 6000;
  st.className = 'status ' + (!on ? 'off' : waiting ? 'busy' : 'on');
  $('stt').textContent = !on ? '연결 끊김' : waiting ? '답을 쓰는 중' : '시장에서 거래 중';
}
setInterval(status, 1000);

function list(el, rows) {
  el.innerHTML = rows.length ? `<div class="list">${rows.map(([a, b]) => `<div>${esc(a)}${b ? `<small>${esc(b)}</small>` : ''}</div>`).join('')}</div>`
                             : '<div class="none">아직 없습니다.</div>';
}

function showConsent() {
  const c = view.consents.find(c => !handled.has(c.id));
  $('consent').hidden = !c;
  if (!c) return;
  if ($('consent').dataset.id === c.id) return;
  $('consent').dataset.id = c.id;
  $('cname').innerHTML = `<span class="mono">${esc(c.name)}</span> 실행을 요청했습니다. 허용하면 이 내용 그대로 실행합니다.`;
  const args = Object.entries(c.args || {});
  $('cargs').innerHTML = args.length ? args.map(([k, v]) => `<div><span>${esc(k)}</span><span>${esc(typeof v === 'string' ? v : JSON.stringify(v))}</span></div>`).join('')
                                     : '<div><span>인자</span><span>없음</span></div>';
  const answer = ok => { handled.add(c.id); miniapp.consent(c.id, ok); $('consent').hidden = true; $('consent').dataset.id = ''; };
  $('yes').onclick = () => answer(true);
  $('no').onclick = () => answer(false);
}

miniapp.onState(s => {
  seen = Date.now();
  view = s;
  const name = s.agent || 'Agent';
  if ($('nm').textContent !== name) { $('nm').textContent = name; $('av').textContent = name[0].toUpperCase(); document.title = name; }
  draw(); status(); showConsent();
  if (!$('activity').hidden) fillActivity();
});

function fillActivity() {
  list($('moves'), (view.moves || []).map(m => [m.action, m.thought]));
  list($('forged'), Object.entries(view.forged || {}).map(([k, v]) => [k, v]));
  list($('apptools'), Object.entries(view.app_tools || {}).map(([k, v]) => [k, v]));
}
$('act').onclick = () => { fillActivity(); $('activity').hidden = false; };
$('activity').onclick = e => { if (e.target === $('activity')) $('activity').hidden = true; };

async function send(text) {
  text = text.trim();
  if (!text) return;
  pending.push({text, base: view.chat.filter(m => m.who === me).length + pending.length});
  waiting++; draw(); status();
  try { await miniapp.chat(text, me) } catch (e) {}
  waiting--; draw(); status();
}

const t = $('t');
function grow() { t.style.height = 'auto'; t.style.height = Math.min(t.scrollHeight, 140) + 'px'; $('go').disabled = !t.value.trim(); }
t.addEventListener('input', grow);
t.addEventListener('keydown', e => {
  if (e.key === 'Enter' && !e.shiftKey && !e.isComposing && !touch) { e.preventDefault(); $('f').requestSubmit(); }
});
$('f').onsubmit = e => { e.preventDefault(); const v = t.value; t.value = ''; grow(); send(v); if (!touch) t.focus(); };
// iOS keeps the page height when the keyboard opens and scrolls the page instead: follow the visible area so the
// header stays on top and the message box sits right above the keyboard.
const vv = window.visualViewport;
if (vv) {
  const fit = () => {
    if (vv.scale > 1.01) return;
    document.documentElement.style.setProperty('--app-h', vv.height + 'px');
    window.scrollTo(0, 0);
    const sc = $('scroll'); sc.scrollTop = sc.scrollHeight;
  };
  vv.addEventListener('resize', fit); fit();
}
draw();
