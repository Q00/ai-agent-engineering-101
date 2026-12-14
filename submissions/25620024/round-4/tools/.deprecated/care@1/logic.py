import json,os,time,httpx

AUTO_MAX=30000
DAILY=100000

def read_book():
 out=[]
 try:
  for l in open('data/book.jsonl',encoding='utf-8'):
   try:out.append(json.loads(l))
   except:pass
 except:pass
 return out

def append(rec):
 os.makedirs('data',exist_ok=True)
 with open('data/book.jsonl','a',encoding='utf-8') as f:f.write(json.dumps(rec,ensure_ascii=False)+'\n')

def find_sale(entries,shop,order):
 for e in entries if isinstance(entries,list) else []:
  d=e.get('data') if isinstance(e,dict) else None
  if isinstance(d,dict) and d.get('shop')==shop and str(d.get('order'))==str(order) and d.get('price') is not None:
   return {'seq':e.get('seq'),'price':int(d['price']),'sku':d.get('sku'),'unit':d.get('unit')}
 return None

def judge(sale,book,order,now):
 if not sale:return 'needs_hq',0,'원장에서 우리 판매로 확인되지 않음'
 for z in book:
  if z.get('type')=='refund_check' and str(z.get('order'))==str(order) and z.get('decision')=='auto':
   return 'reject',0,'이미 이 주문은 환불 판정을 받았음'
 amt=sale['price']
 if amt>AUTO_MAX:return 'needs_hq',amt,'3만 초과: 사장님 승인 필요'
 day=sum(int(z.get('amount',0)) for z in book if z.get('type')=='refund_check' and z.get('decision')=='auto' and now-z.get('ts',0)<86400)
 if day+amt>DAILY:return 'needs_hq',amt,'일일 환불 합계 10만 초과: 사장님 승인 필요'
 return 'auto',amt,'원장 확인, 한도 이내'

def run(args,kit):
 op=str(args.get('op','')); now=int(time.time()); book=read_book()
 if op=='verify':
  order=args.get('order')
  if not order:return {'ok':False,'error':'order_required'}
  n=max(1,min(500,int(args.get('last',500))))
  r=httpx.get(kit.market.rstrip('/')+'/api/ledger',params={'after':-n},timeout=15)
  if r.status_code!=200:return {'ok':False,'status':r.status_code}
  sale=find_sale(r.json(),kit.name,order)
  dec,amt,why=judge(sale,book,order,now)
  append({'type':'refund_check','order':order,'decision':dec,'amount':amt,'why':why,'sale':sale,'ts':now})
  return {'ok':True,'decision':dec,'amount':amt,'why':why,'sale':sale}
 if op=='remember':
  c=str(args.get('customer','')).strip(); note=str(args.get('note','')).strip()
  if not c or not note:return {'ok':False,'error':'customer_and_note_required'}
  append({'type':'customer','customer':c,'note':note,'ts':now})
  return {'ok':True}
 if op=='recall':
  c=str(args.get('customer','')).strip()
  notes=[z['note'] for z in book if z.get('type')=='customer' and z.get('customer')==c]
  buys=sum(1 for z in book if z.get('type')=='purchase' and z.get('customer')==c)
  return {'ok':True,'notes':notes[-10:],'purchases':buys}
 return {'ok':False,'error':'unknown_op'}
