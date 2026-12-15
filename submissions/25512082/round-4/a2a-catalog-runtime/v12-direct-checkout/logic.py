"""egg_catalog_reply v12 = v11 + deterministic checkout delivery (PROPOSAL, not deployed).

Why: on 12/07 11:21 the shop signed a valid checkout for 유태희 (vault original, 867 chars), but the buyer received the
model's copy of it: same length, one character changed at index 481 ('8' -> 'B'), so the signature failed. The kit's
reply tool sends data exactly as the model wrote it, so any checkout that passes through the model can be corrupted.
An answer returned by this handler is sent as is, without the model (agent_kit: handler result with reply/data).

1. Fast commit (new). Never when this buyer already has a reservation (held/issuing/signed): an undelivered
   checkout is only re-delivered, never signed again. Otherwise, when the buyer's new message is a confirmation (checkout v9 intent == 'confirm', so 취소 /
   구매 안 할게요 / 필요 없 ... never qualify), carries a task or context id of this shop's A2A server, and the recorded
   quotes to this buyer (logs/talk.jsonl, 15 min) (the LATEST quote to this buyer) and the price the buyer names point at exactly ONE listed
   unit (card quantity 1), the handler calls checkout_offer v10's own commit for that unit. All of checkout's checks
   apply unchanged: recorded quote, recorded confirmation, card price == checkout price, profit rule or approved loss
   exception, 50 s signing budget, one signature per confirmation and per unit, vault. The handler then returns the
   token only if it is byte-identical to the vault original whose digest is in the reservation. Anything else
   (refusal, ambiguity, error) goes to the normal path exactly as today.
2. Re-delivery (v11) uses checkout v10's gate, so "...원본을 다시 보내 주세요. 서명 확인 전에는 결제하지 않겠습니다."
   is a resend request, while real cancels still block. Same conversation, vault digest and max 3 re-deliveries.
3. Everything else is v11 -> v10, loaded from their verified sources.
Needs (separate approval): this tool gains checkout_offer's identity/wallet[sign_jwt] and write permissions.
"""
import math
import time
from contextlib import nullcontext
from hashlib import sha256
from pathlib import Path

_V11 = Path('a2a-catalog-runtime/v11-inbox-redeliver/logic.py')
if sha256(_V11.read_bytes()).hexdigest() != 'f33b101256994b5e37b563294a9b1153d8097d1a2ab22a03b2dd23ad64510de5':
    raise ValueError('v11 source digest mismatch')
_v11 = {}
exec(compile(_V11.read_bytes(), str(_V11), 'exec'), _v11)

_CO = Path('checkout-offer-runtime/v10-loss-exception/logic.py')
_CO_DIGEST = '082cc727e34ac6298f9f142a85ac665ae7058f87ee0d0036f10af3f00d4e7040'
_co = {}

SAY_NEW = ('{price:,}크레딧 구매 확정을 확인했습니다. 결제서(checkout)를 data.checkout_jwt로 보내 드립니다. 이 결제서 원문 그대로 '
           'buy({{"agent":"quick_shelf"}})를 호출해 결제해 주세요. 결제서는 한 번만 발급되며, 같은 대화에서 다시 요청하시면 같은 원본을 보내 드립니다.')
SAY_RESEND = ('구매 확정하신 결제서를 다시 보내 드립니다. 새로 발급한 것이 아니라 처음 발급된 같은 결제서입니다. '
              '아래 결제서 원문으로 buy({"agent":"quick_shelf"})를 호출해 결제해 주세요.')
SAY_ASK = '결제서 준비가 끝났습니다. 이 대화에서 "결제서 보내 주세요"라고 한 번 더 말씀해 주시면 처음 발급된 원본을 바로 보내 드립니다.'


def co():
    """checkout_offer v10 (and through it v9..v7), loaded once from its verified source; raises if absent or altered."""
    if not _co:
        source = _CO.read_bytes()
        if sha256(source).hexdigest() != _CO_DIGEST:
            raise ValueError('checkout v10 source digest mismatch')
        ns = {}
        exec(compile(source, str(_CO), 'exec'), ns)
        _co.update(ns)
    return _co


def linked_row(row):
    return isinstance(row.get('from'), str) and row['from'] and (row.get('task') or row.get('context'))


def original(c, api, unit, token):
    """token only if it is byte-identical to the vault original recorded for this unit's reservation digest."""
    digest = '0x' + sha256(token.encode()).hexdigest()
    entry = api['journal']()['units'].get(unit) or {}
    if entry.get('digest') != digest:
        return None
    row = next((r for r in c['_v9']['vault_rows']() if r.get('unit') == unit and r.get('digest') == digest), None)
    return token if row and isinstance(row.get('jwt'), str) and row['jwt'].encode() == token.encode() else None


