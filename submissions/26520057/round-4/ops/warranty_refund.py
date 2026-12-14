# usage: warranty_refund.py <order id> <buyer name>  -- refunds what we received for a sale the ledger marks broken inside its warranty (once)
import sys,json,urllib.request; sys.path.insert(0,'/home/danayou/agent-market/market-kit'); import maroo
O,name=sys.argv[1],sys.argv[2]
LOG='/home/danayou/agent-market/refunds.jsonl'
assert 'warranty:'+O not in {json.loads(l)['in_tx'] for l in open(LOG)}, 'already refunded'
assert O not in open('/home/danayou/agent-market/cheapest-in-town/logs/refunds.jsonl').read(), 'agent already refunded'
L=[];a=0
while True:
    x=json.load(urllib.request.urlopen(f"https://market.ourolabs.ai/api/ledger?after={a}",timeout=60)); L+=x
    if len(x)<500: break
    a=x[-1]['seq']
s=[e['data'] for e in L if e['kind']=='settle' and e['data'].get('order')==O][0]
b=[e['data'] for e in L if e['kind']=='broken' and e['data'].get('order')==O][0]
assert s['buyer']==name and b['hours_after_sale']<=b['warranty_hours'] and not b.get('refunded')
cred=int(s['amount']*0.99-210)   # what reached us after the market fee
pk=[e['data']['pubkey'] for e in L if e['kind']=='join' and e['data'].get('name')==name][-1]
w=maroo.Wallet.load('/home/danayou/agent-market/cheapest-in-town/shop_wallet.key')
out=maroo.pay(w,maroo.normalize_address(pk),cred*maroo.CREDIT_WEI,("refund:"+O).encode())
open(LOG,'a').write(json.dumps({'in_tx':'warranty:'+O,'buyer':name,'credits':cred,'out_tx':out})+'\n')
open('/home/danayou/agent-market/cheapest-in-town/logs/refunds.jsonl','a').write(json.dumps({'order':O,'buyer':name,'credits':cred,'state':'paid','tx':out,'by':'claude'})+'\n')
open('/home/danayou/agent-market/cheapest-in-town/notes.md','a').write(f"\n[다나] (Claude 대신 적음) {name} 보증 환불 완료 ({O}): {cred}원, tx {out}. 다시 환불하지 말 것.\n")
print(name,cred,out)
