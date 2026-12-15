import os
P = 'state/a2a_new_v11.py'
ADD = '''
# --- p389
_flow_p389 = _flow
def _flow(a, kit, ns):
    text = str(a.get('text') or '')
    if re.search(r'인증서|grade|null', text, re.I) and not re.search(r'G[0-9a-f]{8}', text):
        return {'reply': '주문서(결제서)에는 상품명·SKU·등급·가격이 함께 적히고, 등급은 지금 재고 기준입니다. 식품은 남은 기한도 말씀드립니다. 어떤 품목인지 알려주시면 등급을 확인해 바로 주문서를 드리겠습니다.', 'state': 'input_required'}
    r = _flow_p389(a, kit, ns)
    try:
        rep = str(r.get('reply') or '') if isinstance(r, dict) else ''
        m = re.match(r'([^\\n]*?는 지금 없습니다\\(다음 입고 약 \\d+분 뒤\\)\\.)', rep)
        rows = re.findall(r'(?m)^\\d+[)번].*', rep)
        if m and rows:
            miss = [w for w in FOOD if w in text]
            rest = text
            for w in miss: rest = rest.replace(w, ' ')
            toks = [t for t in re.findall(r'[가-힣]{2,}', rest) if not re.search(r'있|주세|하나|좀|얼마|사고|싶|맞|있나', t)]
            if miss and not any(t in x for t in toks for x in rows):
                return {'reply': m.group(1) + ' 다른 품목을 말씀해 주시면 바로 주문서를 드리겠습니다.', 'state': 'input_required'}
    except Exception:
        pass
    return r
'''
OLD = "    for w in VEG:\n        if w in text and w in n and not any(x in text for x in NOT):\n"
NEW = "    for w in VEG:\n        if any(w in tk and tk != w and tk in n for tk in re.findall(r'[가-힣]+', text)): continue\n        if w in text and w in n and not any(x in text for x in NOT):\n"
def run(args, kit):
    s = open(P, encoding='utf-8').read()
    if 'p389' in s: return {'already': True}
    if OLD not in s: return {'err': 'veg_ok pattern missing'}
    t = s.replace(OLD, NEW) + ADD
    compile(t, P, 'exec')
    if args.get('apply') and not kit.testing:
        open('state/a2a_new_v11_bak389.py', 'w', encoding='utf-8').write(s)
        open(P + '.tmp', 'w', encoding='utf-8').write(t); os.replace(P + '.tmp', P)
        return {'applied': len(t)}
    return {'ok': True, 'len': len(t)}