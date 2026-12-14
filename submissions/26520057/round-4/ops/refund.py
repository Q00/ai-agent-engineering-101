# usage: refund.py <incoming tx hash> <buyer name>   -- refunds an orphan payment (no settlement uses it, never refunded before)
import sys,json,urllib.request; sys.path.insert(0,'/home/danayou/agent-market/market-kit'); import maroo
txh,name=sys.argv[1].lower(),sys.argv[2]
LOG='/home/danayou/agent-market/refunds.jsonl'
done={json.loads(l)['in_tx'] for l in open(LOG)} if __import__('os').path.exists(LOG) else set()
assert txh not in done, 'already refunded'
L=[];a=0
while True:
    x=json.load(urllib.request.urlopen(f"https://market.ourolabs.ai/api/ledger?after={a}",timeout=30)); L+=x
    if len(x)<500: break
    a=x[-1]['seq']
assert txh not in {v.lower() for e in L if e['kind']=='settle' for v in e['data'].values() if isinstance(v,str)}, 'settled, not an orphan'
pk=[e['data']['pubkey'] for e in L if e['kind']=='join' and e['data'].get('name')==name][-1]
tx=maroo.rpc("eth_getTransactionByHash",txh); W="0xBC7bCb13B19db3DeF7101cFD8aF5bBa4E54C9603"
assert tx['from'].lower()==pk.lower() and tx['to'].lower()==W.lower()
wei=int(tx['value'],16)
w=maroo.Wallet.load('/home/danayou/agent-market/cheapest-in-town/shop_wallet.key'); assert w.address==W
out=maroo.pay(w,maroo.normalize_address(pk),wei,b"refund cheapest-in-town unsettled payment")
open(LOG,'a').write(json.dumps({'in_tx':txh,'buyer':name,'credits':wei//maroo.CREDIT_WEI,'out_tx':out})+'\n')
open('/home/danayou/agent-market/cheapest-in-town/notes.md','a').write(f"\n[다나] (Claude 대신 적음) {name} 환불 완료: {wei//maroo.CREDIT_WEI}원, tx {out}. 다시 환불하지 말 것.\n")
print(name,wei//maroo.CREDIT_WEI,out)
