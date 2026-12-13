import fcntl,hashlib,json,os,re,time
from pathlib import Path
import httpx
BASE='https://market.ourolabs.ai/api/'
LOG=Path('data/supply.jsonl')
C=('가구/침구>','생활가전>','음향/영상/카메라>','컴퓨터>','냉방/난방>')
def fail(s,**k):return dict(ok=False,error=s,**k)
def policy():return json.loads(Path('data/policy.json').read_text())
def log(f,**x):
 f.seek(0,2); f.write(json.dumps(dict(at=time.time(),**x))+'\n');f.flush();os.fsync(f.fileno())
def review(c,sku,cost,price,profit,seconds):
 r=c.post('http://127.0.0.1:9100/v1/chat/completions',timeout=min(75,seconds),json={'purpose':'buy_check','response_format':{'type':'json_object'},'messages':[{'role':'user','content':f'A등급 소량 가구·가전 시험 입고 {sku}, 원가 {cost}, 정가 {price}, 보수적 예상이익 {profit}원. 검토 후 JSON approve 불리언으로 답변.'}]});r.raise_for_status()
 return json.loads(r.json()['choices'][0]['message']['content'])['approve'] is True
def main(a,k,c,f):
 h={'Authorization':'Bearer '+k.token('shop')}
 def get(x):
  r=c.get(BASE+x,headers=h);r.raise_for_status();return r.json()
 def post(b):return c.post(BASE+'supply',headers=h,json=b)
 f.seek(0);rows=[json.loads(s) for s in f];last=rows[-1] if rows else {}
 op=a.get('op','status')
 def confirm(x):
  r=post(dict(quote=x['quote'],tx_hash=x['tx']))
  if r.status_code!=200:return fail('confirm_pending',status=r.status_code,tx=x['tx'])
  d=r.json();ids=[u['unit'] for u in d['units']]
  if set(ids)!=set(x['units']):return fail('confirm_mismatch',tx=x['tx'])
  log(f,state='stocked',sku=x['sku'],quote=x['quote'],tx=x['tx'],total=x['total'],units=ids)
  return dict(ok=True,sku=x['sku'],total=x['total'],units=ids,tx=x['tx'])
 if op=='resume':return confirm(last) if last.get('state')=='sent' else fail('no_saved_transfer')
 if op=='status':return dict(ok=True,restock=get('restock'),latest=last)
 if last.get('state') in ('sending','sent'):return fail('unresolved_transfer',latest=last)
 sku=a.get('sku','');qty=a.get('qty',1)
 if op!='buy' or not re.fullmatch(r'G[0-9a-f]{8}',sku) or type(qty)!=int or qty not in (1,2):return fail('invalid_args')
 p=policy();v=p['fixed'];adj=p['adjustable'];i=get('inventory');w=i['restock']
 if w['open'] is not True:return fail('closed',restock=w)
 if any(x['sku']==sku for x in i['surge']):return fail('surge')
 if any(x.get('window')==w['opens_at'] and x.get('sku')==sku for x in rows):return fail('already_quoted_this_window')
 if any(x.get('state')=='request' and x['at']+v['wholesale_gap_seconds']>time.time() for x in rows[-8:]):return fail('quote_gap')
 if sum(u['sku']==sku for u in i['units'])+qty>2:return fail('trial_stock_limit')
 chain=get('chain');start=time.monotonic();log(f,state='request',sku=sku,window=w['opens_at']);r=post(dict(sku=sku,qty=qty))
 if r.status_code!=402 or 'quote' not in r.json():return fail('no_quote',status=r.status_code)
 q=r.json();u=q['units'];total=q['total'];cost=q['goods'];pay=q['pay']
 if len(u)!=qty or any(x['sku']!=sku or x['kind']!='goods' or not x['category'].startswith(C) for x in u):return fail('out_of_scope')
 if any(x['grade']!=v['required_grade'] for x in u):return fail('non_a_next_window',restock=w)
 floor=adj['inquiry_min_retail' if a.get('inquiry') is True else 'display_min_retail']
 profit=min(x['list_price']*(100-v['fee_pct']-v['refund_risk_pct'])//100-v['fee_flat']-x['cost']-(x['cost']*v['holding_bp_per_hour']*v['clear_before_hours']+9999)//10000 for x in u)
 if any(x['list_price']<floor for x in u) or profit<=0:return fail('price_or_margin',profit=profit)
 if not 0<cost==sum(x['cost'] for x in u)<=total or total>1500000:return fail('invalid_total')
 def within(i):return i['balance']-total>=v['minimum_cash'] and sum(x['cost'] for x in i['units'])+cost<=adj['stock_cost_cap']
 if not within(i):return fail('budget')
 if pay['to'].lower()!=chain['market_address'].lower() or int(pay['wei'])!=total*int(chain['credit_wei']) or pay['data']!='0x'+hashlib.sha256(q['quote'].encode()).hexdigest():return fail('payment_mismatch')
 end=min(start+v['quote_valid_seconds'],time.monotonic()+q['expires_in'])
 if cost>=v['review_buy_cost']:
  left=min(end-time.monotonic(),w['closes_at']-time.time())-30
  if left<=0 or not review(c,sku,cost,u[0]['list_price'],profit,left):return fail('review_not_approved')
 j=get('inventory')
 if not within(j):return fail('budget_changed')
 if j['restock']['open'] is not True or j['restock']['closes_at']-time.time()<15 or end-time.monotonic()<20:return fail('too_late')
 x=dict(sku=sku,quote=q['quote'],total=total,units=[z['unit'] for z in u]);log(f,state='sending',**x)
 x['tx']=k.pay(pay['to'],int(pay['wei']),pay['data'],role='shop');log(f,state='sent',**x)
 return confirm(x)
def run(args,kit):
 try:
  with LOG.open('a+',encoding='utf8') as f,httpx.Client(timeout=7,trust_env=False) as c:
   fcntl.flock(f,fcntl.LOCK_EX|fcntl.LOCK_NB);return main(args,kit,c,f)
 except Exception as e:return fail(type(e).__name__)
