// Shared by the Agent Superapp page (app/index.html): helpers, owner desk client, and Korean labels.
const $ = id => document.getElementById(id);
const esc = s => String(s ?? '').replace(/[&<>"']/g, c => ({'&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;'}[c]));
const DEFAULT_LIMITS = {max_loss_per_day: 30000, max_pay_per_call: 20000, max_pay_per_day: 200000, daily_tokens: 15000000, note: ''};
let desk = null, deskErr = '';
const num = v => (+v || 0).toLocaleString('ko-KR');
const won = v => ((+v || 0) < 0 ? '−' : '') + num(Math.abs(Math.round(+v || 0)));
const readLimits = () => Object.assign({}, DEFAULT_LIMITS, desk && desk.limits);

async function deskCall(path, body) {
  const r = await fetch('/owner/' + path, body
    ? {method: 'POST', headers: {'content-type': 'application/json'}, body: JSON.stringify(body)}
    : {cache: 'no-store'});
  const j = await r.json().catch(() => ({}));
  if (!r.ok) throw new Error(j.error || 'HTTP ' + r.status);
  return j;
}

async function deskDelete(path) {
  const r = await fetch('/owner/' + path, {method: 'DELETE', cache: 'no-store'});
  const j = await r.json().catch(() => ({}));
  if (!r.ok) throw new Error(j.error || 'HTTP ' + r.status);
  return j;
}

const stopped = l => l && l.mode !== 'auto' && +l.max_pay_per_call === 0 && +l.max_pay_per_day === 0;

function untilEnd(s) {
  const m = String(s || '').match(/^(\d{4}-\d{2}-\d{2})[ T](\d{2}:\d{2})/);
  if (!m) return '';
  const mins = Math.floor((new Date(`${m[1]}T${m[2]}:00+09:00`) - Date.now()) / 60000);
  if (!(mins > 0)) return '';
  const d = Math.floor(mins / 1440), h = Math.floor(mins % 1440 / 60);
  return '종료까지 ' + (d ? `${d}일 ${h}시간` : h ? `${h}시간 ${mins % 60}분` : `${mins}분`);
}

const PCT = [['max_pay_per_day', '하루 매입'], ['max_pay_per_call', '회당 매입'], ['max_loss_per_day', '처분 손실/일']];
const ACT = {
  status: ['현황 확인', 'th'], review_slice: ['리뷰 요약', 'th'], settle_trace: ['정산 추적', 'mo'], market_call: ['시장 조회', 'mk'],
  a2a_handler: ['손님 응대', 'sl'], reply: ['답장', 'sl'], card_writer: ['카드 게시', 'sl'], stock_and_price: ['진열·가격', 'sl'],
  pay_guard: ['송금 검사', 'mo'], memory: ['메모 정리', 'th'], write_note: ['메모', 'th'], recall: ['기록 검색', 'th'],
  wholesale_card: ['도매 카드', 'sl'], read_tool: ['도구 읽기', 'th'], forge_tool: ['도구 제작', 'bd'], sleep: ['대기', 'zz'],
  app_say: ['먼저 말하기', 'ow'], app_show_card: ['카드 보내기', 'ow'], app_owner_limits: ['한도 확인', 'ow'],
  app_ask_owner: ['주인에게 질문', 'ow'], app_owner_preferences: ['선호 메모리 읽기', 'ow'],
};
const CAT = {mk: '시장', sl: '판매', mo: '돈', th: '생각', bd: '제작', ow: '주인', zz: '대기'};
const PREF_CAT_LABEL = {trust: '신뢰·결제', pricing: '가격·마진', inventory: '재고·매입', customer: '고객 응대', ops: '운영 원칙', general: '일반'};
const act = a => ACT[a] || (/^app_/.test(a) ? [a.slice(4), 'ow'] : [a, 'th']);
const rel = ts => {
  if (!ts) return '-';
  const s = Math.max(0, Date.now() / 1000 - ts);
  return s < 60 ? '방금' : s < 3600 ? Math.floor(s / 60) + '분 전' : s < 86400 ? Math.floor(s / 3600) + '시간 전' : Math.floor(s / 86400) + '일 전';
};
const hhmm = ts => new Date(ts * 1000).toLocaleTimeString('ko-KR', {hour: '2-digit', minute: '2-digit', hour12: false});
const mdTime = ts => new Date(ts * 1000).toLocaleString('ko-KR', {month: 'numeric', day: 'numeric', hour: '2-digit', minute: '2-digit', hour12: false});
const skel = (n = 3) => `<div class="skel" aria-label="불러오는 중">${'<i></i>'.repeat(n)}</div>`;
