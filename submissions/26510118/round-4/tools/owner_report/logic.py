import json,os,time,datetime
import httpx
P='data/report.json'
def load(p,default):
 try:
  with open(p,encoding='utf-8') as f:return json.load(f)
 except (OSError,ValueError,TypeError):return default
def lines(p):
 out=[]
 try:
  with open(p,encoding='utf-8') as f:
   for s in f:
    try:
     x=json.loads(s)
     if isinstance(x,dict):out.append(x)
    except ValueError:pass
 except OSError:pass
 return out
def today(x,now):
 try:
  z=datetime.timezone(datetime.timedelta(hours=9))
  return isinstance(x,(int,float)) and not isinstance(x,bool) and 0<x<=now and datetime.datetime.fromtimestamp(x,z).date()==datetime.datetime.fromtimestamp(now,z).date()
 except (ValueError,OverflowError,OSError):return False
def build(now,table,demand,customers,checkouts,supply,proposals,journal,orders,inventory,orders_present):
 notes=[];cash=None;source='unavailable'
 if isinstance(inventory,dict) and type(inventory.get('balance')) is int and inventory['balance']>=0:cash=inventory['balance'];source='market_inventory'
 else:
  for r in reversed(journal):
   if r.get('kind')!='snapshot':continue
   f=r.get('facts') if isinstance(r.get('facts'),dict) else {}
   v=f.get('balance',f.get('cash'))
   if type(v) is int and v>=0:cash=v;source='journal_snapshot';break
  notes.append('시장 잔고 조회 실패 또는 잔고 없음')
 units=inventory.get('units') if isinstance(inventory,dict) else None
 if not isinstance(units,list) or any(not isinstance(u,dict) or not isinstance(u.get('sku'),str) or not isinstance(u.get('grade'),str) for u in units):units=None;notes.append('현재 재고 조회 불가')
 stock=[]
 for x in table.get('items',[]) if isinstance(table,dict) and isinstance(table.get('items'),list) else []:
  if not isinstance(x,dict):continue
  matches=[u for u in units if u.get('sku')==x.get('sku')] if units is not None else None
  grades={}
  if matches is not None:
   for u in matches:grades[u['grade']]=grades.get(u['grade'],0)+1
  stock.append({'sku':x.get('sku'),'name':x.get('catalog_name',x.get('name')),'target':x.get('target'),'count':len(matches) if matches is not None else None,'grades':grades if matches is not None else None,'status':x.get('status')})
 sales=[];seen=set()
 for x in customers:
  k=x.get('order')
  if k and k not in seen and today(x.get('at'),now):seen.add(k);sales.append(x)
 amounts=[x.get('price') for x in sales if type(x.get('price')) is int and x['price']>=0]
 if len(amounts)!=len(sales):notes.append('판매 금액 일부 불명')
 checks=[x for x in checkouts if today(x.get('at'),now)]
 costs=[x for x in supply if x.get('state')=='stocked' and today(x.get('at'),now)]
 storage=sum(x['total']-x['goods'] for x in costs if type(x.get('total')) is int and type(x.get('goods')) is int)
 if any(type(x.get('total')) is not int or type(x.get('goods')) is not int for x in costs):notes.append('입고 보관비 일부 불명')
 latest={}
 for x in proposals:
  if x.get('id'):latest[x['id']]=x
 pending=[x for x in latest.values() if x.get('status')=='pending']
 reviews=[x for x in journal if 'meta_review' in str(x.get('text','')) and ('review' in str(x.get('text','')) or '검토' in str(x.get('text','')))]
 last={'at':reviews[-1].get('at'),'summary':reviews[-1].get('text')} if reviews else None
 items=demand.get('items',[]) if isinstance(demand,dict) else []
 items=[x for x in items if isinstance(x,dict)] if isinstance(items,list) else []
 top=sorted(items,key=lambda x:x.get('asks',0) if type(x.get('asks')) in (int,float) else 0,reverse=True)[:5]
 report={'at':now,'cash':cash,'cash_source':source,'stock':stock,'stock_source':'market_inventory' if units is not None else 'unavailable','sales_today':{'count':len(sales),'total':sum(amounts) if len(amounts)==len(sales) else None},'checkouts_today':len(checks),'storage_today':storage if all(type(x.get('total')) is int and type(x.get('goods')) is int for x in costs) else None,'pending_requests':pending,'last_meta':last,'demand_top':top,'notes':' | '.join(notes) if notes else '정상. 수요표는 문의 기록이며 매입 근거로 단독 사용하지 않음.'}
 if orders_present:
  counts={}
  for x in orders:
   if today(x.get('at'),now):
    k=x.get('result') if isinstance(x.get('result'),str) else 'unknown';counts[k]=counts.get(k,0)+1
  report['orders_today']=counts
 return report
def run(args,kit):
 now=int(time.time());inv=None
 if not kit.testing:
  try:
   with httpx.Client(timeout=8,trust_env=False,follow_redirects=False) as c:
    r=c.get('https://market.ourolabs.ai/api/inventory',headers={'Authorization':'Bearer '+kit.token('shop'),'Accept':'application/json'})
    if r.status_code==200:inv=r.json()
  except (httpx.HTTPError,ValueError,TypeError):pass
 report=build(now,load('data/tables/stock.json',{}),load('data/tables/demand.json',{}),lines('data/customers.jsonl'),lines('data/checkouts.jsonl'),lines('data/supply.jsonl'),lines('data/meta/proposals.jsonl'),lines('data/journal.jsonl'),lines('data/orders.jsonl'),inv,os.path.isfile('data/orders.jsonl'))
 dry=bool(args.get('dry_run')) or kit.testing
 if not dry:
  os.makedirs('data',exist_ok=True)
  with open(P,'w',encoding='utf-8') as f:json.dump(report,f,ensure_ascii=False,indent=2);f.write('\n')
 return {'ok':True,'dry_run':dry,'report':report}
