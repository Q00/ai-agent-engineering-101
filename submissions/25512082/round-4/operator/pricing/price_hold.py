"""(user 12/11 04:2x) 자동 가격 조정 제한: 시장 동일 상품·등급 최근 24h 정산 중간가보다 이미 싸고
발급 마감 24h 초과(식품) 상품은 '미판매 시간' 5% 인하를 하지 않도록 shelf_dyn_state의 last만 갱신한다.
기존 코드 무변경. 시장가 초과 시 인하 규칙·발급 마감 24h 이내 단계별 손실판매·비식품 손실판매 대상(크리넥스·탈취제)은 그대로.
shelf_ops가 상태 파일을 쓴 직후에만 쓴다(덮어쓰기 경합 방지)."""
import json, time, datetime as dt, statistics
from pathlib import Path
OPS = Path('/home/user/student/AX/ai-agent-engineering-101-round4/submissions/25512082/round-4')
D_PATH = Path('/home/user/ax-round4-backup/claude-scripts/shelf_dyn_state.json')
LEDGER = Path('/tmp/claude-1000/s/683940562608/scratchpad/ledger.jsonl')
LIVE = Path('/home/user/ax-round4-backup/claude-scripts/live.log')
LOSS_TARGETS = {'u-148445cbece8', 'u-858d6669de7c'}
END = dt.datetime(2026, 12, 15, 23, 59).timestamp()
def live(tag, msg):
    with LIVE.open('a') as f: f.write(f"[{dt.datetime.now():%m/%d %H:%M:%S}] {tag} | {msg}\n")
def medians():
    out, cut = {}, time.time() - 24 * 3600
    with LEDGER.open() as f:
        f.seek(max(0, LEDGER.stat().st_size - 40_000_000)); f.readline()
        for l in f:
            if '"settle"' not in l: continue
            e = json.loads(l); d = e['data']
            if e['ts'] > cut and d.get('sku') and isinstance(d.get('amount'), (int, float)): out.setdefault((d['sku'], d.get('grade')), []).append(d['amount'])
    return {k: statistics.median(v) for k, v in out.items() if len(v) >= 3}
import os; os.chdir(OPS)
held_prev = set(); mt = D_PATH.stat().st_mtime
while time.time() < END:
    try:
        while D_PATH.stat().st_mtime == mt: time.sleep(3)
        time.sleep(2); mt = D_PATH.stat().st_mtime
        card = json.loads((OPS / 'card.json').read_text()); st = json.loads((OPS / 'reservation-state.json').read_text())['units']
        inv = {}
        try:
            import sys; sys.path.insert(0, '/tmp/claude-1000/s/683940562608/scratchpad'); import kit_shim
            r = kit_shim.inventory(); inv = {u['unit']: u for u in (r.get('units') if isinstance(r, dict) else r)}
        except Exception: pass
        med = medians(); now = time.time(); D = json.loads(D_PATH.read_text()); held = set(); notes = []
        for p in card['products']:
            u = p.get('unit')
            if u in st and u in D and D[u].get('last', 0) < now: D[u]['last'] = now   # 결제서 대기 중엔 미판매 시간 누적 안 함(30분 취소 직후 인하 방지)
            if p.get('quantity') != 1 or u in st or u in LOSS_TARGETS or u not in D: continue
            m = med.get((p.get('sku'), p.get('grade'))); exp = (inv.get(u) or {}).get('expires_at')
            if not m or p['price'] >= m: continue
            if exp is not None and (exp - 3600 - now) <= 24 * 3600: continue
            if D[u].get('last', 0) < now: D[u]['last'] = now
            held.add(u); notes.append(f"{p.get('name', '')[:10]} {p.get('grade')} {p['price']:,}<{int(m):,}")
        if mt == D_PATH.stat().st_mtime: D_PATH.write_text(json.dumps(D)); mt = D_PATH.stat().st_mtime
        if held != held_prev: live('가격 인하 제한', f"시장보다 싼 상품(발급 마감 24h 초과) 미판매 인하 보류 {len(held)}개: " + ' · '.join(notes)); held_prev = held
    except Exception as e:
        live('오류', f'price_hold: {type(e).__name__}: {str(e)[:100]}'); time.sleep(60)
