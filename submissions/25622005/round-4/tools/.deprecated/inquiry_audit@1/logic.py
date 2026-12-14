import json, os, re
from collections import Counter

def run(args, kit):
    lines = int(args.get('lines') or 80)
    sample_logs = args.get('sample_logs')
    records = []
    if isinstance(sample_logs, list):
        records = sample_logs
    else:
        path = 'logs/talk.jsonl'
        if os.path.exists(path):
            with open(path, 'r', encoding='utf-8') as f:
                raw = f.readlines()[-lines:]
            for ln in raw:
                ln = ln.strip()
                if not ln:
                    continue
                try:
                    records.append(json.loads(ln))
                except Exception:
                    continue

    reasons = Counter()
    unmet_queries = []
    no_checkout_buy = []
    total_in = 0
    checkout_issued = 0
    buy_kw = ('결제', '살게', '살래', '구매', '주문', '주세요', '부탁', '결제서')

    for r in records:
        # support various log schemas
        req = r.get('in') or r.get('text') or r.get('request') or r.get('user') or ''
        rep = r.get('out') or r.get('reply') or r.get('response') or r.get('assistant') or ''
        data = r.get('data') or {}
        if isinstance(req, dict):
            req = req.get('text') or json.dumps(req, ensure_ascii=False)
        if isinstance(rep, dict):
            data = rep.get('data') or data
            rep = rep.get('reply') or rep.get('text') or json.dumps(rep, ensure_ascii=False)
        req = str(req)
        rep = str(rep)
        if not req:
            continue
        total_in += 1
        has_jwt = bool(isinstance(data, dict) and data.get('checkout_jwt')) or ('checkout_jwt' in rep) or ('결제서' in rep and '발급' in rep)
        if has_jwt:
            checkout_issued += 1
            reasons['checkout_issued'] += 1
            continue
        if any(k in rep for k in ('없습니다', '재고가 없', '품절', '없어요', '준비되지 않았')):
            reasons['out_of_stock'] += 1
            if len(unmet_queries) < 10:
                unmet_queries.append(req[:60])
        elif any(k in rep for k in ('어렵습니다', '힘듭니다', '하한', '거절')):
            reasons['price_rejected'] += 1
        elif any(k in req for k in buy_kw):
            reasons['buy_intent_no_checkout'] += 1
            if len(no_checkout_buy) < 10:
                no_checkout_buy.append({'req': req[:60], 'rep': rep[:60]})
        else:
            reasons['info_only'] += 1

    return {
        'ok': True,
        'analyzed': total_in,
        'checkout_issued': checkout_issued,
        'reasons': dict(reasons),
        'unmet_samples': unmet_queries,
        'no_checkout_buy_samples': no_checkout_buy
    }
