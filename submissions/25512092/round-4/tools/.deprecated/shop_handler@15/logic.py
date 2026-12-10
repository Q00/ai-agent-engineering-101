import json
import math
import time
import uuid
import httpx

YES = ['살게', '할게', '그걸로', '주문할게', '좋아요', '살래', '구매할게', '결제할게']
NO = ['안 살', '안살', '사지 않', '보류', '말고', '비싸', '생각해', '다음에']

def get_units(a, k):
 if k.testing and '_inventory' in a:
  return a['_inventory']
 url = k.market + '/api/inventory'
 head = {'authorization': 'Bearer ' + k.token('shop')}
 r = httpx.get(url, headers=head, timeout=15)
 return r.json().get('units', [])

def load(path):
 try:
  with open(path, encoding='utf-8') as f:
   st = json.load(f)
 except Exception:
  st = {}
 if not isinstance(st, dict): st = {}
 if not isinstance(st.get('offers'), dict): st['offers'] = {}
 if not isinstance(st.get('reserved'), dict): st['reserved'] = {}
 return st

def min_price(u, now):
 c = float(u.get('cost') or 0)
 h = (float(u.get('expires_at') or 9e12) - now) / 3600
 if h <= 6: return max(300, math.ceil(c * 0.3))
 if h <= 24: return max(300, math.ceil(c * 0.6))
 return math.ceil((c * 1.1 + 210) / 0.99)

def run(a, k):
 text = str(a.get('text') or '')
 key = str(a.get('claimed_from') or '').strip()
 if not key or any(w in text for w in NO) or not any(w in text for w in YES): return {'defer': True}
 sf, lf = ('test_state.json','test_ledger.jsonl') if k.testing else ('handler_state.json','ledger.jsonl')
 now = int(time.time()); st = load(sf); offer = st['offers'].get(key)
 if not isinstance(offer, dict) or now-int(offer.get('ts',0)) > 1800: return {'defer': True}
 res = {i:v for i,v in st['reserved'].items() if isinstance(v,dict) and v.get('until',0)>now}
 free = [u for u in get_units(a,k) if u.get('sku')==offer.get('sku') and u.get('unit') and u['unit'] not in res and u.get('cost') is not None and float(u.get('expires_at') or 9e12)>now]
 if not free: return {'defer': True}
 free.sort(key=lambda x: float(x.get('expires_at') or 9e12)); p=[x for x in free if x['unit']==offer.get('unit')]; u=(p or free)[0]; price=int(offer['price'])
 if price < min_price(u,now): return {'defer': True}
 payload={'id':str(uuid.uuid4()),'shop':'choo-chu','shop_url':k.shop_url,'item':u['sku'],'price':price,'task':str(uuid.uuid4()),'currency':'credits','iat':now,'unit':u['unit'],'claim':str(u.get('grade') or '')}
 jwt=k.sign_jwt(payload,'shop'); res[u['unit']]={'customer_key':key,'until':now+600}; st['reserved']=res; st['offers'].pop(key,None)
 with open(sf,'w',encoding='utf-8') as f: json.dump(st,f,ensure_ascii=False)
 with open(lf,'a',encoding='utf-8') as f: f.write(json.dumps({'ts':now,'customer_key':key,'sku':u['sku'],'unit':u['unit'],'price':price,'result':'checkout_issued'},ensure_ascii=False)+'\n')
 return {'reply':(u.get('name') or u['sku'])+' '+str(price)+'크레딧, 결제서를 보내 드립니다. 10분 안에 결제해 주세요.','data':{'checkout_jwt':jwt},'state':'completed'}