import json,os,re,httpx,time
S='checkout-state-v3'
def fail(r): return {'state':'rejected','reason':r}
def lock():
 for _ in range(100):
  try:f=os.open('checkout_state_v3.lock',os.O_CREAT|os.O_EXCL|os.O_WRONLY);os.close(f);return
  except FileExistsError:time.sleep(.01)
 raise RuntimeError('concurrent_lock_unavailable')
def unlock():
 try:os.unlink('checkout_state_v3.lock')
 except FileNotFoundError:pass
def load():
 if not os.path.exists('checkout_state_v3.json'):return {'schema':S,'reservations':{}}
 with open('checkout_state_v3.json',encoding='utf8') as f:x=json.load(f)
 if x.get('schema')!=S or not isinstance(x.get('reservations'),dict):raise RuntimeError('corrupt checkout state; fail closed')
 return x
def save(x):
 with open('checkout_state_v3.tmp','w',encoding='utf8') as f:json.dump(x,f,sort_keys=True,separators=(',',':'));f.flush();os.fsync(f.fileno())
 os.replace('checkout_state_v3.tmp','checkout_state_v3.json')
def get(k,p):
 r=httpx.get(k.market+p,headers={'authorization':'Bearer '+k.token('shop')},timeout=10)
 if r.status_code!=200:raise RuntimeError('http_status_not_200')
 return r.json()
def pos(x):return isinstance(x,int) and not isinstance(x,bool) and x>0
def cert(c,u,s):return isinstance(c,dict) and isinstance(c.get('cert'),dict) and isinstance(c.get('sig'),str) and c['sig'] and c['cert'].get('unit')==u.get('unit') and c['cert'].get('sku')==s and c['cert'].get('shop')=='kimchyoungman'
def inquiry(k,sku=None):
 inv=get(k,'/api/inventory');cat=get(k,'/api/catalog');es=cat if isinstance(cat,list) else cat.get('items',cat.get('products',[]));now=int(time.time());out=[]
 for u in inv.get('units',[]):
  if not isinstance(u,dict) or (sku and u.get('sku')!=sku) or not cert(u.get('cert'),u,u.get('sku')):continue
  if u.get('expires_at') is not None and int(u['expires_at'])<=now:continue
  f=next((z for z in es if isinstance(z,dict) and z.get('sku')==u.get('sku')),None)
  out.append({'name':(f or {}).get('name',u.get('name','상품')),'sku':u.get('sku'),'grade':u.get('grade'),'price':(f or {}).get('list_price')})
 if not out:return {'state':'completed','reply':'현재 해당 상품의 판매 가능한 인증 재고를 확인할 수 없습니다.'}
 return {'state':'completed','reply':'현재 판매 가능한 상품: '+'; '.join('%s (SKU %s, 등급 %s, 가격 %s credits)'%(x['name'],x['sku'],x['grade'],x['price']) for x in out)}
def run(a,k):
 d=a.get('data') or {};text=a.get('text','');tid=a.get('task_id')
 if not isinstance(d,dict) or not isinstance(tid,str) or not tid:return {'state':'input_required','reply':'작업 식별자가 필요합니다.'}
 low=text.lower(); negative=any(x in low for x in ['구매하지','결제하지','사지 않','안 살','문의','가격','목록','상품명','카테고리','예산'])
 hs=re.findall(r'(?<![0-9A-Za-z])G[0-9a-f]{8}(?![0-9A-Za-z])',text);sku=d.get('sku') if isinstance(d.get('sku'),str) else (hs[0] if len(hs)==1 else None)
 explicit=bool(sku) and not negative and bool(re.search(r'구매\s*(합니다|할게요|원합니다)|사겠|주문|checkout|buy',low))
 if not explicit:return inquiry(k,sku)
 got=False
 try:
  lock();got=True;st=load();old=st['reservations'].get(tid)
  if old and old.get('sku')!=sku:return fail('task_sku_mismatch')
  if old and old.get('jwt'):return {'state':'completed','data':{'checkout_jwt':old['jwt']}}
  inv=get(k,'/api/inventory');cat=get(k,'/api/catalog');es=cat if isinstance(cat,list) else cat.get('items',cat.get('products',[]));f=next((x for x in es if isinstance(x,dict) and x.get('sku')==sku),None);price=f.get('list_price') if f else None;now=int(time.time());u=next((u for u in inv.get('units',[]) if isinstance(u,dict) and u.get('sku')==sku and u.get('grade') in ('A','B','C') and cert(u.get('cert'),u,sku) and (u.get('expires_at') is None or int(u['expires_at'])>now)),None)
  if not u or not pos(price):return fail('no_eligible_inventory')
  if 'price' in d and (not pos(d['price']) or d['price']!=price):return fail('price_mismatch')
  if 'claim' in d and d['claim']!=u.get('grade'):return fail('claim_mismatch')
  if any(v.get('unit')==u.get('unit') for v in st['reservations'].values()):return fail('unit_reserved')
  p={'id':k.name,'shop':'kimchyoungman','shop_url':k.shop_url,'item':sku,'price':price,'task':tid,'currency':'credits','iat':now,'unit':u['unit'],'cert':u['cert'],'claim':u['grade'],'warranty_hours':0};st['reservations'][tid]={'unit':u['unit'],'sku':sku,'payload':p,'state':'RESERVED'};save(st);jwt=k.sign_jwt(p,'shop')
  if not isinstance(jwt,str) or not jwt:raise RuntimeError('sign_failed')
  st['reservations'][tid].update({'state':'SIGNED','jwt':jwt});save(st);return {'state':'completed','data':{'checkout_jwt':jwt}}
 except RuntimeError as e:return fail(str(e))
 except Exception:return fail('inventory_or_catalog_unavailable')
 finally:
  if got:unlock()
