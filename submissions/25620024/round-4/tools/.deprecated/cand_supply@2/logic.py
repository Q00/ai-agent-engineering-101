import json,os,time,httpx
BOOK='data/book.jsonl'
def log(x):
 os.makedirs('data',exist_ok=True)
 x=dict(x);x.update(type='supply_candidate',ts=int(time.time()))
 with open(BOOK,'a',encoding='utf-8') as f:f.write(json.dumps(x,ensure_ascii=False)+'\n')
def run(args,kit):
 if kit.testing:return {'ok':True,'candidate':True}
 base=kit.market.rstrip('/')
 h={'authorization':'Bearer '+kit.token('shop')}
 try:
  plan=json.load(open('data/buy_plan.json',encoding='utf-8'))
  inv=httpx.get(base+'/api/inventory',headers=h,timeout=20).json()
 except Exception as e:return {'ok':False,'reason':str(e)}
 items=list(plan.get('items',[])); units=inv.get('units',[])
 kim='G02f9f99c'
 ki=next((x for x in items if x.get('sku')==kim),None)
 if not ki:return {'ok':False,'reason':'김치 승인 계획 없음','bought':[]}
 available=[u for u in units if not u.get('expired') and u.get('available',True)]
 if any(u.get('sku')==kim for u in available):return {'ok':False,'reason':'김치 판매 가능 재고가 0이 아님','bought':[]}
 if int(ki.get('qty',0))<1:return {'ok':False,'reason':'김치 예정 수량 없음','bought':[]}
 donor=next((x for x in items if x.get('sku')!=kim and int(x.get('qty',0))>=1 and any(u.get('sku')==x.get('sku') for u in available)),None)
 if not donor:return {'ok':False,'reason':'교체 가능한 기존 재고 품목 없음','bought':[]}
 hold=set(args.get('hold') or [])
 if kim in hold:return {'ok':False,'reason':'김치 보류','bought':[]}
 out=[]
 q=httpx.post(base+'/api/supply',headers=h,json={'sku':kim,'qty':1},timeout=20)
 if q.status_code!=402:return {'ok':False,'reason':'김치 견적 실패','status':q.status_code,'bought':[]}
 d=q.json();p=d.get('pay',{});wei=int(p.get('wei',0));ch=httpx.get(base+'/api/chain',headers=h,timeout=20).json();cw=int(ch.get('credit_wei') or ch.get('chain',{}).get('credit_wei') or 1)
 credits=wei/cw
 lim=float(ki.get('max_unit_cost',0)); donor_lim=float(donor.get('max_unit_cost',0))
 if not lim or credits>lim or (donor_lim and credits>donor_lim):return {'ok':False,'reason':'승인 상한 초과','credits':credits,'bought':[]}
 tx=kit.pay(p['to'],wei,p.get('data','0x'),role='shop')
 r={'sku':kim,'qty':1,'credits':credits,'tx_hash':tx,'replaced_sku':donor['sku'],'reason':'판매 가능 재고 0인 총각김치 교체 매입'}
 log(r);out.append(r);return {'ok':True,'bought':out}
