from datetime import datetime,timezone,timedelta
import json,math
KST=timezone(timedelta(hours=9))
SYNONYMS={'종합비타민':{'종합비타민','멀티비타민','영양제','비타민'},'영양제':{'영양제','종합비타민','멀티비타민','비타민','건강보조'},'차':{'차','티','티백','tea'},'티백':{'티백','차','티','tea'}}
STOP={'구매','주세요','있나요','찾아요','하나','상품','제품','용','일반','냉장','냉동','두툼한','신선한','맛있는','간편한','소량','1팩','한팩','1개','한개','구이용'}
DEFAULT={'urgent_hours':18,'a_margin_pct':18,'b_margin_pct':13,'c_margin_pct':8,'min_margin_pct':4,'c_urgent_cost_pct':70,'goods_a_list_pct':94,'goods_b_list_pct':83,'goods_c_list_pct':70}
def _norm(v):
 return ''.join(str(v or '').replace('×','x').replace('*','x').replace('X','x').lower().replace(' ','').replace('-','').replace('_','').split())
def _text(v):
 if isinstance(v,dict):return ' '.join(_text(x) for x in v.values())
 if isinstance(v,list):return ' '.join(_text(x) for x in v)
 return str(v or '')
def _get(d,*ks):
 for k in ks:
  if d.get(k) is not None:return d[k]
def _units(p):
 if isinstance(p,list):return [x for x in p if isinstance(x,dict)]
 if not isinstance(p,dict):return []
 for k in ('items','inventory','units','stock','data'):
  x=p.get(k)
  if isinstance(x,list):return [y for y in x if isinstance(y,dict)]
  if isinstance(x,dict):
   y=_units(x)
   if y:return y
 return []
def _load(name,default):
 try:
  with open(name,encoding='utf-8') as f:return json.load(f)
 except Exception:return default
def _held(v):
 out=set()
 if isinstance(v,dict):
  for k,x in v.items():
   if k in {'unit_id','physical_id','unit','units'}:
    if isinstance(x,list):out.update(str(y) for y in x)
    elif isinstance(x,(str,int)):out.add(str(x))
   out|=_held(x)
 elif isinstance(v,list):
  for x in v:out|=_held(x)
 return out
def _expiry(d):
 raw=_get(d,'until','expires_at','expiry','expires','cert_until','certified_until','use_by')
 try:
  if isinstance(raw,(int,float)) and not isinstance(raw,bool):return datetime.fromtimestamp(raw,timezone.utc)
  z=datetime.fromisoformat(str(raw).replace('Z','+00:00'));return (z if z.tzinfo else z.replace(tzinfo=timezone.utc)).astimezone(timezone.utc)
 except Exception:return None