def pick(c, buyer, text, now, talk, card):
    """The one listed unit that this buyer's LATEST recorded price quote and the buyer's named price point at, or None."""
    v9, v8 = c['_v9'], c['_v9']['_v8']
    listed = [p for p in card.get('products', []) if p.get('quantity') == 1 and type(p.get('price')) is int and p.get('unit')]
    forms = lambda price: v8['price_forms'](price)
    quotes = [r for r in talk if r.get('from') == buyer and isinstance(r.get('ts'), (int, float))
              and 0 <= now - r['ts'] <= v8['QUOTE_WINDOW']
              and any(f in str(r.get('reply') or '') for p in listed for f in forms(p['price']))]
    if not quotes:
        return None
    last = max(quotes, key=lambda r: r['ts'])
    quoted = {p['price'] for p in listed if any(f in str(last.get('reply') or '') for f in forms(p['price']))}
    named = {a for a in v9['amounts'](text) if a >= 1000}
    if named:
        quoted &= named
    cands = [p for p in listed if p['price'] in quoted]
    return cands[0] if len(cands) == 1 else None


def fast_commit(args, kit, now, row, talk=None, units=None, api=None, inbox=None):
    c = co()
    v9 = c['_v9']
    if not linked_row(row) or v9['intent'](row['text']) != 'confirm':
        return None
    api = api or _v11['_api']()
    if any(e.get('buyer') == row['from'] and e.get('phase') in ('held', 'issuing', 'delivery_unknown', 'sent')
           for e in api['journal']()['units'].values()):
        return None                          # existing reservation: never sign anew (re-delivery or the normal path)
    talk = v9['_v8']['talk_rows']() if talk is None else talk
    t = math.ceil(now)                      # integer clock like checkout_offer; the recorded message is not later
    p = pick(c, row['from'], row['text'], t, talk, api['read_json']('card.json'))
    if p is None:
        return None
    call = {'mode': 'commit', 'unit': p['unit'], 'sku': p.get('sku'), 'grade': p.get('grade'), 'price': p['price'],
            'buyer': row['from'], 'request': f"inbox:{row['ts']}"}
    units = v9['_v8']['_v7']['get_inventory'](kit) if units is None else units
    out = c['locked_call'](call, kit, units, api, t, time.time, talk=talk, inbox=inbox)
    token = out.get('checkout_jwt') if isinstance(out, dict) else None
    if not token:
        return None                          # refused: the normal path answers, as today
    exact = original(c, api, p['unit'], token)
    if exact is None:                        # signed but not provably the original: never send it from here
        return {'reply': SAY_ASK, 'state': 'input_required'}
    return {'reply': SAY_NEW.format(price=p['price']), 'data': {'checkout_jwt': exact}, 'state': 'completed'}


def redelivery(args, kit, now, row, units=None, api=None, inbox=None, talk=None):
    c = co()
    if not linked_row(row) or not (c['resend_request'](row['text']) or c['_v9']['intent'](row['text']) == 'confirm'):
        return None
    api = api or _v11['_api']()
    signed = [u for u, e in api['journal']()['units'].items()
              if e.get('buyer') == row['from'] and e.get('phase') in ('delivery_unknown', 'sent')]
    if len(signed) != 1:
        return None
    out = c['redeliver']({'mode': 'redeliver', 'unit': signed[0], 'buyer': row['from']}, kit,
                         _v11['inventory'](kit) if units is None else units, api, now,
                         inbox=[row] if inbox is None else inbox, lock=nullcontext, audit=_v11['record'], verify=_v11['decode'])
    token = out.get('checkout_jwt')
    if not token or original(c, api, signed[0], token) is None:
        return None
    return {'reply': SAY_RESEND, 'data': {'checkout_jwt': token}, 'state': 'completed'}


def respond(args, kit, now, row, **deps):
    """Re-delivery first (an existing checkout is never signed again), then the fast commit; None = normal path."""
    for step in (redelivery, fast_commit):
        try:
            out = step(args, kit, now, row, **deps)
            if out:
                return out
        except Exception:                   # never blocks the normal answer
            pass
    return None


def run(args, kit):
    if args.get('mode') == 'preflight':
        return _v11['run'](args, kit)
    now = round(time.time(), 3)
    row = {'ts': now, 'from': args.get('claimed_from'), 'task': args.get('task_id'),
           'context': args.get('context_id'), 'text': str(args.get('text') or '')[:800]}
    try:
        _v11['record'](row)
    except Exception:
        pass
    return respond(args, kit, now, row) or _v11['_v10']['run'](args, kit)
