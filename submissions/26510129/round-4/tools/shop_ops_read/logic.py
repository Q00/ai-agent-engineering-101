import httpx,json,datetime

def ts(x):
 try: return float(x)
 except (TypeError,ValueError):
  try: return datetime.datetime.fromisoformat(x.replace('Z','+00:00')).timestamp()
  except (TypeError,ValueError,AttributeError): return None

def run(args,kit):
 h={'authorization':'Bearer '+kit.token('shop')}
 with httpx.Client(timeout=15) as c:
  def get(p):
   r=c.get(kit.market+p,headers=h); r.raise_for_status(); return r.json()
  rest=get('/api/restock'); inv=get('/api/inventory')
 now=ts(rest.get('now')); op=ts(rest.get('opens_at')); cl=ts(rest.get('closes_at'))
 def left(x): return max(0,int(x-now)) if x is not None and now is not None else None
 opened=bool(rest.get('open',rest.get('is_open',False))); oi=0 if opened else left(op)
 units=inv.get('units',[]) or []; rows=[]
 for u in units:
  ex=ts(u.get('expires_at')); hours=round((ex-now)/3600,2) if ex is not None and now is not None else None
  rows.append({'sku':u.get('sku'),'grade':u.get('grade'),'hours_left':hours,'cost':u.get('cost')})
 out={'restock':{'market_now':now,'open':opened,'opens_at':op,'opens_in_seconds':oi,'closes_at':cl,'closes_in_seconds':left(cl),'sleep_seconds':max(30,oi-90) if oi is not None else None},'balance':inv.get('balance'),'stock_units':len(units),'stock_value_at_cost':sum(int(u.get('cost',0) or 0) for u in units),'stock':rows}
 while len(json.dumps(out,ensure_ascii=False,separators=(',',':')))>=2000 and out['stock']: out['stock'].pop()
 if len(out['stock'])<len(units): out['stock_truncated']=True
 return out
