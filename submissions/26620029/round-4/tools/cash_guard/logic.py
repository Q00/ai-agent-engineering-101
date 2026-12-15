import json, pathlib, httpx

def run(args, kit):
    s=json.loads(pathlib.Path('playbook/safety.json').read_text(encoding='utf-8'))
    role=args.get('role','shop')
    addr=kit.address(role)
    r=httpx.post('https://rpc-testnet.maroo.io',json={'jsonrpc':'2.0','id':1,'method':'eth_getBalance','params':[addr,'latest']},timeout=15).json()
    bal=int(r['result'],16)//10**15
    spend=int(args.get('spend',0))
    start=s.get('start_credits') or bal
    floor=max(s['cash_floor_min'],int(s['cash_floor_ratio']*start))
    why=[]
    if bal-spend<floor: why.append(f'cash floor {floor}')
    if spend>s['max_single_buy_ratio']*bal: why.append(f"above {s['max_single_buy_ratio']:.0%} of balance")
    return {'role':role,'balance':bal,'spend':spend,'floor':floor,'ok':not why,'why':why,'ask_person':spend>s['ask_person_above_ratio']*bal}
