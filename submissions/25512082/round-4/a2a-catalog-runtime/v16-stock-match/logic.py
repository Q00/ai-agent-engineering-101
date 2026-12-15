"""egg_catalog_reply v16 = v15 unchanged + accurate answers to plain stock inquiries (user approval 12/08 21:0x).

Problem seen on 12/08: the v6 lookup answers '정확히 확인할 상품명 또는 규격을 알려주세요' whenever one word outside its fixed
list remains (장광숙 14:18 asked for the exact 미소진 수세미 10P we had), and the model path says '재고 없음' for similar
products (전웅수 실내용 탈취제 -> 코코도르 섬유 탈취제, 유태희 1인분 즉석조리식품 -> 햄야채볶음밥).

v16: v15 runs first and decides everything it decides today (inbox record, re-delivery of an original, first-reply
commit, v10 path). Only when v15's answer is the clarify text, the 'could not read stock' text or a defer, AND the message
is a plain stock inquiry (no checkout data, no explicit unconditional purchase, no cancel/refund/payment/complaint/
negotiation/resend words in it or the last 4 turns, the buyer holds no open reservation), v16 matches the message against
units sellable now: certified inventory row, not in the reservation journal / blocked / offers, before invoice cutoff
(expiry - 1 h), card listing with the same sku and grade, quantity 1 and an int price (a mismatching listing is skipped,
never fatal). Match = synonym table, distinctive product-name words, category leaf words.
Matches -> one reply listing them (name, grade, price, expiry) and the exact sentence that buys at once.
No match -> defer to the model (v16 never claims 'no stock'). v16 never signs and writes only the metrics line.
"""
import datetime as dt
import json
import re
import time
from hashlib import sha256
from pathlib import Path

import httpx

_V15 = Path('a2a-catalog-runtime/v15-request-is-purchase/logic.py')
if sha256(_V15.read_bytes()).hexdigest() != 'e0661cf3296c7f13f8e473179d9e3343f66c951cbdee73fa58873a0dbe45f8d2':
    raise ValueError('v15 source digest mismatch')
_v15 = {'__name__': 'egg_catalog_reply_v15'}
exec(compile(_V15.read_bytes(), str(_V15), 'exec'), _v15)

KST = dt.timezone(dt.timedelta(hours=9))
GAPS = ('정확히 확인할 상품명 또는 규격을 알려주세요', '찾으시는 상품을 최대 8개로', '현재 재고 정보를 확인하지 못했습니다')
ASK = re.compile(r'재고|있나요|있을까요|있습니까|있어요|있는지|있으면|파나요|파시나요|판매|취급|가격|얼마|소비기한|유통기한|찾(?:고|습|는|아)')
SKIP = re.compile(r'취소|환불|입금|송금|정산|결제\s*(?:했|완료|거절|거부|실패|오류|됐|되었)|거절|거부|보증|불량|파손(?!\s*보상)|교환|반품|할인|깎|협상|'
                  r'에누리|다시\s*(?:보내|발급|주)|재전송|재발급|원본|서명이|서명\s*(?:불일치|오류|확인)|예약')
BUY = re.compile(r'구매\s*확정|살게요|사겠습니다|구매합니다|주문합니다|결제하겠|구매하겠')
COND = re.compile(r'있으면|맞으면|확인되면|확인되는|면\s*살|괜찮으면|가능하면')
CHECKOUT = re.compile(r'결제서\s*(?:를\s*|도\s*|좀\s*)?(?:보내|주세요|주십시오|발급|주시면|요청|부탁)')
ACTIVE = ('held', 'issuing', 'delivery_unknown', 'sent', 'legacy')
SYN = (  # (message words, product name or category words)
    (r'탈취|냄새|방향제|섬유\s*향|룸\s*스프레이|페브리즈', r'탈취'),
    (r'휴지|화장지|티슈|두루마리', r'크리넥스|티슈|화장지'),
    (r'즉석|간편식|조리\s*식품|한\s*끼|1\s*인분|혼밥|볶음밥|간단히\s*먹|데워\s*먹|전자레인지', r'볶음밥|칼국수'),
    (r'칼국수|국수|면\s*요리|면류', r'칼국수|국수'),
    (r'계란|달걀|유정란|맥반석', r'계란'),
    (r'(?<!찹)쌀(?!\s*(?:땅콩|국수|과자))|현미|잡곡|백미', r'쌀|현미|잡곡'),
    (r'김치|총각|알타리|반찬', r'김치|반찬'),
    (r'두부', r'두부'),
    (r'삼겹살|돼지\s*고기|돼지|한돈', r'삼겹살|돼지|한돈'),
    (r'수세미|설거지|주방\s*(?:청소|세척)', r'수세미'),
    (r'프라이팬|후라이팬|냄비|조리\s*도구|주방\s*도구|주방\s*용품', r'프라이팬|냄비'),
    (r'주방\s*용품', r'수세미'),
    (r'케이블|충전기|충전\s*선|C\s*타입|타입\s*C|USB|고속\s*충전', r'케이블'),
    (r'생수|먹는\s*물|식수|샘물', r'생수|샘물'),
    (r'멸치|건어물', r'멸치'),
    (r'가자미|생선', r'가자미'),
    (r'우유|요거트|요구르트', r'우유|요거트'),
)
STOP = set('국산 국산콩 상등급 단일품종 년산 무항생제 구이용 본사공식 무라벨 대용량 초고속 핸드폰 노트북 충전 생분해 망사 '
           '세라믹코팅 인덕션겸용 데코 소프트 와이드 파손보상 소금포함 느리게 단단한 농협 대란 특대 내외 손질 천일식품 식품 '
           '엄마손 군산 세트 인세트 포함 난각번호 소스 옥수수 구운 생 번 한계란 무김치 알타리 3겹 PLA 롱 CtoC 햅쌀 '
           '섬유 섬유향수 향기 기타 가공식품 가공 조리 육류 주방용품 용품 생활잡화 개인위생용품 통신기기 통신기기액세서리 이미용 정리용품'.split())


