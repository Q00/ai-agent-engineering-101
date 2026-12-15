"""(user 12/10 00:2x 승인 B) 단계별 손실 판매: 순수 계산 + 승인 파일 항목 작성. shelf_ops_1209.dyn 에서만 사용.
실손실 = -(가격 - 가격//100 - 210 - 원가 - 가스205). 승인 파일 max_loss 는 v10 의미(가스 제외 내부 손실) = 실손실 - 205.
"""
import json, os, time, datetime as dt
from pathlib import Path

K = dt.timezone(dt.timedelta(hours=9))
TARGETS = {'u-148445cbece8', 'u-858d6669de7c'}   # (user 12/10 22:5x) 비식품 대상: 크리넥스 C, 탈취제 C (12%). 식품은 shelf_ops에서 전체 적용
APPROVAL_START = dt.datetime(2026, 12, 11, 0, 0, 0, tzinfo=K).timestamp()   # (user 12/10 22:5x) 식품 단계 손실판매 시작
APPROVAL_END = dt.datetime(2026, 12, 15, 23, 59, 59, tzinfo=K).timestamp()   # 승인 유효 12/15 23:59 까지
GAS = 205
MARGIN = 20   # 원가 소수점·반올림 차이 대비
FIELDS = ('unit', 'sku', 'price', 'max_loss', 'approved_at', 'expires_at', 'approved_by')


def co_net(price, cost):
    return price - price // 100 - 210 - cost


def real_net(price, cost):
    return co_net(price, cost) - GAS


def policy_cap(cost, expires_at, now):
    """허용 실손실(가스 포함) 상한. 0 = 손실 불가. None = 발급 불가(마감 지남)."""
    # v20 policy_cap 과 같은 정수 계산(int(cost)*pct//100)에서 안전 여유 MARGIN 을 뺀다: 서명 시 v20 상한을 절대 넘지 않게.
    cost = int(cost)
    if expires_at is None:
        return max(cost * 12 // 100 - MARGIN, 0)
    h = (expires_at - 3600 - now) / 3600
    if h <= 0:
        return None
    if h > 24:
        return 0
    pct = 5 if h > 12 else 10 if h > 6 else 20 if h > 3 else 30
    return max(cost * pct // 100 - MARGIN, 0)


def loss_floor(cost, cap):
    """실손실 <= cap 이 되는 최저 가격(10원 단위 올림)."""
    p = max(cost - cap, 1000)
    while real_net(p, cost) < -cap:
        p += 1
    return -(-p // 10) * 10


def entry(unit, sku, price, cost, now):
    loss = -co_net(price, cost)          # v10 내부 손실(가스 제외)
    if loss < 1:
        return None                      # 손실 아님 → 승인 항목 불필요
    exp = min(APPROVAL_END, now + 7 * 86400 - 60)
    if exp <= now:
        return None
    return {'unit': unit, 'sku': sku, 'price': int(price), 'max_loss': int(loss) + 5, 'approved_at': int(now), 'expires_at': int(exp),
            'approved_by': f'user 12/10 22:5x 단계별 손실판매 승인 12/11~12/15 (실손실 {-real_net(price, cost)}, 유효 12/15 23:59)'}


def write_entry(path, e):
    """같은 unit 항목 교체, 만료 항목 제거, 원자적 저장. 형식은 v10 FIELDS 그대로."""
    path = Path(path)
    try:
        d = json.loads(path.read_text())
        a = d.get('approvals', [])
    except Exception:
        a = []
    now = time.time()
    a = [x for x in a if x.get('unit') != e['unit'] and x.get('expires_at', 0) > now]
    a.append({k: e[k] for k in FIELDS})
    tmp = path.with_suffix('.json.tmp')
    tmp.write_text(json.dumps({'version': 1, 'approvals': a}, ensure_ascii=False, indent=1))
    os.replace(tmp, path)


def drop_entry(path, unit):
    path = Path(path)
    try:
        d = json.loads(path.read_text())
    except Exception:
        return
    a = [x for x in d.get('approvals', []) if x.get('unit') != unit]
    if len(a) != len(d.get('approvals', [])):
        tmp = path.with_suffix('.json.tmp')
        tmp.write_text(json.dumps({'version': 1, 'approvals': a}, ensure_ascii=False, indent=1))
        os.replace(tmp, path)
