

const $ = id => document.getElementById(id);
const mk = (tag, cls, text) => { const e = document.createElement(tag); if (cls) e.className = cls; if (text != null) e.textContent = text; return e; };
let me = 'guest-' + Math.random().toString(36).slice(2, 6);
try { me = localStorage.getItem('miniapp-user') || me; localStorage.setItem('miniapp-user', me) } catch (e) {}
const touch = matchMedia('(pointer: coarse)').matches;
let view = {chat: [], consents: [], moves: [], forged: {}, app_tools: {}}, cards = [], pending = [], waiting = 0, seen = 0, drawn = '';
let brief = null, sending = false;
const handled = new Set();
const online = () => Date.now() - seen < 6000;

// Page tool: returns only what the person typed into the request form. No market data, balance or purchase approval.
miniapp.offer('shopping_brief',
  'return the shopping brief the person typed in this page (budget in market credits, purpose, preferences); it is user input only and grants no purchase authority',
  () => brief ? {budget_credits: brief.budget, purpose: brief.purpose, preferences: brief.prefs, source: 'user-entered', purchase_authorized: false}
              : {submitted: false, note: 'the person has not filled in the brief yet'});

miniapp.offer('show_card', 'show the person a card in the chat; args {title, body}', a => {
  cards.push({who: 'card', title: String((a && a.title) || ''), text: String((a && a.body) || ''), ts: Date.now() / 1000}); draw(); return 'shown';
});

function draw() {
  const chat = Array.isArray(view.chat) ? view.chat : [];
  const items = chat.concat(cards).sort((a, b) => a.ts - b.ts);
  const mine = chat.filter(m => m.who === me).length;
  pending = pending.filter(p => mine <= p.base);
  const key = JSON.stringify([items.length, items.at(-1), pending, waiting, view.agent]);
  if (key === drawn) return;
  drawn = key;
  const sc = $('scroll'), atEnd = sc.scrollHeight - sc.scrollTop - sc.clientHeight < 80;
  const name = (view.agent === 'salim-fit' ? '살림맞춤' : view.agent) || '살림맞춤';
  const log = $('log'); log.replaceChildren();
  if (!items.length && !pending.length) {
    log.append(mk('div', 'hint', online() ? '대화를 시작해 보세요.' : '런타임에 연결되면 이곳에 대화가 표시됩니다.'));
    return;
  }
  let last = '';
  for (const m of items) {
    if (m.who === 'card') {
      const c = mk('div', 'card'); c.append(mk('div', 'k', name), mk('b', '', m.title), mk('div', '', m.text)); log.append(c);
    } else if (m.who === 'kit') {
      log.append(mk('div', 'sys', m.text));
    } else if (m.who === me) {
      const r = mk('div', 'row me'); r.append(mk('div', 'bubble', m.text)); log.append(r);
    } else {
      const cls = m.who === 'agent' ? 'agent' : 'other';
      if (cls === 'other' && last !== m.who) log.append(mk('div', 'name', m.who));
      if (cls === 'agent' && last && last !== m.who && last !== me && last !== 'card' && last !== 'kit') log.append(mk('div', 'name', name));
      const r = mk('div', 'row ' + cls); r.append(mk('div', 'bubble', m.text)); log.append(r);
    }
    last = m.who;
  }
  for (const p of pending) { const r = mk('div', 'row me pending'); r.append(mk('div', 'bubble', p.text)); log.append(r); }
  if (waiting) { const r = mk('div', 'row agent typing'); const b = mk('div', 'bubble'); b.append(mk('i'), mk('i'), mk('i')); r.append(b); log.append(r); }
  if (atEnd || pending.length) sc.scrollTop = sc.scrollHeight;
}

function status() {
  const on = online(), st = $('st');
  st.className = 'status ' + (!on ? 'off' : waiting ? 'busy' : 'on');
  $('stt').textContent = !on ? '프리오프닝 · 오프라인' : String(view.agent || '').includes('로컬 미리보기') ? '로컬 미리보기 · 시장·모델 미연결' : waiting ? '답을 쓰는 중' : '런타임에 연결됨';
  $('offline').hidden = on;
  $('go').disabled = !$('t').value.trim() || sending;
}
setInterval(status, 1000);

function list(el, rows) {
  el.replaceChildren();
  if (!rows.length) { el.append(mk('div', 'none', '아직 없습니다.')); return; }
  const box = mk('div', 'list');
  for (const [a, b] of rows) { const d = mk('div', '', a); if (b) d.append(mk('small', '', b)); box.append(d); }
  el.append(box);
}

