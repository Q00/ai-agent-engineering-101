import httpx,time

def run(args,kit):
 try:   # 12-09 owner '승인' (hq/closeout_plan.md): from 12-14 21:00 KST nothing is bought
  import json; co=json.load(open('data/closeout.json',encoding='utf-8'))
  if co.get('enabled') and time.time()>=float(co['at']['buy_stop']):return {'ok':False,'error':'마감: 12-14 21:00 이후 매입 중지'}
 except (OSError,ValueError,KeyError,TypeError):pass
 q=args.get('quote'); to=str(args.get('to','')).lower(); data=args.get('data','0x')
 try: wei=int(args.get('wei',0))
 except: return {'ok':False,'error':'결제액이 정수가 아닙니다.'}
 if not isinstance(q,dict) or not to or wei<=0:return {'ok':False,'error':'quote, to, wei가 필요합니다.'}
 k=next((x for x in ('expires_at','valid_until','expires') if x in q),None)
 if k is None:return {'ok':False,'error':'만료 시각 없는 견적은 결제하지 않습니다.'}
 try:
  exp=float(q[k]); exp=exp/1000 if exp>100000000000 else exp
  if time.time()>=exp:return {'ok':False,'error':'만료된 견적에는 송금하지 않습니다.'}
 except:return {'ok':False,'error':'견적 만료 시각을 확인할 수 없습니다.'}
 for k in ('total_wei','wei','amount_wei'):
  if k in q and int(q[k])!=wei:return {'ok':False,'error':'견적 금액과 결제액이 다릅니다.'}
 for k in ('to','pay_to','recipient'):
  if k in q and str(q[k]).lower()!=to:return {'ok':False,'error':'견적 수신자와 결제 대상이 다릅니다.'}
 tx=kit.pay(to,wei,data,role='shop')
 r=httpx.post(kit.market.rstrip('/')+'/api/supply',headers={'authorization':'Bearer '+kit.token('shop')},json={'quote':q,'tx_hash':tx},timeout=20)
 try: body=r.json()
 except: body={'text':r.text}
 return {'status':r.status_code,'tx_hash':tx,'body':body}
