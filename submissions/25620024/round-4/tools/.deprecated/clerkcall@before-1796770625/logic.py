"""clerkcall (세일즈): calls a free manager model with the customer's words and the stock list; parses its JSON.
"""
import json, re, time, os, io, math, datetime, fcntl, httpx
_M_clerkcall = True
globals().setdefault('TESTING', [False])


def _need(*mods):
    for m in mods:
        if '_M_' + m not in globals():
            exec(compile(open(f'tools/{m}/logic.py', encoding='utf-8').read(), m, 'exec'), globals())


_need('clerkprompt')
def parse_json(s):
    s = str(s or '')
    a, b = s.find('{'), s.rfind('}')
    if a < 0 or b <= a: return None
    try:
        d = json.loads(s[a:b + 1])
        return d if isinstance(d, dict) else None
    except Exception:
        return None


def clerk_order(text):
    """Which clerk to try first: the one whose product family the customer named, then the others. This only spreads
    the customers over the clerks; every clerk reads the whole message and the whole stock list."""
    ms = managers()
    first = [c for c in ms if any(w in text for w in c[2])]
    return first + [c for c in ms if c not in first]


def ask_clerk(text, history, rows, promo_note):
    """One free clerk answers. A clerk that is talking to another customer is skipped (file lock per clerk)."""
    hist = []
    for h in (history or [])[-8:]:
        if isinstance(h, dict):
            if h.get('them'): hist.append('손님: ' + str(h['them'])[:400])
            if h.get('you'): hist.append('점원: ' + str(h['you'])[:400])
    user = ('[재고]\n' + json.dumps(rows, ensure_ascii=False) + '\n\n' + (promo_note + '\n\n' if promo_note else '')
            + ('[지금까지의 대화]\n' + '\n'.join(hist) + '\n\n' if hist else '') + '[손님의 이번 말]\n' + text[:1500])
    order, deadline = clerk_order(text), time.time() + 45
    for wait in (False, True):                           # first only free clerks; then wait for the first one
        for port, who, _ in order:
            if time.time() > deadline: return None, None
            try:
                lock = open(f'data/clerk-{port}.lock', 'w')
                fcntl.flock(lock, fcntl.LOCK_EX if wait else fcntl.LOCK_EX | fcntl.LOCK_NB)
            except Exception:
                continue
            try:
                r = httpx.post(f'http://127.0.0.1:{port}/v1/chat/completions', timeout=max(5, deadline - time.time()),
                               json={'model': 'cli', 'messages': [{'role': 'system', 'content': SYSTEM.format(who=who)},
                                                                  {'role': 'user', 'content': user}]})
                d = parse_json(r.json()['choices'][0]['message']['content'])
                if d and isinstance(d.get('pick', []), list) and d.get('intent'): return d, who
            except Exception:
                pass
            finally:
                try: fcntl.flock(lock, fcntl.LOCK_UN); lock.close()
                except Exception: pass
    return None, None


def run(args, kit):
    return {'ok': True, 'order_for_text': [n for _, n, _ in clerk_order(str(args.get('text', '')))]}
