"""townday (재경): payday and market day from the customers' calendar, and the discount for them.
"""
import json, re, time, os, io, math, datetime, fcntl, httpx
_M_townday = True
globals().setdefault('TESTING', [False])


def _need(*mods):
    for m in mods:
        if '_M_' + m not in globals():
            exec(compile(open(f'tools/{m}/logic.py', encoding='utf-8').read(), m, 'exec'), globals())



def town_event(kit):
    """The customers' calendar (one real hour is one of their days): payday every 30th day, market day every 5th.
    Policy v7: 5% off on payday, 3% on market day, 7% when both. Returns (percent, label)."""
    now, v = time.time(), None
    try:
        c = json.load(open('data/village_cache.json', encoding='utf-8'))
        if int(now // 3600) == c.get('day') and now - c.get('at', 0) < 600 and not TESTING[0]: v = c['v']   # the day is one real hour
    except Exception:
        pass
    try:
        if v is None:
            v = httpx.get(kit.market.rstrip('/') + '/api/village', timeout=5).json()
            if not TESTING[0]:
                with open('data/village_cache.json', 'w', encoding='utf-8') as f:
                    f.write(json.dumps({'day': int(now // 3600), 'at': now, 'v': {'payday': v.get('payday'), 'market_day': v.get('market_day')}}))
        pay, mkt = bool(v.get('payday')), bool(v.get('market_day'))
    except Exception:
        return 0, ''
    return (7, '월급날·장날') if pay and mkt else (5, '월급날') if pay else (3, '장날') if mkt else (0, '')


def run(args, kit):
    pct, name = town_event(kit)
    return {'ok': True, 'event': name, 'discount_pct': pct}