def words(name):
    return {w for w in re.findall(r'[가-힣]{2,}|[A-Za-z]{3,}', name or '') if w not in STOP}


def leaf_words(category):
    leaf = str(category or '').split('>')[-1]
    return {w for w in re.split(r'[/\s]+', leaf) if len(w) >= 2 and w not in STOP and not w.startswith('기타')}


def matches(text, row):
    name, cat = row.get('name') or '', row.get('category') or ''
    for ask, have in SYN:
        if re.search(ask, text, re.I) and (re.search(have, name) or re.search(have, cat.split('>')[-1])):
            return True
    return any(w in text for w in words(name) | leaf_words(cat))


def sellable(rows, card, state, others, now):
    """Units a checkout can be issued for now; a listing that does not match the certified unit is skipped, not fatal."""
    blocked = set(state.get('units', {})) | set(state.get('blocked', {})) | set(others)
    listed = {}
    for p in card.get('products', []):
        if isinstance(p, dict) and p.get('unit'):
            listed.setdefault(p['unit'], []).append(p)
    out = []
    for r in rows:
        ps = listed.get(r.get('unit')) or []
        if len(ps) != 1 or r['unit'] in blocked:
            continue
        p, exp = ps[0], r.get('expires_at')
        if (p.get('sku'), p.get('grade'), p.get('quantity')) != (r.get('sku'), r.get('grade'), 1) or type(p.get('price')) is not int or p['price'] <= 0:
            continue
        if exp is not None and exp - 3600 <= now:
            continue
        out.append((r, p))
    return out


def answer(text, rows, card, state, others, now):
    hits = [(r, p) for r, p in sellable(rows, card, state, others, now) if matches(text, r)][:8]
    if not hits:
        return None
    lines = ['확인 결과, 문의하신 내용과 관련해 지금 바로 판매 가능한 실재고입니다.']
    for r, p in hits:
        exp = r.get('expires_at')
        lines.append(f"- {r['name']} · {r['grade']}등급 · {p['price']:,}크레딧 · 1개" +
                     (f" · 소비기한 {dt.datetime.fromtimestamp(exp, KST):%m/%d %H:%M} KST" if exp else ''))
    lines.append('위 목록에 없는 품목은 현재 판매 가능한 재고가 확인되지 않았습니다.')
    r, p = hits[0]
    lines.append(f'구매하실 상품은 예: "{r["name"]} {r["grade"]}등급 {p["price"]:,}크레딧 결제서 보내 주세요"처럼 상품·등급·가격을 그대로 보내 주시면 '
                 '바로 서명 결제서를 드립니다.')
    return '\n'.join(lines)


def inquiry(args, state):
    text = args.get('text')
    if not isinstance(text, str) or not 3 <= len(text) <= 600 or args.get('data') or not ASK.search(text) or SKIP.search(text):
        return False
    if (BUY.search(text) or CHECKOUT.search(text)) and not COND.search(text):
        return False
    for turn in (args.get('history') or [])[-4:]:
        if isinstance(turn, dict) and SKIP.search(str(turn.get('them') or '')):
            return False
    buyer = args.get('claimed_from')
    return not any(e.get('buyer') == buyer and e.get('phase') in ACTIVE for e in state.get('units', {}).values())


def read(path):
    return json.loads(Path(path).read_text())


def load(kit):
    r = httpx.get(kit.market + '/api/inventory', headers={'authorization': 'Bearer ' + kit.token('shop')}, timeout=2.4)
    r.raise_for_status()
    inv = r.json()
    rows = inv['units'] if isinstance(inv, dict) else inv
    return rows, read('card.json'), read('reservation-state.json'), set(read('offers.json')) | set(read('offers.archive.json'))


def gap(out):
    return isinstance(out, dict) and not out.get('data') and (
        out.get('defer') is True or any(str(out.get('reply') or '').startswith(g) for g in GAPS))


def run(args, kit):
    out = _v15['run'](args, kit)
    if args.get('mode') == 'preflight' or not gap(out):
        return out
    start = time.monotonic()
    try:
        rows, card, state, others = load(kit)
        if not inquiry(args, state):
            return out
        reply = answer(args['text'], rows, card, state, others, time.time())
    except Exception:
        return out
    if reply is None:
        return out if out.get('defer') else {'defer': True}
    if getattr(kit, 'testing', False) is False and args.get('task_id'):
        try:
            with Path('a2a-response-metrics.jsonl').open('a') as f:
                f.write(json.dumps({'at': time.time(), 'elapsed_ms': round((time.monotonic() - start) * 1000), 'v16': len(reply)}) + '\n')
        except OSError:
            pass
    return {'reply': reply, 'state': 'input_required'}
