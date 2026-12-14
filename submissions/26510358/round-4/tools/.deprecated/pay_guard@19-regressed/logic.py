import datetime as dt,fcntl,json,os,re,time
from pathlib import Path
import httpx
KST=dt.timezone(dt.timedelta(hours=9)); HARD=472180

def run(a,k):
 def bad(e,**x): return {'ok':False,'error':e,**x}
 try:
  mode=a.get('mode','transfer'); now=float(a.get('now',time.time())); base=Path('tmp/test') if k.testing else Path('.')
  if a.get('role','shop')!='shop' or mode not in ('buy','confirm','transfer'): return bad('invalid_mode_or_role')
  def rd(n):
   if k.testing and n in a.get('files',{}): return a['files'][n]
   return json.loads((base/n).read_text())
  def rq(path,body=None,auth=False):
   if k.testing: return a['fixtures']['confirm' if body and 'tx_hash' in body else 'quote' if body else path]
   r=httpx.request('POST' if body is not None else 'GET',k.market.rstrip('/')+path,json=body,headers={'Authorization':'Bearer '+k.token('shop')} if auth else {},timeout=8); return r.status_code,r.json()
  def get(p,auth=False):
   s,b=rq(p,auth=auth)
   if s!=200: raise ValueError('read failed '+p)
   return b
  base.mkdir(parents=True,exist_ok=True)
  with os.fdopen(os.open(base/'pay_log.json',os.O_RDWR|os.O_CREAT,0o600),'r+',encoding='utf8') as f:
   fcntl.flock(f,fcntl.LOCK_EX); f.seek(0); raw=f.read(); logs=json.loads(raw) if raw else []
   def save(): f.seek(0);f.write(json.dumps(logs,ensure_ascii=False));f.truncate();f.flush();os.fsync(f.fileno())
   def finish(row):
    s,b=rq('/api/supply',{'quote':row['quote'],'tx_hash':row['tx_hash']},True); us=b.get('units') if isinstance(b,dict) else None
    if s not in (200,201) or not isinstance(us,list) or len(us)!=row['qty'] or not all(isinstance(x,dict) and x.get('unit') and x.get('sku')==row['sku'] for x in us): return bad('confirm_not_verified',quote=row['quote'],tx_hash=row['tx_hash'],status=s)
    row['state']='confirmed';row['units']=[{z:x[z] for z in ('unit','sku','grade','cost','expires_at') if z in x} for x in us];save();return {'ok':True,'quote':row['quote'],'tx_hash':row['tx_hash'],'credits':row['credits'],'units':row['units']}
   if mode=='confirm':
    r=next((x for x in logs[::-1] if x.get('quote')==a.get('quote')),None)
    if not r or not r.get('tx_hash'): return bad('no_recorded_transfer')
    return finish(r) if r['state']!='confirmed' else {'ok':True,'quote':r['quote'],'tx_hash':r['tx_hash'],'credits':r['credits'],'units':r['units']}
   op=rd('agent_limits.json'); t=dt.datetime.strptime(op['set_at'],'%Y-%m-%d %H:%M').replace(tzinfo=KST).timestamp()
   if not -60<=now-t<=10800:return bad('stale_operating_limits')
   try: owner=rd('owner_limits.json')
   except: owner={}
   inline=a.get('app_owner_limits') or {}; lim=lambda n,d:min(int(op[n]),int(owner.get(n,d)),int(inline.get(n,owner.get(n,d))))
   cap=min(HARD,lim('max_pay_per_call',20000)); day=lim('max_pay_per_day',200000); spent=sum(int(x['credits']) for x in logs if 0<=now-float(x['ts'])<86400)
   if cap<=0 or spent>=day:return bad('operating_limit')
   c=get('/api/chain'); wei=int(c['credit_wei']); fee=int(c['network_fee_credits']); bps=int(c['market_fee_bps']); inv=get('/api/inventory',True); floor=max(1000000,int(owner.get('min_balance',1000000)),int(inline.get('min_balance',1000000)))
   q=sku=qty=None
   if mode=='buy':
    sku=a.get('sku');qty=a.get('qty');item=a.get('item'); caps=a.get('price_caps')
    if not isinstance(sku,str) or not re.fullmatch(r'[\w.-]{1,120}',sku) or type(qty)is not int or not 1<=qty<=20 or not isinstance(item,str) or caps is not None and not isinstance(caps,dict):return bad('invalid_buy')
    if any(x.get('quote') and x.get('state') in ('pending','sent') for x in logs):return bad('prior_supply_unresolved')
    rows=rd('harness_check.json').get('restock',[]); ms=[x for x in rows if x.get('sku')==sku or x.get('item')==sku]
    if not ms:ms=[x for x in rows if x.get('item')==item and (not x.get('sku') or x.get('sku')==sku)]
    if len(ms)!=1:return bad('restock_verdict')
    v=ms[0]; caps=caps or v.get('price_caps'); med=v.get('median_b')
    if caps is None:
     if type(med)not in(int,float) or med<=0:return bad('no_verified_grade_price')
     caps={'A':int(med*.98),'B':int(med*.98),'C':int(med*.8)}
    held=max(sum(x.get('sku')==sku for x in inv.get('units',[])),int(v.get('held_now',0))); allowed=max(0,min(3,int(v.get('target_held',0))-held))
    if v.get('staple') is not True: allowed=min(allowed,max(0,max(int(v.get('our_sold_24h',0)),int(v.get('ask_demand',0))-held)))
    if qty>allowed:return bad('restock_verdict')
    s,b=rq('/api/supply',{'sku':sku,'qty':qty},True)
    if s!=402 or not isinstance(b,dict):return bad('quote_unavailable',status=s)
    q=b.get('quote'); total=b.get('total'); pay=b.get('pay') or {}; to=pay.get('to',''); data=pay.get('data',''); us=b.get('units'); goods=b.get('goods'); storage=b.get('storage')
    if not isinstance(q,str) or type(total)is not int or type(goods)is not int or type(storage)is not int or total!=goods+storage or int(pay.get('wei',-1))!=total*wei or not isinstance(us,list) or len(us)!=qty:return bad('invalid_quote')
    if sum(x.get('cost',0) for x in us)!=goods:return bad('quote_cost_mismatch')
    ev={'quote':q,'sku':sku,'qty':qty,'goods':goods,'storage':storage,'total':total,'fee':fee,'market_fee_bps':bps,'units':[{'grade':x.get('grade'),'cost':x.get('cost')} for x in us],'unit_prices':[],'unit_receive':[],'required':total+fee}
    net=0
    for x in us:
     price=caps.get(x.get('grade')); 
     if type(price)is not int or price<=0:return bad('no_verified_grade_price',margin_evidence=ev)
     receive=price-price*bps//10000-210;ev['unit_prices'].append(price);ev['unit_receive'].append(receive)
     if receive<x['cost']:ev['expected_receive']=net+receive;return bad('below_unit_floor',margin_evidence=ev)
     net+=receive
    ev['expected_receive']=net
    if net<total+fee:return bad('lot_margin',margin_evidence=ev)
   else: total=a.get('credits');to=a.get('to','');data=a.get('data_hex','0x')
   if type(total)is not int or total<=0 or not re.fullmatch(r'0x[0-9a-fA-F]{40}',to) or not re.fullmatch(r'0x(?:[0-9a-fA-F]{2})*',data):return bad('invalid_payment')
   if total>cap or spent+total>day:return bad('call_limit' if total>cap else 'daily_limit')
   if int(inv['balance'])-total-fee<floor:return bad('balance_floor')
   row={'ts':now,'credits':total,'to':to,'data_hex':data,'state':'pending'}
   if q:row.update(quote=q,sku=sku,qty=qty)
   logs.append(row);save()
   try:row.update(state='sent',tx_hash=k.pay(to,total*wei,data,role='shop'));save()
   except:return bad('payment_uncertain',quote=q)
   return finish(row) if q else {'ok':True,'tx_hash':row['tx_hash'],'credits':total,'credit_wei':wei,'network_fee_credits':fee,'market_fee_bps':bps}
 except Exception as e:return bad(str(e)[:140])
