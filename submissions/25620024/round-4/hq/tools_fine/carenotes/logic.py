"""carenotes (CS): care notes: what we promised or got wrong for a customer, kept by name and shown once.
"""
import json, re, time, os, io, math, datetime, fcntl, httpx
_M_carenotes = True
globals().setdefault('TESTING', [False])


def _need(*mods):
    for m in mods:
        if '_M_' + m not in globals():
            exec(compile(open(f'tools/{m}/logic.py', encoding='utf-8').read(), m, 'exec'), globals())



SPEC = re.compile(r'\d+(?:\.\d+)?\s*(?:구|kg|g|ml|L|l|개입|팩|봉|미|병|개)')


def spec_gap(said, name):
    """The customer named a size ('60구') that the product we can offer does not have: 'customer / ours', else None."""
    want = [w.replace(' ', '') for w in SPEC.findall(str(said))]
    have = [w.replace(' ', '') for w in SPEC.findall(str(name))]
    if not want or any(w in have for w in want): return None
    return f'{want[0]} / {have[0] if have else "규격 표시 없음"}'


def care_add(who, note):
    """Remember something about a customer that the next answer must handle (data/care.json, written by this tool)."""
    if TESTING[0] or not who: return
    try:
        try: c = json.load(open('data/care.json', encoding='utf-8'))
        except Exception: c = {}
        c[str(who)] = (c.get(str(who), []) + [note])[-8:]
        with open('data/care.json', 'w', encoding='utf-8') as f: f.write(json.dumps(c, ensure_ascii=False))
    except Exception:
        pass


def care_for(who, now):
    """Open care notes of a customer: this tool's (data/care.json: outreach, missing items) and the review team's
    (data/care_hq.json: what went wrong for them, from their own posts). A note is shown once (data/care_seen.json)."""
    notes = []
    for f in ('data/care.json', 'data/care_hq.json'):
        try: notes += [dict(n, src=f) for n in json.load(open(f, encoding='utf-8')).get(str(who), [])]
        except Exception: pass
    try: seen = set(json.load(open('data/care_seen.json', encoding='utf-8')))
    except Exception: seen = set()
    out = [n for n in notes if n.get('ts', 0) > now - 24 * 3600 and f'{who}:{n.get("kind")}:{n.get("ts")}' not in seen]
    return out, seen


def run(args, kit):
    notes, _ = care_for(str(args.get('customer', '')), int(time.time()))
    return {'ok': True, 'open_notes': [{k: n.get(k) for k in ('kind', 'wanted', 'item', 'spec_gap', 'amount')} for n in notes]}
