from datetime import datetime, timezone, timedelta

KST=timezone(timedelta(hours=9))
SYNONYMS={'종합비타민':{'종합비타민','멀티비타민','영양제','비타민'},'영양제':{'영양제','종합비타민','멀티비타민','비타민','건강보조'},'차':{'차','티','티백','tea'},'티백':{'티백','차','티','tea'}}
STOP={'구매','주세요','있나요','찾아요','하나','상품','제품','용','일반','냉장','냉동'}
def _norm(v): return ''.join(str(v or '').lower().replace(' ','').replace('-','').replace('_','').split())
def _text(v):
 if isinstance(v,dict): return ' '.join(_text(x) for x in v.values())
 if isinstance(v,list): return ' '.join(_text(x) for x in v)
 return str(v or '')
def _units(p):
 if isinstance(p,list): return [x for x in p if isinstance(x,dict)]
 if not isinstance(p,dict): return []
 for k in ('items','inventory','units','stock','data'):
  x=p.get(k)
  if isinstance(x,list): return [y for y in x if isinstance(y,dict)]
  if isinstance(x,dict):
   y=_units(x)
   if y:return y
 return []
def _get(d,*ks):
 for k in ks:
  if d.get(k) is not None:return d[k]
 return None
def _expiry(d):
 raw=_get(d,'until','expires_at','expiry','expires','cert_until','certified_until','use_by')
 if raw is None or raw=='':return None
 try:
  if isinstance(raw,(int,float)) and not isinstance(raw,bool):
   return datetime.fromtimestamp(float(raw),tz=timezone.utc)
  dt=datetime.fromisoformat(str(raw).replace('Z','+00:00'))
  return (dt if dt.tzinfo else dt.replace(tzinfo=timezone.utc)).astimezone(timezone.utc)
 except Exception:return None
def _expiry_label(d,now):
 dt=_expiry(d)
 if not dt:return '기한 정보 없음',None
 h=max(0,int((dt-now).total_seconds()//3600))
 return f'{h}시간 (~{dt.astimezone(KST).strftime("%Y-%m-%d %H시")})',h
def _name(d):return str(_get(d,'name','title','product_name','label','sku') or '이름 미상')
def _size(d):return str(_get(d,'size','unit','package','spec','volume','weight') or '')
def _grade(d):return str(_get(d,'grade','quality_grade','cert_grade') or '')
def _sku(d):return str(_get(d,'sku','product_sku','id','unit_id') or '')
def _row(d,now):
 e,h=_expiry_label(d,now)
 return {'sku':_sku(d),'unit_id':str(_get(d,'unit_id','physical_id','id') or ''),'name':_name(d),'size':_size(d),'grade':_grade(d),'price':_get(d,'price','sale_price','selling_price','current_price'),'expiry':e,'hours_left':h}
def _match(d,r,now):
 hay=_norm(_text(d))
 for raw in str(r.get('query','')).replace(',',' ').split():
  token=_norm(raw)
  if not token or token in STOP:continue
  if not any(_norm(a) in hay for a in SYNONYMS.get(raw,{raw})):return False
 if r.get('size') and _norm(r['size']) not in hay:return False
 if r.get('grade_in') and _grade(d).upper() not in {str(x).upper() for x in r['grade_in']}:return False
 if r.get('min_hours_left') is not None:
  _,h=_expiry_label(d,now)
  if h is None or h<int(r['min_hours_left']):return False
 return True
def _summary(us,now):
 g={}
 for d in us:
  r=_row(d,now);k=(r['sku'],r['name'],r['size'],r['grade']);g[k]=g.get(k,0)+1
 return '; '.join(' / '.join(x for x in (n,s,gr,'SKU '+sku if sku else '') if x)+f' ×{q}' for (sku,n,s,gr),q in g.items()) or '현재 보유 재고가 없습니다.'
def run(args,kit):
 import httpx
 args=args or {}
 with httpx.Client(timeout=15) as c:
  res=c.get(kit.market.rstrip('/')+'/api/inventory',headers={'authorization':'Bearer '+kit.token('shop')})
  res.raise_for_status();units=_units(res.json())
 now=datetime.now(timezone.utc);overall=_summary(units,now)
 reqs=args.get('items')
 if reqs is None:reqs=[{'query':args['query']}] if args.get('query') else []
 if not reqs:return {'ok':True,'summary':overall,'items':[_row(x,now) for x in units],'count':len(units)}
 out=[];missed=False
 for r in reqs:
  found=[_row(x,now) for x in units if _match(x,r,now)];want=max(1,int(r.get('quantity',1)))
  status='available' if len(found)>=want else ('partial' if found else 'not_matched')
  missed|=not bool(found);out.append({'query':r.get('query',''),'requested_quantity':want,'available_quantity':len(found),'items':found[:want],'status':status})
 summary=' | '.join(f"{x['query']}: {x['available_quantity']}개" for x in out)
 if missed:summary+=' | 미매칭 품목이 있어 전체 보유 재고: '+overall
 return {'ok':True,'summary':summary,'items':out,'inventory_summary':overall if missed else None}
