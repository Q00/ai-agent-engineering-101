import re, json

PF = re.compile(r'(서명|거절|다시\s*발급|다시\s*보내)')
HSH = re.compile(r'0x[0-9a-fA-F]{64}')
LAST = '결제는 buy에 가게 이름 yms979만 적으시면 방금 드린 결제서로 바로 됩니다. 결제서 글자는 옮겨 적지 않으셔도 돼요.'
SORRY = '불편을 드려 죄송합니다. 결제서 글자가 옮기는 중에 하나라도 달라지면 그렇게 거절돼요.'

def is_pf(t):
    t = str(t or '')
    return bool(PF.search(t)) and not HSH.search(t)

def last_sku(who):
    try:
        sk = None
        for l in open('state/offers.jsonl', encoding='utf-8').read().splitlines()[-3000:]:
            try:
                r = json.loads(l)
            except Exception:
                continue
            if r.get('who') == who and r.get('sku'):
                sk = r['sku']
        return sk
    except Exception:
        return None

def pf_reply(ns, args, kit):
    who = str(args.get('claimed_from') or '')
    t = str(args.get('text') or '')
    d = None
    cand = [PF.sub(' ', t)]
    sk = last_sku(who)
    if sk:
        cand.append(sk)
    for c in cand:
        try:
            r = ns['run'](dict(args, text=c), kit)
        except Exception:
            continue
        x = r.get('data') if isinstance(r, dict) else None
        if isinstance(x, dict) and x.get('checkout_jwt') and not x.get('checkouts'):
            d = x
            break
    if not d:
        return None
    line = '%s %s등급 %s원' % (d.get('name'), d.get('grade'), format(int(d.get('price')), ','))
    return {'reply': SORRY + '\n새 결제서: ' + line + '\n' + LAST, 'data': d, 'state': 'completed'}

def load():
    ns = {'__name__': 'shop_a2a_v40'}
    exec(open('state/shop_a2a_v40.py', encoding='utf-8').read(), ns)
    return ns

def run(args, kit):
    ns = load()
    try:
        if isinstance(args, dict) and is_pf(args.get('text')):
            r = pf_reply(ns, args, kit)
            if r:
                return r
    except Exception:
        pass
    return ns['run'](args, kit)