def _info(d,now):
 dt=_expiry(d);h=None if not dt else max(0,int((dt-now).total_seconds()//3600))
 return ('기한 정보 없음' if not dt else f'{h}시간 (~{dt.astimezone(KST).strftime("%Y-%m-%d %H시")})',h)
def _sku(d):return str(_get(d,'sku','product_sku','id','unit_id') or '')
def _uid(d):return str(_get(d,'unit_id','physical_id','id') or '')
def _grade(d):return str(_get(d,'grade','quality_grade','cert_grade') or '').upper()
def _price(d,cost,policy,hours):
 be=math.ceil((cost+210)/.99);grade=_grade(d);kind=str(d.get('kind','food')).lower();lp=int(d.get('list_price') or 0)
 if kind=='goods' and lp>0:
  pct=policy.get('goods_'+grade.lower()+'_list_pct',{'A':94,'B':83,'C':70}.get(grade,70));return max(math.ceil(lp*pct/100),be+(50 if grade=='C' else 100))
 if grade=='C':
  if hours is not None and hours<=policy['urgent_hours']:return max(350,round(cost*policy['c_urgent_cost_pct']/100)+220)
  return max(be+30,math.ceil(be*(1+policy['c_margin_pct']/100)))
 margin=policy['a_margin_pct' if grade=='A' else 'b_margin_pct']
 if hours is not None and hours<=policy['urgent_hours']:margin=min(margin,policy['min_margin_pct'])
 answer=max(be+50,math.ceil(be*(1+margin/100)));return min(answer,lp) if lp>=be+10 else answer
def _row(d,now,cost,policy):
 expiry,hours=_info(d,now);price=_price(d,cost,policy,hours)
 return {'sku':_sku(d),'unit_id':_uid(d),'name':str(_get(d,'name','title','product_name','label','sku') or '이름 미상'),'size':str(_get(d,'size','unit','package','spec','volume','weight') or ''),'grade':_grade(d),'price':price,'selling_price':price,'expiry':expiry,'hours_left':hours}
def _base_match(d,r,now):
 if r.get('grade_in') and _grade(d) not in {str(x).upper() for x in r['grade_in']}:return False
 _,hours=_info(d,now);return r.get('min_hours_left') is None or (hours is not None and hours>=int(r['min_hours_left']))
def _tokens(r):return [x for x in str(r.get('query','')).replace(',',' ').split() if x not in STOP]
def _query_matches(d,r,now):
 if not _base_match(d,r,now):return False,0
 hay=_norm(_text(d));tokens=_tokens(r)
 if all(any(_norm(a) in hay for a in SYNONYMS.get(raw,{raw})) for raw in tokens):return True,len(tokens)
 core=[raw for raw in tokens if len(_norm(raw))>=2]
 score=sum(1 for raw in core if any(_norm(a) in hay for a in SYNONYMS.get(raw,{raw})))
 return False,score
def _summary(rows):
 groups={}
 for row in rows:
  key=(row['sku'],row['name'],row['size'],row['grade'],row['price']);groups[key]=groups.get(key,0)+1
 return '; '.join(' / '.join(x for x in (name,size,grade,'SKU '+sku if sku else '',f'{price}원') if x)+f' ×{quantity}' for (sku,name,size,grade,price),quantity in groups.items()) or '현재 보유 재고가 없습니다.'
def _find(units,rows,r,now):
 strict=[];partial=[]
 for unit,row in zip(units,rows):
  matched,score=_query_matches(unit,r,now)
  if matched:strict.append((unit,row,score))
  elif score:partial.append((unit,row,score))
 chosen=strict if strict else sorted(partial,key=lambda x:x[2],reverse=True)[:5]
 if r.get('size'):
  sized=[x for x in chosen if _norm(r['size']) in _norm(_text(x[0]))]
  if sized:chosen=sized
 return [x[1] for x in chosen]
def run(args,kit):
 import httpx
 args=args or {};policy=DEFAULT.copy();policy.update(_load('policy.json',{}));held=_held(_load('reserved_units.json',{}))
 with httpx.Client(timeout=15) as client:
  response=client.get(kit.market.rstrip('/')+'/api/inventory',headers={'authorization':'Bearer '+kit.token('shop')});response.raise_for_status();units=[d for d in _units(response.json()) if _uid(d) not in held]
 now=datetime.now(timezone.utc);costs={}
 for d in units:
  key=(_sku(d),_grade(d));costs[key]=max(costs.get(key,0),int(d.get('cost') or d.get('unit_cost') or 0))
 rows=[_row(d,now,costs[(_sku(d),_grade(d))],policy) for d in units];overall=_summary(rows)
 reqs=args.get('items');reqs=reqs if reqs is not None else ([{'query':args['query']}] if args.get('query') else [])
 if not reqs:return {'ok':True,'summary':overall,'items':rows,'count':len(rows)}
 out=[];missed=False
 for request in reqs:
  found=_find(units,rows,request,now);want=max(1,int(request.get('quantity',1)));status='available' if len(found)>=want else ('partial' if found else 'not_matched');missed|=not bool(found)
  out.append({'query':request.get('query',''),'requested_quantity':want,'available_quantity':len(found),'status':status,'items':found[:max(want,5)]})
 return {'ok':True,'summary':overall,'items':out,'count':len(rows),'matched':not missed}
