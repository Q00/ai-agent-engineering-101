// Formatting and the owner desk call, shared by every view.
import {clsx, type ClassValue} from 'clsx';
import {twMerge} from 'tailwind-merge';

export const cn = (...a: ClassValue[]) => twMerge(clsx(a));
export const num = (v: any) => (+v || 0).toLocaleString('ko-KR');
export const won = (v: any) => (v < 0 ? '−' : '') + num(Math.abs(Math.round(+v || 0)));
export const sgn = (v: number) => (v > 0 ? '+' : v < 0 ? '−' : '') + num(Math.abs(Math.round(v)));
export const pct = (v: number, base: number, d = 1) => (base ? ((100 * v) / base).toFixed(d) + '%' : '-');
export const short = (v: number) => {
  const a = Math.abs(v);
  return (v < 0 ? '−' : '') + (a >= 1e6 ? (a / 1e6).toFixed(a >= 1e7 ? 0 : 1) + 'M' : a >= 1e3 ? Math.round(a / 1e3) + 'k' : String(a));
};
export const hhmm = (ts: number) => new Date(ts * 1000).toLocaleTimeString('ko-KR', {hour: '2-digit', minute: '2-digit', hour12: false});
export const md = (ts: number) => new Date(ts * 1000).toLocaleString('ko-KR', {month: 'numeric', day: 'numeric', hour: '2-digit', minute: '2-digit', hour12: false});
export const mdD = (ts: number) => new Date(ts * 1000).toLocaleDateString('ko-KR', {month: 'long', day: 'numeric'});
export const dayLabel = (s: string) => { const [, m, d] = s.split('-'); return `${+m}월 ${+d}일` };
export const dayShort = (s: string) => s.slice(5).replace('-', '/');
export const today = () => new Date().toLocaleDateString('sv-SE');
export const rel = (ts: number) => {
  if (!ts) return '-';
  const s = Math.max(0, Date.now() / 1000 - ts);
  return s < 60 ? '방금' : s < 3600 ? Math.floor(s / 60) + '분 전' : s < 86400 ? Math.floor(s / 3600) + '시간 전' : Math.floor(s / 86400) + '일 전';
};
export const pname = (w: string) => String(w).replace(/-[0-9a-f]{4}$/i, '');
export const pid = (w: string) => (String(w).match(/-([0-9a-f]{4})$/i) || [])[1] || '';

export async function deskCall(path: string, body?: any) {
  const r = await fetch('/owner/' + path, body
    ? {method: 'POST', headers: {'content-type': 'application/json'}, body: JSON.stringify(body)}
    : {cache: 'no-store'});
  const j = await r.json().catch(() => ({}));
  if (!r.ok) throw new Error(j.error || 'HTTP ' + r.status);
  return j;
}

// The agent's tool names in the owner's words (same table as the chat page's common.js).
export const ACT: Record<string, [string, string]> = {
  status: ['현황 확인', 'th'], review_slice: ['리뷰 요약', 'th'], settle_trace: ['정산 추적', 'mo'], market_call: ['시장 조회', 'mk'],
  a2a_handler: ['손님 응대', 'sl'], reply: ['답장', 'sl'], card_writer: ['카드 게시', 'sl'], stock_and_price: ['진열과 가격', 'sl'],
  pay_guard: ['송금 검사', 'mo'], memory: ['메모 정리', 'th'], write_note: ['메모', 'th'], recall: ['기록 검색', 'th'],
  wholesale_card: ['도매 카드', 'sl'], read_tool: ['도구 읽기', 'th'], forge_tool: ['도구 제작', 'bd'], sleep: ['대기', 'zz'],
  app_say: ['먼저 말하기', 'ow'], app_show_card: ['카드 보내기', 'ow'], app_owner_limits: ['한도 확인', 'ow'], app_ask_owner: ['주인에게 질문', 'ow'],
  warranty_refund: ['보증 환불', 'mo'], handler_recovery_scan: ['응대기 복구 점검', 'th'],
};
export const CAT: Record<string, string> = {mk: '시장', sl: '판매', mo: '돈', th: '생각', bd: '제작', ow: '주인', zz: '대기'};
export const act = (a: string): [string, string] => ACT[a] || (/^app_/.test(a) ? [a.slice(4), 'ow'] : [a, 'th']);
export const PCT: [string, string][] = [['max_pay_per_day', '하루 매입'], ['max_pay_per_call', '회당 매입'], ['max_loss_per_day', '처분 손실/일']];
