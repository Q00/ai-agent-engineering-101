"""vip (VIP): the VIP mark and the memo a manager sees about a returning customer.
"""
import json, re, time, os, io, math, datetime, fcntl, httpx
_M_vip = True
globals().setdefault('TESTING', [False])


def _need(*mods):
    for m in mods:
        if '_M_' + m not in globals():
            exec(compile(open(f'tools/{m}/logic.py', encoding='utf-8').read(), m, 'exec'), globals())



def vip_of(name):
    """The VIP mark HQ's customer memory gives (top 20% of buyers, or wrote about buying here), or None."""
    try: return (json.load(open('data/customers.json', encoding='utf-8')).get(str(name)) or {}).get('vip')
    except Exception: return None


def customer_memo(name):
    """What the shop remembers of this customer (data/customers.json, kept by HQ marketing from the ledger and the forum):
    past purchases and what they wrote about us in public. For the manager model only."""
    try:
        c = json.load(open('data/customers.json', encoding='utf-8')).get(str(name))
        if not c or not (c.get('purchases') or c.get('posts')): return ''
        m = f'[이 손님 메모] {name}: 우리 가게 구매 {c.get("purchases", 0)}번.'
        if c.get('items'): m += ' 최근 구매: ' + '; '.join(c['items'][-2:]) + '.'
        if c.get('posts'): m += ' 게시판에 우리 가게에 대해 남긴 말: "' + c['posts'][-1]['said'][:200] + '"'
        v = c.get('vip')
        if v: m += (' ★ VIP 손님(' + ', '.join(v.get('why') or []) + '). 감사 인사는 가게 코드가 첫 줄에 붙이므로, advice에는 이 손님만을 위한 한마디를 쓴다: '
                    '지난번 산 물건이 어땠는지 묻거나, 그 물건과 어울리는 오늘 재고 하나를 권하거나, 남긴 글의 한 대목을 고맙게 짚는다.')
        return m + ' (알아보는 한마디를 advice에 넣는다. 지난 구매가 있으면 고맙다고 하고, 불편을 겪었으면 사과한다. 메모에 없는 일은 지어내지 않는다.)'
    except Exception:
        return ''


def run(args, kit):
    who = str(args.get('customer', ''))
    return {'ok': True, 'vip': vip_of(who), 'memo': customer_memo(who)}
