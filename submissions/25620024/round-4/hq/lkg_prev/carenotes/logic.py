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
    for f in ('data/care.json', 'data/care_hq.json', 'data/staples.json'):   # staples: what this customer buys most, at any shop (HQ, from the ledger)
        try: notes += [dict(n, src=f) for n in json.load(open(f, encoding='utf-8')).get(str(who), [])]
        except Exception: pass
    try: seen = set(json.load(open('data/care_seen.json', encoding='utf-8')))
    except Exception: seen = set()
    out = [n for n in notes if n.get('ts', 0) > now - 24 * 3600 and f'{who}:{n.get("kind")}:{n.get("ts")}' not in seen]
    return out, seen


def refund_evidence(n):
    """13주차 6): what a refund line must show: the order (or, for a payment the market never settled, that payment's tx) and
    the refund's own tx, both shortened. The order and payment come from our book's refund line with the same tx."""
    tx = str(n.get('tx_hash') or '')
    row = {}
    try:
        for l in open('data/book.jsonl', encoding='utf-8'):
            if '"refund"' in l and tx and tx in l:
                z = json.loads(l)
                if z.get('type') == 'refund' and z.get('tx_hash') == tx: row = z
    except Exception: pass
    order, src = n.get('order') or row.get('order'), n.get('source_tx') or row.get('source_tx')
    head = f"주문 {order}" if order and order != 'unsettled' else (f"정산 전 결제 {str(src)[:10]}…" if src else "주문 기록 없음")
    return f"{head} · 환불 거래 {tx[:10]}…"


def refund_answer(who):
    """A customer we already paid back asks whether the refund arrived: the answer is in data/care.json, not on the market
    ledger (a refund is a wallet transfer). 11-27 01:30 the branch manager looked at the ledger and said 'no record'."""
    try: notes = [n for n in json.load(open('data/care.json', encoding='utf-8')).get(str(who), []) if n.get('kind') == 'refunded']
    except Exception: notes = []
    if not notes: return ''
    n = notes[-1]
    return (f"{str(who).split('-')[0]}님, 환불은 완료됐습니다({refund_evidence(n)}). {int(n.get('amount', 0)):,}크레딧을 손님 지갑으로 돌려드렸고, 환불 거래 해시는 "
            f"{n.get('tx_hash')}입니다. 지갑 내역에서 이 해시로 확인하실 수 있습니다. 불편을 드려 죄송합니다.")


def run(args, kit):
    notes, _ = care_for(str(args.get('customer', '')), int(time.time()))
    return {'ok': True, 'open_notes': [{k: n.get(k) for k in ('kind', 'wanted', 'item', 'spec_gap', 'amount')} for n in notes]}
