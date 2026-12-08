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


HEALTH = 'data/clerk-health.json'   # 12-09: 10 h of fallback (codex limit + claude login) while lifeline only called the owner


def _health():
    try: return json.load(open(HEALTH, encoding='utf-8'))
    except Exception: return {}


def _mark(port, ok, why=''):
    """Consecutive failures per port and the first 80 characters of the last failure (limit or login text)."""
    h = _health(); e = h.get(str(port)) or {}
    h[str(port)] = {'fails': 0, 'at': int(time.time())} if ok else {'fails': int(e.get('fails') or 0) + 1, 'why': str(why)[:80], 'at': int(time.time())}
    try:
        json.dump(h, open(HEALTH, 'w', encoding='utf-8'), ensure_ascii=False)   # one path: the tool permission lists it (no .tmp)
    except Exception: pass


def live_order(order, h=None, now=None):
    """3 failures in a row: the port gets no customers while another port is not failing; retried after 10 min."""
    h = _health() if h is None else h; now = time.time() if now is None else now
    bad = lambda p: int((h.get(str(p)) or {}).get('fails') or 0) >= 3 and now - int((h.get(str(p)) or {}).get('at') or 0) < 600
    good = [c for c in order if not bad(c[0])]
    return good or order


assert [c[0] for c in live_order([(9001, 'a', ()), (9002, 'b', ())], {'9001': {'fails': 3, 'at': 100}}, 200)] == [9002]
assert [c[0] for c in live_order([(9001, 'a', ()), (9002, 'b', ())], {'9001': {'fails': 3, 'at': 100}}, 800)] == [9001, 9002]
assert len(live_order([(9001, 'a', ()), (9002, 'b', ())], {'9001': {'fails': 5, 'at': 100}, '9002': {'fails': 4, 'at': 100}}, 200)) == 2


def ask_clerk(text, history, rows, promo_note):
    """One free clerk answers. A clerk that is talking to another customer is skipped (file lock per clerk)."""
    hist = []
    for h in (history or [])[-8:]:
        if isinstance(h, dict):
            if h.get('them'): hist.append('손님: ' + str(h['them'])[:400])
            if h.get('you'): hist.append('점원: ' + str(h['you'])[:400])
    user = ('[재고]\n' + json.dumps(rows, ensure_ascii=False) + '\n\n' + (promo_note + '\n\n' if promo_note else '')
            + ('[지금까지의 대화]\n' + '\n'.join(hist) + '\n\n' if hist else '') + '[손님의 이번 말]\n' + text[:1500])
    order, deadline = live_order(clerk_order(text)), time.time() + 45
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
                body = r.json(); content = ((body.get('choices') or [{}])[0].get('message') or {}).get('content')
                d = parse_json(content)
                if d and isinstance(d.get('pick', []), list) and d.get('intent'):
                    if not TESTING[0]: _mark(port, True)
                    return d, who
                if not TESTING[0]: _mark(port, False, content or (body.get('error') or {}).get('message') or body)
            except Exception as e:
                if not TESTING[0]: _mark(port, False, f'{type(e).__name__}: {e}')
            finally:
                try: fcntl.flock(lock, fcntl.LOCK_UN); lock.close()
                except Exception: pass
    return None, None


def run(args, kit):
    return {'ok': True, 'order_for_text': [n for _, n, _ in clerk_order(str(args.get('text', '')))]}
