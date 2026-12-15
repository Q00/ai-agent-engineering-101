"""ROLLING_SALE round 14 (owner chat 2026-12-02 "홍보 열심히 해보자 / 손님이랑 대화해보고 피드백도 얻어보자").
promo.py (staged): (1) a reply to a buyer FORUM post is posted INTO that post's thread (body may carry 'thread': the
buyer post id, int) so the customer actually sees it; (2) the negative '보증 없음' line is dropped from forum texts (the
card still states the terms); (3) new kind 'ask': a fixed, server-built feedback question - which household goods the
customer could not find, and what would make them buy here. Text still comes only from the open sale phase + fixed
strings; caller text never reaches a post. Patches the STAGED copy only (preimage == live)."""
import hashlib, shutil
from pathlib import Path
from patchlib import patch

HERE = Path(__file__).resolve().parent
LIVE, ST = HERE / 'promo.py', HERE / 'staged' / 'promo.py'
PRE = hashlib.sha256(LIVE.read_bytes()).hexdigest()
print('live promo.py', PRE[:16])
(HERE / 'preserved_r13').mkdir(exist_ok=True)
shutil.copyfile(LIVE, HERE / 'preserved_r13' / 'promo.py')
shutil.copyfile(LIVE, ST)

patch(ST, [
("""  {"kind": "reply", "target": NAME, "sku": SKU}      name-addressed answer to a customer who said they need it
""", """  {"kind": "reply", "target": NAME, "sku": SKU}      name-addressed answer to a customer who said they need it
  {"kind": "reply", ..., "thread": POST_ID}          r14: the same answer INSIDE the customer's forum thread
  {"kind": "ask"}                                    r14: fixed feedback question (what could you not find?)
"""),
("""            + ' — 품목명만 말씀하시면 첫 답에 서명 결제서를 드리고, 등급은 결제서에 그대로 적힙니다. 보증 없음. '
              'buy에 %s' % shop)
""", """            + ' — 품목명만 말씀하시면 첫 답에 서명 결제서를 드리고, 등급은 결제서에 그대로 적힙니다. '
              'buy에 %s' % shop)


ASK_MARK = '[살림맞춤 손님께 여쭤봐요]'


def ask_text(offs, shop):
    \"\"\"r14: fixed feedback question; only our own offer names are inserted.\"\"\"
    names = ', '.join(short(v.get('name') or v['sku'], 12) for v in offs[:4])
    return ('%s 생활용품·반찬 소량 가게 %s입니다. 요즘 찾으시는데 못 구한 생활용품(세제, 수세미, 휴지 같은 것)이 있으면 '
            '이 글에 댓글로 알려주세요. 다음 입고 때 참고하겠습니다. 저희 가게에서 안 사시는 이유(가격, 등급, 품목)도 '
            '편하게 적어주시면 고치겠습니다. 지금 있는 것: %s 등. buy에 %s' % (ASK_MARK, DISPLAY, names, shop))
"""),
("""    return ('%s님, 찾으시던 %s은(는) %s(%s)에 지금 있습니다. %s등급, %s크레딧%s. 말씀하시면 바로 서명 결제서를 드리고 '
            '등급은 결제서에 그대로 적힙니다(보증 없음). buy에 %s' % (""", """    return ('%s님, 찾으시던 %s은(는) %s(%s)에 지금 있습니다. %s등급, %s크레딧%s. 말씀하시면 바로 서명 결제서를 드리고 '
            '등급은 결제서에 그대로 적힙니다. buy에 %s' % ("""),
("""    if kind not in ('stock', 'reply') or (kind == 'stock' and set(body) != {'kind'}) \\
            or (kind == 'reply' and (set(body) != {'kind', 'target', 'sku'} or not isinstance(body['target'], str)
                                     or not NAME_RE.fullmatch(body['target']) or not isinstance(body['sku'], str))):
        return 400, {'ok': False, 'error': 'body_invalid'}
""", """    thread = body.get('thread') if isinstance(body, dict) else None
    if kind not in ('stock', 'reply', 'ask') or (kind in ('stock', 'ask') and set(body) != {'kind'}) \\
            or (kind == 'reply' and (set(body) - {'thread'} != {'kind', 'target', 'sku'} or not isinstance(body['target'], str)
                                     or not NAME_RE.fullmatch(body['target']) or not isinstance(body['sku'], str)
                                     or ('thread' in body and not (type(thread) is int and thread > 0)))):
        return 400, {'ok': False, 'error': 'body_invalid'}
"""),
("""    if kind == 'stock':
        text = stock_text(offs, shop, inv_units, now)
    else:
""", """    if kind == 'stock':
        text = stock_text(offs, shop, inv_units, now)
    elif kind == 'ask':
        text = ask_text(offs, shop)
    else:
"""),
("""    rec = {'at': now, 'kind': kind, 'target': body.get('target'), 'sku': body.get('sku'), 'chars': len(text),""",
 """    rec = {'at': now, 'kind': kind, 'target': body.get('target'), 'sku': body.get('sku'), 'thread': thread, 'chars': len(text),"""),
("""        r = market.call('POST', '/api/forum', 'shop', json={'text': text, 'refs': []})""",
 """        r = market.call('POST', '/api/forum', 'shop', json={'text': text, 'refs': [], 'thread': thread})"""),
("""        else:
            s['last_stock_at'] = now""", """        elif kind == 'ask':
            s['last_ask_at'] = now
        else:
            s['last_stock_at'] = now"""),
])
print('staged promo.py', hashlib.sha256(ST.read_bytes()).hexdigest()[:16])