// Consent is only ever granted by the person pressing the button; closing or dismissing never approves.
function showConsent() {
  const cs = Array.isArray(view.consents) ? view.consents : [];
  const c = cs.find(c => !handled.has(c.id));
  $('consent').hidden = !c;
  if (!c) { $('consent').dataset.id = ''; return; }
  if ($('consent').dataset.id === String(c.id)) return;
  $('consent').dataset.id = String(c.id);
  const nm = $('cname'); nm.replaceChildren(mk('span', 'mono', c.name), document.createTextNode(' 실행을 요청했습니다. 허용하면 아래 내용 그대로 실행합니다.'));
  const args = Object.entries(c.args || {}), box = $('cargs'); box.replaceChildren();
  if (!args.length) { const d = mk('div'); d.append(mk('span', '', '인자'), mk('span', '', '없음')); box.append(d); }
  for (const [k, v] of args) { const d = mk('div'); d.append(mk('span', '', k), mk('span', '', typeof v === 'string' ? v : JSON.stringify(v))); box.append(d); }
  let done = false;
  const answer = ok => {
    if (done) return; done = true;
    handled.add(c.id);
    $('consent').hidden = true; $('consent').dataset.id = '';
    Promise.resolve().then(() => miniapp.consent(c.id, ok)).catch(() => {});
  };
  $('yes').onclick = () => answer(true);
  $('no').onclick = () => answer(false);
  $('no').focus();
}

miniapp.onState(s => {
  seen = Date.now();
  view = s || view;
  const name = (view.agent === 'salim-fit' ? '살림맞춤' : view.agent) || '살림맞춤';
  if ($('nm').textContent !== name) { $('nm').textContent = name; $('av').textContent = name[0].toUpperCase(); document.title = name; }
  draw(); status(); showConsent();
  if (!$('activity').hidden) fillActivity();
});

function fillActivity() {
  list($('moves'), (view.moves || []).map(m => [m.action, m.thought]));
  list($('forged'), Object.entries(view.forged || {}));
  list($('apptools'), Object.entries(view.app_tools || {}));
}
$('act').onclick = () => { fillActivity(); $('activity').hidden = false; $('aclose').focus(); };
$('aclose').onclick = () => { $('activity').hidden = true; $('act').focus(); };
$('activity').onclick = e => { if (e.target === $('activity')) $('activity').hidden = true; };
document.addEventListener('keydown', e => { if (e.key === 'Escape' && !$('activity').hidden) $('activity').hidden = true; });

// Request form: kept in this page only; the agent reads it through the shopping_brief tool.
$('brief').onsubmit = e => {
  e.preventDefault();
  const msg = $('fmsg'), raw = $('budget').value.trim(), budget = raw === '' ? null : Number(raw);
  msg.className = 'formmsg';
  if (budget !== null && (!Number.isFinite(budget) || budget < 0)) { msg.className = 'formmsg err'; msg.textContent = '예산은 0 이상의 숫자로 입력해 주세요.'; $('budget').focus(); return; }
  const prefs = $('prefs').value.trim(), purpose = $('purpose').value;
  if (budget === null && !prefs && !purpose) { msg.className = 'formmsg err'; msg.textContent = '한 가지 이상 입력해 주세요.'; return; }
  brief = {budget, purpose, prefs};
  msg.textContent = '저장했습니다. 에이전트가 요청하면 이 내용만 전달합니다.';
};

async function send(text) {
  text = text.trim();
  if (!text || sending) return;
  sending = true;
  if (!online()) {
    cards.push({who: 'kit', text: '에이전트에 연결되지 않아 메시지를 보내지 않았습니다.', ts: Date.now() / 1000});
    sending = false; draw(); status(); return;
  }
  pending.push({text, base: view.chat.filter(m => m.who === me).length + pending.length});
  waiting++; draw(); status();
  try { await miniapp.chat(text, me) }
  catch (e) { cards.push({who: 'kit', text: '메시지를 전달하지 못했습니다. 잠시 후 다시 시도해 주세요.', ts: Date.now() / 1000}) }
  waiting--; sending = false; draw(); status();
}

const t = $('t');
function grow() { t.style.height = 'auto'; t.style.height = Math.min(t.scrollHeight, 140) + 'px'; $('go').disabled = !t.value.trim() || sending; }
t.addEventListener('input', grow);
t.addEventListener('keydown', e => {
  if (e.key === 'Enter' && !e.shiftKey && !e.isComposing && !touch) { e.preventDefault(); $('f').requestSubmit(); }
});
$('f').onsubmit = e => {
  e.preventDefault();
  if (sending) return;
  const v = t.value; t.value = ''; grow(); send(v); if (!touch) t.focus();
};
const vv = window.visualViewport;
if (vv) {
  const fit = () => {
    if (vv.scale > 1.01) return;
    document.documentElement.style.setProperty('--app-h', vv.height + 'px');
    window.scrollTo(0, 0);
  };
  vv.addEventListener('resize', fit); fit();
}
draw(); status();
