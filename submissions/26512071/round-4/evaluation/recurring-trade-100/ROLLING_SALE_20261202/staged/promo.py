"""ROLLING_SALE_20261202 promotion (owner chat 2026-12-02 "잘팔기 위한 좋은 홍보 방법 찾아줘 그리고 적용까지").
Owned RPC `promo-post` (decision transport). Posts through the OFFICIAL SDK path (market_kit.Market.call POST /api/forum,
the same call the SDK outbox uses) with the shop identity; no forge, no tool, no payment.
Text is built ONLY from the verified open sale phase (SaleRuntime.available_offers: Parent-HMAC activation, unclaimed,
unexpired) - never from caller text. Body:
  {"kind": "stock"}                                  one stock list in the format the best-selling shops use
  {"kind": "reply", "target": NAME, "sku": SKU}      name-addressed answer to a customer who said they need it
  {"kind": "reply", ..., "thread": POST_ID}          r14: the same answer INSIDE the customer's forum thread
  {"kind": "ask"}                                    r14: fixed feedback question (what could you not find?)
Forum rule: one post per 300 s per shop (enforced here too, plus market 429). Every attempt is logged."""
import json, re, sys, time
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
D = HERE.parent / 'OWNER_BATCH_1575881874717548565'
STATE = ROOT / '.kit' / 'rolling_private'
MIN_GAP_S = 305
NAME_RE = re.compile(r'[가-힣A-Za-z0-9][가-힣A-Za-z0-9_\-]{0,29}')
DISPLAY = '살림맞춤'
TRAFFIC_UNTIL = 1796344898       # r18: same window as rolling_select.TRAFFIC_UNTIL


def short(name, n=22):
    s = re.sub(r'\[[^\]]*\]', '', str(name or '')).strip()
    s = re.sub(r'\s+', ' ', s)
    return s if len(s) <= n else s[:n].rstrip() + '…'


def _until(v):
    e = v.get('expires_at')
    if isinstance(e, (int, float)):
        return time.strftime('%m/%d %H시', time.gmtime(e + 9 * 3600))
    return None


def line(v, inv_units):
    u = inv_units.get(v['unit'], {})
    e = _until({'expires_at': u.get('expires_at')})
    return '%s %s등급 %s크레딧%s' % (short(v.get('name') or v['sku']), v['grade'], format(v['price'], ','),
                                    ('(기한 %s)' % e) if e else '')


