import json,re
from pathlib import Path
import httpx
R='https://rpc-testnet.maroo.io';H=r'0x[0-9a-f]{64}';O=r'o-[0-9a-f]{12}';SHOP='0x2df8766bac5cb2f82e7aa90553902c67a7e2080b'
def rows(p):
 try:return [json.loads(x) for x in Path(p).read_text(encoding='utf-8').splitlines() if x.strip()]
 except FileNotFoundError:return []
def rpc(c,m,*p):
 r=c.post(R,json=dict(jsonrpc='2.0',id=1,method=m,params=list(p)));r.raise_for_status();return r.json().get('result')
def tx_info(c,h):
 t=rpc(c,'eth_getTransactionByHash',h)
 if not t:return dict(tx=h,found=False,status='not_on_chain')
 rc=rpc(c,'eth_getTransactionReceipt',h);f=t['from'].lower();to=(t.get('to') or '').lower()
 st='pending' if not rc else 'success' if int(rc['status'],16)==1 else 'failed'
 d='shop_to_customer' if f==SHOP else 'customer_to_shop' if to==SHOP else 'other'
 return dict(tx=h,found=True,status=st,direction=d,frm=f,to=to,tokrw=int(t.get('value','0x0'),16)//10**15,block=int(rc['blockNumber'],16) if rc else None)
def order_report(c,o):
 recs=[r for r in rows('data/refunds.jsonl') if r.get('order')==o]
 pays=[tx_info(c,h) for h in dict.fromkeys(r['tx'] for r in recs if isinstance(r.get('tx'),str) and re.fullmatch(H,r['tx']))][:2]
 refs=[dict(tx_info(c,r['refund']),kind=r.get('kind','warranty')) for r in recs if r.get('state')=='sent' and isinstance(r.get('refund'),str) and re.fullmatch(H,r['refund'])][:5]
 payer={p['frm'] for p in pays if p.get('direction')=='customer_to_shop'}
 for x in refs:x['to_original_payer']=bool(payer) and x.get('to') in payer
 good=[x for x in refs if x.get('status')=='success' and x.get('direction')=='shop_to_customer']
 paid=sum(p['tokrw'] for p in pays if p.get('status')=='success' and p.get('direction')=='customer_to_shop');back=sum(x['tokrw'] for x in good)
 if not recs:s=f'{o}: 환불 기록이 없습니다.'
 else:
  s=f'{o}: 손님 결제 {paid:,}원'+''.join(f", 환불 {x['tokrw']:,}원 {'성공' if x['status']=='success' else x['status']}({'원래 결제 지갑으로' if x['to_original_payer'] else '다른 지갑으로'}, 거래 {x['tx']}, 블록 {x['block']})" for x in refs)
  s+=f'. 환불 성공 합계 {back:,}원.' if refs else '. 보낸 환불 거래가 아직 없습니다.'
 return dict(ok=True,order=o,payments=pays,refunds=refs,paid_tokrw=paid,refunded_tokrw=back,summary=s)
def run(a,k):
 h=str(a.get('tx') or '').lower();o=str(a.get('order') or '')
 if not (re.fullmatch(H,h) or re.fullmatch(O,o)) or (h and o):return {'ok':False,'error':'bad_args','usage':'{"order":"o-12자리"} 또는 {"tx":"0x64자리"} 하나만'}
 if getattr(k,'testing',False):return {'ok':False,'error':'network_disabled_in_test'}
 with httpx.Client(timeout=10,trust_env=False) as c:
  if o:return order_report(c,o)
  x=tx_info(c,h);return dict(ok=True,tx=x,summary=f"거래 {h}: {x['status']}"+(f", {x['direction']}, {x['tokrw']:,}원, 블록 {x['block']}" if x.get('found') else ''))
