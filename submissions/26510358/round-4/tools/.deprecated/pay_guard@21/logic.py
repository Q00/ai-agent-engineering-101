import datetime as dt, fcntl, json, os, re, time
from pathlib import Path
import httpx
KST=dt.timezone(dt.timedelta(hours=9))
HARD=472180

def run(a,k):
 def fail(error,**kw):return {'ok':False,'error':error,**kw}
 try:
  mode=a.get('mode','transfer'); test=k.testing; now=float(a.get('now',time.time())) if test else time.time(); base=Path('tmp/test') if test else Path('.')
  if a.get('role','shop')!='shop' or mode not in ('buy','confirm','transfer'):return fail('invalid_mode_or_role')
  def read(name):
   if test and name in a.get('files',{}):return a['files'][name]
   return json.loads((base/name).read_text(encoding='utf8'))
  def req(path,body=None,auth=False):
   if test:
    key='confirm' if body and 'tx_hash' in body else 'quote' if body else path
    return a['fixtures'][key]
   r=httpx.request('POST' if body is not None else 'GET',k.market.rstrip('/')+path,json=body,headers={'Authorization':'Bearer '+k.token('shop')} if auth else {},timeout=8)
   return r.status_code,r.json()
  def get(path,auth=False):
   s,b=req(path,auth=auth)
   if s!=200:raise ValueError('read failed '+path+' '+str(s))
   return b
  base.mkdir(parents=True,exist_ok=True)
  with os.fdopen(os.open(base/'pay_log.json',os.O_RDWR|os.O_CREAT,0o600),'r+',encoding='utf8') as f:
   fcntl.flock(f,fcntl.LOCK_EX); f.seek(0); raw=f.read(); logs=json.loads(raw) if raw else []
   def save():
    f.seek(0); f.write(json.dumps(logs,ensure_ascii=False));f.truncate();f.flush();os.fsync(f.fileno())
   def confirm(row):
    q=row['quote'];tx=row['tx_hash']
    try:s,b=req('/api/supply',{'quote':q,'tx_hash':tx},True)
    except Exception:return fail('confirm_uncertain',quote=q,tx_hash=tx)
    units=b.get('units') if isinstance(b,dict) else None
    if s not in (200,201) or not isinstance(units,list) or len(units)!=row['qty'] or not all(isinstance(u,dict) and u.get('unit') and u.get('sku')==row['sku'] for u in units):return fail('confirm_not_verified',quote=q,tx_hash=tx,status=s)
    compact=[{key:u[key] for key in ('unit','sku','grade','cost','expires_at') if key in u} for u in units]
    row.update(state='confirmed',units=compact);save()
    return {'ok':True,'quote':q,'tx_hash':tx,'credits':row['credits'],'units':compact}
   if mode=='confirm':
    row=next((x for x in reversed(logs) if x.get('quote') and x['quote']==a.get('quote')),None)
    if not row or not row.get('tx_hash'):return fail('no_recorded_transfer')
    if row['state']=='confirmed':return {'ok':True,'quote':row['quote'],'tx_hash':row['tx_hash'],'credits':row['credits'],'units':row['units']}
    return confirm(row)
   op=read('agent_limits.json');t=dt.datetime.strptime(op['set_at'],'%Y-%m-%d %H:%M').replace(tzinfo=KST).timestamp()
   if not -60<=now-t<=10800:return fail('stale_operating_limits')
   try:owner=read('owner_limits.json')
   except FileNotFoundError:owner={}
   inline=a.get('app_owner_limits') or {}
   def lim(key,default):return min(int(op[key]),int(owner.get(key,default)),int(inline.get(key,owner.get(key,default))))
   cap=min(HARD,lim('max_pay_per_call',20000));day=lim('max_pay_per_day',200000)
   spent=sum(int(x['credits']) for x in logs if 0<=now-float(x['ts'])<86400)
   if cap<=0 or spent>=day:return fail('operating_limit')
   c=get('/api/chain');wei=int(c['credit_wei']);fee=int(c['network_fee_credits']);bps=int(c['market_fee_bps'])
   if wei<=0 or fee<0 or not 0<=bps<=10000:return fail('invalid_chain')
   inv=get('/api/inventory',True); floor=max(1000000,int(owner.get('min_balance',1000000)),int(inline.get('min_balance',1000000)))
   q=None;qty=None;sku=None
   if mode=='buy':
    sku=a.get('sku');qty=a.get('qty');item=a.get('item');caps=a.get('price_caps')
    if not isinstance(sku,str) or not re.fullmatch(r'[\w.-]{1,120}',sku) or type(qty) is not int or not 1<=qty<=20 or not isinstance(item,str) or (caps is not None and not isinstance(caps,dict)):return fail('invalid_buy')
    if any(x.get('quote') and x.get('state') in ('pending','sent') for x in logs):return fail('prior_supply_unresolved')
    rows=read('harness_check.json')['restock']
    matches=[x for x in rows if x.get('sku')==sku or x.get('item')==sku]
    if not matches:matches=[x for x in rows if x.get('item')==item and (not x.get('sku') or x.get('sku')==sku)]
    product_name=''
    if not matches and item==sku:
     try:bench=read('benchmark.json')
     except (OSError,ValueError,KeyError):bench={}
     names=set()
     def collect(obj):
      if isinstance(obj,dict):
       if obj.get('sku')==sku:
        for key in ('name','product_name','title'):
         val=obj.get(key)
         if isinstance(val,str) and val.strip():names.add(val.strip())
       for val in obj.values():collect(val)
      elif isinstance(obj,list):
       for val in obj:collect(val)
     collect(bench)
     if len(names)==1:
      product_name=next(iter(names))
      matches=[x for x in rows if not x.get('sku') and isinstance(x.get('item'),str) and len(x['item'])>=2 and x['item'] in product_name]
    if len(matches)>1:
     if not all(x.get('sku')==sku or (x.get('item')==sku and not x.get('sku')) for x in matches):return fail('restock_verdict')
     if any('중지' in str(x.get('verdict','')) for x in matches):return fail('restock_verdict')
     if any('target_held' not in x or type(x['target_held']) is not int or x['target_held']<0 for x in matches):return fail('restock_verdict')
     merged=dict(min(matches,key=lambda x:x['target_held']))
     merged['target_held']=min(x['target_held'] for x in matches)
     for key,fn in (('held_now',max),('our_sold_24h',min),('ask_demand',min)):
      vals=[x.get(key,0) for x in matches]
      if any(type(v) is not int or v<0 for v in vals):return fail('restock_verdict')
      merged[key]=fn(vals)
     meds=[x.get('median_b') for x in matches]
     if any(type(v) not in (int,float) or not 0<v<1000000000 for v in meds):return fail('no_verified_grade_price')
     merged['median_b']=min(meds)
     merged['name']=' '.join(str(x.get('name','')) for x in matches)
     merged['category']=' '.join(str(x.get('category','')) for x in matches)
     merged['staple']=all(x.get('staple') is True for x in matches)
     matches=[merged]
    if len(matches)!=1:return fail('restock_verdict')
    verdict=matches[0];v=str(verdict.get('verdict',''))
    if caps is None:
     caps=verdict.get('price_caps')
     if caps is not None and not isinstance(caps,dict):return fail('no_verified_grade_price')
    if caps is None:
     med=verdict.get('median_b')
     if type(med) not in (int,float) or not 0<med<1000000000:return fail('no_verified_grade_price')
     caps={'A':int(med*0.98),'B':int(med*0.98),'C':int(med*0.8)}
    live=sum(u.get('sku')==sku for u in inv.get('units',[]));held=max(live,int(verdict.get('held_now',0)))
    if 'target_held' in verdict:
     target=verdict['target_held']
     if type(target) is not int or target<0:return fail('invalid_target_held')
     allowed=max(0,min(3,target-held))
     label=' '.join(str(verdict.get(key,'')) for key in ('item','name','category','sku'))+' '+item+' '+product_name
     shelf_stable_tofu='두부' in label and ('상온보관' in label or '상온 보관' in label) and '멸균' in label
     if verdict.get('staple') is not True and not shelf_stable_tofu and any(w in label for w in ('계란','달걀','채소','야채','생선','과일','김치','두부','우유','버섯','나물','부추','감귤','사과','배추','상추','오이','토마토','고등어','갈치')):
      sold=verdict.get('our_sold_24h',0); demand=verdict.get('ask_demand',0)
      if type(sold) is not int or sold<0:return fail('invalid_sales_count')
      if type(demand) is not int or not 0<=demand<=3:return fail('invalid_ask_demand')
      allowed=min(allowed,max(0,max(sold,demand)-held))
    elif v.startswith('매입:'):allowed=min(3,max(0,int(verdict['our_sold_24h'])-held))
    elif '이윤은 있지만 폐기 이력' in v and '중지' not in v:
     sold=verdict.get('our_sold_24h',0)
     if type(sold) is not int or sold<0:return fail('invalid_sales_count')
     allowed=min(3,max(0,sold-held))
    elif '시험 매입' in v and '중지' not in v:allowed=max(0,2-held)
    else:allowed=0
    if qty>allowed:return fail('restock_verdict')
    end=owner.get('round_end_estimate');remaining=(dt.datetime.fromisoformat(end).replace(tzinfo=KST).timestamp()-now) if end else None
    if remaining is not None and remaining<=43200:return fail('final_12h_buy_disabled')
    s,b=req('/api/supply',{'sku':sku,'qty':qty},True)
    if s!=402 or not isinstance(b,dict):return fail('quote_unavailable',status=s)
    q=b.get('quote');n=b.get('total');p=b.get('pay') or {};to=p.get('to','');data=p.get('data','');us=b.get('units');goods=b.get('goods');storage=b.get('storage')
    if not isinstance(q,str) or not q or type(n) is not int or type(goods) is not int or type(storage) is not int or goods<=0 or storage<0 or n!=goods+storage or int(p.get('wei',-1))!=n*wei or not isinstance(us,list) or len(us)!=qty:return fail('invalid_quote')
    if any(x.get('quote')==q for x in logs):return fail('duplicate_quote')
    if any(not isinstance(u,dict) or u.get('sku',sku)!=sku or u.get('grade') not in ('A','B','C') or type(u.get('cost')) is not int or not 0<u['cost']<=50000 for u in us):return fail('unverified_or_high_ticket_units')
    if remaining is not None and remaining<=172800 and any(u['cost']>20000 for u in us):return fail('final_48h_cost_limit')
    if sum(u['cost'] for u in us)!=goods:return fail('quote_cost_mismatch')
    net=0
    for u in us:
     price=caps.get(u['grade']);med=verdict.get('median_b')
     if type(price) is not int or price<=0:return fail('no_verified_grade_price')
     if u['grade']=='B' and type(med) in (int,float):price=min(price,int(med*0.98))
     receive=price-price*bps//10000-210
     if receive<u['cost']:return fail('below_unit_floor',margin={'expected_net':int(receive),'goods_cost':int(u['cost']),'storage':int(storage),'network_fee':int(fee),'shortfall':int(u['cost']-receive),'grades':[u['grade']]})
     net+=receive
    lot_required=goods+storage+fee
    if net<lot_required:return fail('lot_margin',margin={'expected_net':int(net),'goods_cost':int(goods),'storage':int(storage),'network_fee':int(fee),'shortfall':int(lot_required-net),'grades':[unit['grade'] for unit in us]})
   else:n=a.get('credits');to=a.get('to','');data=a.get('data_hex','0x')
   if type(n) is not int or n<=0 or not isinstance(to,str) or not re.fullmatch(r'0x[0-9a-fA-F]{40}',to) or not isinstance(data,str) or not re.fullmatch(r'0x(?:[0-9a-fA-F]{2})*',data):return fail('invalid_payment')
   if n>cap:return fail('call_limit')
   if spent+n>day:return fail('daily_limit')
   if int(inv['balance'])-n-fee<floor:return fail('balance_floor')
   if any(x['to'].lower()==to.lower() and x['data_hex'].lower()==data.lower() and (x['state']=='pending' or (mode=='transfer' and x['credits']==n and now-x['ts']<86400)) for x in logs):return fail('duplicate_transfer')
   row={'ts':now,'credits':n,'to':to,'data_hex':data,'state':'pending'}
   if q:row.update(quote=q,sku=sku,qty=qty)
   logs.append(row);save()
   try:tx=k.pay(to,n*wei,data,role='shop')
   except Exception:return fail('payment_uncertain',quote=q)
   row.update(state='sent',tx_hash=tx);save()
   if q:return confirm(row)
   return {'ok':True,'tx_hash':tx,'credits':n,'credit_wei':wei,'network_fee_credits':fee,'market_fee_bps':bps}
 except Exception as e:return fail(str(e)[:140])