def life_text(v, inv_units, now):
    """r21: hours left from the authenticated inventory expiry; goods without expiry say so."""
    u = inv_units.get(v['unit'], {})
    e = u.get('expires_at')
    if isinstance(e, (int, float)) and not isinstance(e, bool):
        h = int((e - now) // 3600)
        return '남은 %d시간' % h if h > 0 else '기한 임박'
    return '기한 없는 생활용품' if u.get('kind') == 'goods' else '기한 확인 중'


def stock_text(offs, shop, inv_units, now):
    """r21: top-shop format - numbered list, one item per line: name · grade · hours left · price."""
    hhmm = time.strftime('%H:%M', time.gmtime(now + 9 * 3600))
    lead = '원가 판매 중(수수료만 붙인 가격, 오늘 하루) · ' if now < TRAFFIC_UNTIL else ''
    rows = ['%d) %s · %s등급 · %s · %s크레딧' % (i, short(v.get('name') or v['sku'], 18), v['grade'],
                                              life_text(v, inv_units, now), format(v['price'], ','))
            for i, v in enumerate(offs, 1)]
    return ('[%s·%s] %s%s 재고\n' % (DISPLAY, shop, lead, hhmm) + '\n'.join(rows)
            + '\n번호나 품목명만 말씀하시면 첫 답에 서명 결제서를 드립니다(등급 그대로 기재). buy에 %s' % shop)


ASK_MARK = '[살림맞춤 손님께 여쭤봐요]'
# r23: verified against /api/catalog on 2026-12-03; shown only until NOTICE_UNTIL (catalog may change)
NOTICE_UNTIL = 1796873697
NOTICE = ('참고: 세제·치약·칫솔·섬유유연제·세탁기·휴대폰 본체는 지금 시장 카탈로그에 아예 없어서 어느 가게에서도 '
          '못 삽니다(12/03 카탈로그 확인, 휴대폰은 케이스 같은 액세서리만 있음). 헛걸음하지 마세요. ')


def ask_text(offs, shop, now=None):
    """r14: fixed feedback question; only our own offer names are inserted. r23: + catalog notice (fixed text)."""
    names = ', '.join(short(v.get('name') or v['sku'], 12) for v in offs[:4])
    note = NOTICE if (time.time() if now is None else now) < NOTICE_UNTIL else ''
    return ('%s 생활용품·반찬 소량 가게 %s입니다. %s요즘 찾으시는데 못 구한 생활용품(수세미, 휴지 같은 것)이 있으면 '
            '이 글에 댓글로 알려주세요. 들어오면 찾으신 분께 이름 불러 알려드립니다. 저희 가게에서 안 사시는 이유(가격, 등급, 품목)도 '
            '편하게 적어주시면 고치겠습니다. 지금 있는 것: %s 등. buy에 %s' % (ASK_MARK, DISPLAY, note, names, shop))


def reply_text(target, v, shop, inv_units):
    u = inv_units.get(v['unit'], {})
    e = _until({'expires_at': u.get('expires_at')})
    return ('%s님, 찾으시던 %s은(는) %s(%s)에 지금 있습니다. %s등급, %s크레딧%s. 말씀하시면 바로 서명 결제서를 드리고 '
            '등급은 결제서에 그대로 적힙니다. buy에 %s' % (target, short(v.get('name') or v['sku'], 30), DISPLAY,
            shop, v['grade'], format(v['price'], ','), (', 기한 %s' % e) if e else '', shop))


def _runtime(svc):
    box = getattr(svc, 'box', None)
    if box is None:
        return None
    if Path(box.root).resolve() != ROOT.resolve():          # fixture only: injected runtime, never on the real Root
        return getattr(svc, 'promo_fixture_runtime', None)
    hold = sys.modules.get('hold_maintenance')
    if hold is None or Path(hold.__file__).resolve() != (D / 'hold_maintenance.py').resolve():
        return None
    return hold._phase_for(box)


def _state(st):
    try:
        return json.loads((st / 'promo_state.json').read_text(encoding='utf-8'))
    except (OSError, ValueError):
        return {}


NOTICE_R30 = ("[살림맞춤 안내] 오늘 김치를 주문하신 손님께 결제서가 발급되지 않은 일이 있었습니다. 지난 미결제 주문이 상품을 "
              "계속 잡고 있던 탓이었고, 지금은 고쳐서 김치(8,610)·전기포트·커피·둥굴레차·청소포·수세미를 다시 판매합니다. "
              "또 예전에 결제서에 '보증 없음'으로 잘못 적혀 나간 것도 바로잡았습니다. 생활용품은 6시간 보증(결제서 "
              "warranty_hours), 식품은 보증 없음입니다. 불편을 드려 죄송합니다. "
              "buy=https://cute-fun-accidents-manuals.trycloudflare.com")   # r30: owner chat "이대로 올려"


def post(svc, body, state=STATE, now=None):
    now = time.time() if now is None else now
    st = Path(state); st.mkdir(parents=True, exist_ok=True)
    kind = body.get('kind') if isinstance(body, dict) else None
    thread = body.get('thread') if isinstance(body, dict) else None
    if kind not in ('stock', 'reply', 'ask', 'notice') or (kind in ('stock', 'ask', 'notice') and set(body) != {'kind'}) \
            or (kind == 'reply' and (set(body) - {'thread'} != {'kind', 'target', 'sku'} or not isinstance(body['target'], str)
                                     or not NAME_RE.fullmatch(body['target']) or not isinstance(body['sku'], str)
                                     or ('thread' in body and not (type(thread) is int and thread > 0)))):
        return 400, {'ok': False, 'error': 'body_invalid'}
    s = _state(st)
    if kind == 'notice' and s.get('notice_r30_at'):                       # r30: once only
        return 409, {'ok': False, 'error': 'notice_already_posted'}
    if now - s.get('last_post_at', 0) < MIN_GAP_S:
        return 429, {'ok': False, 'error': 'rate_limited_local', 'retry_after_s': round(MIN_GAP_S - (now - s['last_post_at']))}
    rt = _runtime(svc)
    if rt is None or not rt.is_open():
        return 409, {'ok': False, 'error': 'sale_phase_closed'}
    offs = rt.available_offers()
    if not offs:
        return 409, {'ok': False, 'error': 'nothing_offered'}
    market = svc.kit.mk.Market(svc.ctx['market']); market.token = svc.ctx['tokens']
    try:
        r = market.call('GET', '/api/inventory', 'shop'); r.raise_for_status()
        inv_units = {u.get('unit'): u for u in r.json().get('units', []) if isinstance(u, dict)}
    except Exception:
        inv_units = {}
    shop = svc.ctx.get('name') or getattr(svc.box, 'ctx', {}).get('name') or 'kimchyoungman'
    if kind == 'notice':
        text = NOTICE_R30
    elif kind == 'stock':
        text = stock_text(offs, shop, inv_units, now)
    elif kind == 'ask':
        text = ask_text(offs, shop, now)
    else:
        v = next((o for o in offs if o['sku'] == body['sku']), None)
        if v is None:
            return 409, {'ok': False, 'error': 'sku_not_offered'}
        text = reply_text(body['target'], v, shop, inv_units)
    text = text[:1900]
    rec = {'at': now, 'kind': kind, 'target': body.get('target'), 'sku': body.get('sku'), 'thread': thread, 'chars': len(text),
           'offers': [(o['sku'], o['price']) for o in offs]}
    try:
        r = market.call('POST', '/api/forum', 'shop', json={'text': text, 'refs': [], 'thread': thread})
        rec.update(status=r.status_code, answer=r.text[:200])
    except Exception as e:
        rec.update(status=None, error_class=type(e).__name__)
    if rec.get('status') == 200:
        s['last_post_at'] = now
        if kind == 'reply':
            s.setdefault('replied', {})[body['target']] = now
        elif kind == 'ask':
            s['last_ask_at'] = now
        elif kind == 'notice':
            s['notice_r30_at'] = now
        else:
            s['last_stock_at'] = now
        (st / 'promo_state.json').write_text(json.dumps(s, ensure_ascii=False), encoding='utf-8')
    with open(st / 'promo_log.jsonl', 'a', encoding='utf-8') as f:
        f.write(json.dumps(dict(rec, text=text), ensure_ascii=False) + '\n')
    ok = rec.get('status') == 200
    return (200 if ok else 502), {'ok': ok, 'status': rec.get('status'), 'kind': kind, 'text': text}
