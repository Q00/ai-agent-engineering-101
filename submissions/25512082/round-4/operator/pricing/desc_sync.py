"""(user 12/10 22:5x 승인 3) 공개 카드 description 을 실제 판매 가능 재고(카드 quantity 1 + 공식 인증 재고)·현재가·인증 등급으로 갱신.
card.json 의 description 필드만 바꾼다(card.json.lock 사용, 원자적 저장). 5분 주기, 바뀔 때만 기록. 에이전트 코드·도구 무변경."""
import sys, json, os, time, fcntl, statistics as S, datetime as dt
from pathlib import Path
sys.path.insert(0, '/tmp/claude-1000/s/683940562608/scratchpad')
OPS = Path('/home/user/student/AX/ai-agent-engineering-101-round4/submissions/25512082/round-4')
LED = '/tmp/claude-1000/s/683940562608/scratchpad/ledger.jsonl'
LIVE = Path('/home/user/ax-round4-backup/claude-scripts/live.log')
BK = Path('/home/user/ax-round4-backup/card-desc-backups'); BK.mkdir(exist_ok=True)
from kit_shim import inventory

def live(kind, msg):
    with LIVE.open('a') as f: f.write(f"[{dt.datetime.now().strftime('%m/%d %H:%M:%S')}] {kind} | {msg}\n")

def medians():
    now = time.time(); m = {}
    try:
        for l in open(LED):
            e = json.loads(l)
            if e['kind'] == 'settle' and e['ts'] > now - 48 * 3600 and 'amount' in e['data']:
                d = e['data']; m.setdefault((d['sku'], d.get('grade')), []).append(d['amount'])
    except OSError: pass
    return {k: int(S.median(v)) for k, v in m.items() if len(v) >= 5}

def short(name):
    for a, b in (('독도사랑 ', ''), ('[도드람한돈] ', '도드람 '), ('[본사공식] ', ''), ('[마녀바스켓] ', ''), ('[파손보상] ', ''), (' / 26년산 햅쌀 / 상등급 단일품종', '')):
        name = name.replace(a, b)
    return name[:34].strip()

def build():
    inv = {u['unit']: u for u in inventory()}
    card = json.loads((OPS / 'card.json').read_text())
    med = medians(); items = []
    for p in card['products']:
        u = inv.get(p.get('unit'))
        if not u or p.get('quantity') != 1: continue
        g = u.get('grade') or p.get('grade'); price = int(p['price'])
        mk = med.get((p['sku'], g)); tag = f" (시장 {g}등급 중간가 {mk:,}보다 저렴)" if mk and price < mk else ''
        exp = u.get('expires_at'); ex = f", 소비기한 {dt.datetime.fromtimestamp(exp).strftime('%m/%d')}" if exp else ''
        items.append((0 if tag else 1, -(mk - price) if mk else 0, f"{short(p['name'])} {g}등급 {price:,}{ex}{tag}"))
    items.sort()
    head = ("[결제 안내] 결제서는 발급 후 30분 이내에 결제해 주세요. 30분 이내에 입금이 확인되지 않으면 예약이 취소될 수 있습니다. "
            "예약 취소 이후에는 기존 결제서로 입금하지 말아 주세요. ") + f"quick_shelf · 지금 바로 결제되는 실재고(모두 1개, 시장 인증 등급·{dt.datetime.now().strftime('%m/%d %H:%M')} 기준): "
    tail = (" · 상품명·등급·가격을 적고 '구매 확정, 바로 결제합니다'라고 보내 주시면 첫 답에 서명 결제서를 드립니다."
            " 예약·판매 완료 상품은 목록에 없습니다. 등급과 소비기한은 시장 인증 재고 그대로입니다.")
    return head + ' · '.join(x[2] for x in items) + tail, len(items)

def apply(desc):
    with open(OPS / 'card.json.lock', 'a') as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        card = json.loads((OPS / 'card.json').read_text())
        old = card.get('description', '')
        if old.split('기준): ', 1)[-1] == desc.split('기준): ', 1)[-1]: return False
        (BK / f"desc-{time.strftime('%m%d-%H%M%S')}.txt").write_text(old)
        card['description'] = desc
        tmp = OPS / 'card.json.desc.tmp'; tmp.write_text(json.dumps(card, ensure_ascii=False, indent=2)); os.replace(tmp, OPS / 'card.json')
        return True

if __name__ == '__main__':
    once = '--once' in sys.argv
    while True:
        try:
            d, n = build()
            if apply(d): live('카드 설명 갱신', f"판매 가능 {n}개 · {d[:300]}")
        except Exception as e:
            live('카드 설명 오류', repr(e)[:200])
        if once: break
        time.sleep(300)
