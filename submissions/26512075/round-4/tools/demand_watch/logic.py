import json,os,time,fcntl,httpx
PATH='demand_watch.json'
def available(inv,sku,now):
 if not isinstance(inv,dict) or not isinstance(inv.get('units'),list): raise ValueError('inventory invalid')
 count=0; seen=set()
 for u in inv['units']:
  if not isinstance(u,dict) or u.get('sku')!=sku: continue
  uid=u.get('unit'); exp=u.get('expires_at')
  if not isinstance(uid,str) or not uid or uid in seen or u.get('status','available')!='available': continue
  if u.get('kind')=='food' and exp is None: continue
  if exp is not None and (type(exp) not in (int,float) or exp<=now): continue
  seen.add(uid); count+=1
 return count
def update(records,a,inv,now):
 cid=a.get('conversation_id'); sku=a.get('sku'); qty=a.get('qty'); price=a.get('desired_price')
 if not isinstance(cid,str) or not cid or not isinstance(sku,str) or not sku or type(qty)!=int or qty<1 or (price is not None and (type(price)!=int or price<0)): return {'error':'invalid_request'}
 try: count=available(inv,sku,now)
 except Exception: return {'error':'inventory_unavailable','recorded':False}
 if count>0: return {'recorded':False,'reason':'sufficient_stock' if count>=qty else 'insufficient_quantity_not_sold_out','available':count}
 key=cid+'\x00'+sku
 if key in records:
  r=records[key]
  if price is not None: r['desired_price']=price
  return {'recorded':False,'updated':price is not None,'available':count,'record':r,'reason':'duplicate_conversation_sku'}
 records[key]={'conversation_id':cid,'sku':sku,'qty':qty,'desired_price':price,'first_seen':now}
 return {'recorded':True,'available':count,'record':records[key]}
def report(records,scan):
 groups={}
 for r in records.values():
  key=(r['sku'],r['qty']); g=groups.setdefault(key,{'sku':key[0],'qty':key[1],'inquiries':0,'desired_prices':[],'samples':[]})
  g['inquiries']+=1
  if r.get('desired_price') is not None: g['desired_prices'].append(r['desired_price'])
 if isinstance(scan,dict):
  if isinstance(scan.get('result'),dict): scan=scan['result']
  for item in scan.get('top',[]):
   if not isinstance(item,dict): continue
   for x in item.get('examples',[]):
    key=(item.get('sku'),x.get('qty'))
    if key in groups and type(x.get('price'))==int and x['price']>0 and type(x.get('seq'))==int:
     if all(y['seq']!=x['seq'] for y in groups[key]['samples']): groups[key]['samples'].append({'price':x['price'],'seq':x['seq'],'ts':x.get('ts')})
 out=[]
 for g in groups.values():
  g['sample_count']=len(g['samples']); g['reference_status']='표본 있음; 거래 조건·유효성 확인 필요' if g['sample_count'] else '기준가 미확인'; out.append(g)
 out.sort(key=lambda x:(-x['inquiries'],x['sku'],x['qty']))
 return {'candidates':out,'sample_scope':'전달된 trade_scan 사례만; 전체 체결 수 아님','scan_not_independently_verified':True}
def run(a,kit):
 mode=a.get('mode')
 if mode not in ('record','report'): return {'error':'invalid_mode'}
 inv=None
 if mode=='record':
  if kit.testing: return {'error':'live_record_disabled_in_test','recorded':False}
  try:
   with httpx.Client(timeout=20) as c:
    r=c.get(kit.market.rstrip('/')+'/api/inventory',headers={'Authorization':'Bearer '+kit.token('shop')}); r.raise_for_status(); inv=r.json()
  except Exception: return {'error':'inventory_unavailable','recorded':False}
 with open('demand_watch.lock','a+') as lock:
  fcntl.flock(lock,fcntl.LOCK_EX)
  if os.path.exists(PATH):
   with open(PATH,encoding='utf-8') as f: records=json.load(f)
  else: records={}
  if not isinstance(records,dict): return {'error':'local_data_invalid'}
  if mode=='report': return report(records,a.get('trade_scan_result'))
  result=update(records,a,inv,time.time())
  if result.get('recorded') or result.get('updated'):
   with open(PATH,'w',encoding='utf-8') as f: json.dump(records,f,ensure_ascii=False)
  return result