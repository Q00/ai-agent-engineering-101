import json,time,uuid,re,fcntl,datetime,math
from pathlib import Path
import httpx
WORDS={'계란':'계란 달걀 유정란','둥굴레차':'둥굴레차 둥글레차','보리차':'보리차','녹차':'녹차','차':'차 티백 허브차','두부':'두부','시금치':'시금치','취나물':'취나물','콩나물':'콩나물','채소':'채소 야채','부추':'부추','쌈채소':'쌈채소 쌈','총각김치':'총각김치 알타리김치','김치':'김치','우유':'우유','두유':'두유','요거트':'요거트 요구르트','고등어':'고등어','가자미':'가자미','생선':'생선','커피':'커피 원두 드립백','쌀':'쌀 백미','생수':'생수','빵':'빵 식빵 베이글','소주':'소주','스파게티':'스파게티 파스타','감귤':'감귤 귤','냉장고':'냉장고','건조기':'건조기','휴대폰':'휴대폰 스마트폰','TV':'TV 텔레비전','크리넥스':'크리넥스','휴지':'휴지 화장지'}
GROUPS=[('차','둥굴레차','보리차','녹차'),('채소','시금치','부추','쌈채소','콩나물','취나물'),('생선','고등어','가자미'),('김치','총각김치'),('휴지','크리넥스')]
WALLET='결제서는 Hermes Shop 지갑 0x593F…F00C로 서명했습니다(에이전트 카드 wallets.shop과 같음).'
FOOD='식품의 시장 인증서에는 등급이 없으며 식품 등급은 남은 소비기한을 따릅니다. 안내 등급은 현재 재고 기준입니다.'
SIZE=r'(\d+(?:\.\d+)?)\s*(kg|그램|킬로|㎏|g|L|ml|구|손)(?![A-Za-z0-9])'
G=r'(?<![a-z])([ABC])\s*(?:등급|급|(?=\s*(?:이상|제외|말고))|(?=[\s,.!?]|$))'
NEG=r'(?:찾는\s*(?:게|것이)\s*아니|찾지\s*않|필요\s*없|안\s*살|안\s*찾|사지\s*않|제외|빼\s*주|말고)'
def stamp(x):
 try:return float(x or 0)
 except (TypeError,ValueError):
  try:return datetime.datetime.fromisoformat(str(x).replace('Z','+00:00')).timestamp()
  except ValueError:return 0

def path(a,k,d,testing):
 p=Path(a.get(k,d))
 if testing and Path('tmp/test').resolve() not in p.resolve().parents:raise ValueError('invalid test path')
 if not testing and str(p)!=d:raise ValueError('invalid path')
 return p

def load(p,default):
 try:return json.loads(Path(p).read_text(encoding='utf8'))
 except (FileNotFoundError,ValueError):return default

def log(p,x):
 with p.open('a',encoding='utf8') as f:f.write(json.dumps(x,ensure_ascii=False,default=str)+'\n')

def api(kit,p,body=None):
 r=httpx.request('POST' if body is not None else 'GET',kit.market.rstrip('/')+p,headers={'Authorization':'Bearer '+kit.token('shop')},json=body,timeout=8);r.raise_for_status();return r.json()

def settled(x):
 return isinstance(x,dict) and (x.get('settled') is True or x.get('status')=='settled' or x.get('state')=='settled' or settled(x.get('result')) or settled(x.get('data')))

def sizes(s):
 out=set()
 for n,u in re.findall(SIZE,s,re.I):
  u=u.lower();v=float(n)
  if u in ('kg','킬로','㎏'):v*=1000;u='g'
  if u=='그램':u='g'
  if u=='l':v*=1000;u='ml'
  out.add((v,u))
 return out

def mentions(text):
 hits=[]
 for n,ws in WORDS.items():
  for w in ws.split():
   p=re.escape(w)
   if w=='차':p=r'(?<![가-힣])차(?=$|\s|[.,?!]|(?:가|를|는|도|하고|랑|와|나)(?![가-힣]))'
   if w=='쌈':p=r'쌈(?![장밥])'
   hits.extend((m.start(),m.end(),n) for m in re.finditer(p,text,re.I))
 out=[]
 for h in sorted(hits,key=lambda z:(z[0],z[0]-z[1])):
  if not out or h[0]>=out[-1][1]:out.append(h)
 return out

def product(n,x,related=False):
 found={h[2] for h in mentions(str(x.get('name') or ''))}
 return n in found or any(n in g and (related or n==g[0]) and found.intersection(g) for g in GROUPS)

def grade_rule(c,text):
 exact=set()
 for m in re.finditer(G,text,re.I):
  g=m[1].upper();after=text[m.end():].lstrip()
  if re.match(r'(?:이|가|은|는)?\s*(?:아니|아닌|제외|말고|빼)',after):c['grades'].discard(g)
  elif after.startswith('이상'):c['grades'].intersection_update('ABC'[:'ABC'.index(g)+1])
  else:exact.add(g)
 if exact:c['grades'].intersection_update(exact)

def parse(text,history,profile):
 hits=mentions(text);req={};ref=set();chunks=[]
 for i,(s,e,n) in enumerate(hits):
  end=hits[i+1][0] if i+1<len(hits) else len(text);tail=re.split(r'[,;!?\n]|\.(?!\d)',text[e:end],maxsplit=1)[0];chunks.append(tail)
  prefix=text[max(0,s-12):s];fmt=next((v for v in ('연두부','멸균두부','순두부') if text[max(0,e-len(v)):e]==v),None) if n=='두부' else None
  refusal=re.match(r'\s*(?:은|는|이|가|을|를|도)?\s*'+NEG,tail)
  if refusal and not fmt:
   ref.add(n);j=i-1
   while j>=0 and re.fullmatch(r'\s*(?:랑|이랑|하고|과|와|이나|나|및)\s*',chunks[j]):ref.add(hits[j][2]);j-=1
   continue
  c=req.setdefault(n,{'grades':set('ABC'),'sizes':set(),'qty':1,'storage':set(),'format':set(),'ban':set(),'small':False});relevant=tail[:90];c['sizes'].update(sizes(relevant));c['small']|=bool(re.search('소량|낱개',relevant+prefix))
  m=re.match(r'\s*(?:은|는|을|를)?\s*(\d+)\s*(?:개(?!입)|병|팩)(?!입)',tail)
  if m:c['qty']=max(1,min(20,int(m.group(1))))
  mode=set(re.findall('냉장|냉동|상온',relevant));before=re.search(r'(냉장|냉동|상온)\s*$',prefix)
  if before:mode.add(before[1])
  if len(mode)==1:c['storage'].update(mode)
  if n=='커피':c['format'].update(re.findall('드립백|원두',text[max(0,s-5):e]+relevant))
  if fmt:c['ban' if refusal else 'format'].add(fmt)
  grade_rule(c,relevant)
 if len(req)==1 and hits:grade_rule(next(iter(req.values())),text[:hits[0][0]])
 for row in history:
  if not isinstance(row,dict) or row.get('role') in ('assistant','agent','shop'):continue
  old=row.get('text') or '';hh=mentions(old)
  for i,(s,e,n) in enumerate(hh):
   end=hh[i+1][0] if i+1<len(hh) else len(old)
   if re.match(r'\s*(?:은|는|이|가|을|를|도)?\s*'+NEG,old[e:end]):
    ref.add(n);j=i-1
    while j>=0 and re.fullmatch(r'\s*(?:랑|이랑|하고|과|와|이나|나|및)\s*',old[hh[j][1]:hh[j+1][0]]):ref.add(hh[j][2]);j-=1
 pg=profile.get('refused_grades') or {};ref.update(n for n in profile.get('refused_items') or [] if isinstance(n,str))
 for n,c in req.items():
  if isinstance(pg,dict):c['grades'].difference_update(pg.get(n) or [])
 for n in ref:req.pop(n,None)
 no=bool(re.search(r'(?:결제서|주문서|checkout).{0,35}(?:보내지|발급하지|주지|만들지|발행하지)\s*(?:말|마)',text,re.I) or re.search(r'(?:확인|동의|선택).{0,18}(?:전|까지).{0,35}(?:결제서|주문서).{0,15}(?:금지|말|마|없)',text))
 return req,ref,no

def eligible(u,now):
 ex=stamp(u.get('expires_at'));return bool(u.get('unit') and u.get('cert') and not u.get('sold') and not u.get('sold_at') and not u.get('held') and str(u.get('status','')).lower() not in ('sold','settled','expired','held') and (not ex or ex>now+180))

def match(text,req,items,units,a,kit):
 live={(u.get('sku'),u.get('grade')) for u in units if eligible(u,time.time())};choices={}
 for x in items:
  if (x.get('sku'),x.get('grade')) in live and type(x.get('price')) is int and x['price']>0:
   key=f"{x['sku']}:{x['grade']}";choices[key]={'value':key,'description':f"{x.get('name')}, {x['grade']}, {x['price']}"}
 questions=[{'type':'choice','name':n,'instructions':f'{n}에 대응하는 정확한 상품을 고르세요. 거절 상품·등급·포장 조건을 지키세요. 다른 품목은 고르지 마세요.','choices':list(choices.values())+[{'value':'none','description':'we do not have it'}]} for n in (list(req) or ['sku'])][:20]
 try:
  if kit.testing:d=a.get('decision_fixture',{})
  else:
   z=httpx.post('http://127.0.0.1:18790/v1/decisions',json={'input':text,'questions':questions},timeout=10);z.raise_for_status();d=z.json()
  out={}
  for q,b in zip(questions,d.get('answers') or []):
   c=b.get('choice');p=b.get('probability',b.get('confidence',0))
   if isinstance(c,dict):p=c.get('probability',c.get('confidence',p));c=c.get('value')
   if isinstance(b.get('probabilities'),dict):p=b['probabilities'].get(c,p)
   if c in choices and float(p)>=.6:out[q['name']]=c
  return out
 except Exception:return {}

def fits(x,u,c):
 name=str(x.get('name') or u.get('name') or '');details=name+' '+str(u.get('storage') or x.get('storage') or '')
 return (u.get('grade') in c['grades'] and (not c['sizes'] or bool(c['sizes']&sizes(details))) and (not c['storage'] or any(v in details for v in c['storage'])) and (not c['format'] or any(v in name for v in c['format'])) and not any(v in name for v in c['ban']) and (not c['small'] or bool(re.search(r'낱개|소량|\b1\s*(?:개|병|팩)(?!입)|\b(?:[1-4]\d\d|[1-9]\d)\s*g\b',name,re.I))))

def price_floor(x,u):
 c=u.get('cost');p=x.get('floor_price',x.get('floor'))
 if type(c) in (int,float) and c>0:return max(math.ceil((c+210)*100/99)+math.ceil(c*.005),p if type(p) is int else 0)
 return p if type(p) is int and p>0 else None

def decide(req,ref,choices,items,fresh,holds,now,regular,opens,reservations):
 live=[u for u in fresh if eligible(u,now)];by={(x.get('sku'),x.get('grade')):x for x in items if type(x.get('price')) is int and x['price']>0 and x.get('name')};pool=[]
 day=time.strftime('%Y-%m-%d',time.gmtime(now+32400))
 for u in live:
  x=by.get((u.get('sku'),u.get('grade')));uid=u['unit']
  if not x or uid in holds or any(product(n,x) for n in ref):continue
  if 'units' in x and (not isinstance(x['units'],list) or uid not in x['units']):continue
  floor=price_floor(x,u);p=x['price']
  if floor is None:continue
  if p<floor and not any(r.get('unit')==uid and r.get('sku')==u.get('sku') and r.get('grade')==u.get('grade') and r.get('active') is True and r.get('day')==day and r.get('price')==p and type(r.get('loss')) is int and r['loss']>=floor-p for r in reservations if isinstance(r,dict)):continue
  y=dict(x);y['regular_discount']=False
  if regular and p>floor:y['price']=max(floor,p*95//100);y['regular_discount']=y['price']<p
  pool.append((y,u))
 pool.sort(key=lambda p:(stamp(p[1].get('expires_at')) or float('inf'),stamp(p[1].get('supplied_at'))));rows=[];used=set();missing=[]
 for n,c in req.items():
  same=[(x,u) for x,u in pool if product(n,x) and u['unit'] not in used];good=[(x,u) for x,u in same if fits(x,u,c)];key=choices.get(n);good.sort(key=lambda p:(not (0<stamp(p[1].get('expires_at'))-now<=43200),f"{p[0]['sku']}:{p[0]['grade']}"!=key));got=good[:c['qty']]
  if got:
   for x,u in got:used.add(u['unit']);rows.append((n,x,u))
   if len(got)<c['qty']:missing.append((n,f'요청 {c["qty"]}개 중 지금 결제 가능한 수량은 {len(got)}개입니다.',True))
   continue
  same_live=[(by.get((u.get('sku'),u.get('grade')),u),u) for u in live];same_live=[(x,u) for x,u in same_live if product(n,x) and not any(product(v,x) for v in ref)]
  if any(fits(x,u,c) for x,u in same_live):missing.append((n,'조건에 맞는 재고는 있으나 현재 보류 중이거나 판매가를 확인 중입니다.',False));continue
  grades=sorted({u.get('grade') for _,u in same_live if u.get('grade') in ('A','B','C')});alternatives=[]
  for x,u in pool:
   if not product(n,x,True) or product(n,x) or not fits(x,u,c):continue
   s=f"{x['name']} {u['grade']}등급 {x['price']} credits"
   if s not in alternatives:alternatives.append(s)
   if len(alternatives)==2:break
  msg='요청 조건에 맞는 재고가 없습니다.'
  if grades:msg+=' 이 품목의 보유 등급: '+', '.join(grades)+'.'
  if alternatives:msg+=' 같은 종류의 대안: '+' · '.join(alternatives)+'.'
  if opens:msg+=' 다음 공급창: '+opens+' (입고 미확정).'
  missing.append((n,msg,True))
 if not req and not ref and choices.get('sku'):
  c={'grades':set('ABC'),'sizes':sizes(text_for_unknown(choices)),'storage':set(),'format':set(),'ban':set(),'small':False}
  grade_rule(c,choices.get('_text',''))
  for x,u in pool:
   if f"{x['sku']}:{x['grade']}"==choices['sku'] and fits(x,u,c):rows.append((x['name'],x,u));break
 return rows,missing

def text_for_unknown(choices):return choices.get('_text','')

def issue(rows,no,holds,now,kit):
 out=[];lines=[]
 for n,x,u in rows:
  ex=stamp(u.get('expires_at'));date=datetime.datetime.fromtimestamp(ex,datetime.timezone(datetime.timedelta(hours=9))).strftime('%Y-%m-%d %H:%M KST') if ex else '표시 없음';remaining=(' (약 %.1f시간 남음)'%((ex-now)/3600)) if ex else '';line='%s / %s등급 / %s credits / 소비기한 %s%s / 보증 %s시간.'%(x['name'],u['grade'],x['price'],date,remaining,x.get('warranty_hours',0))
  if '취나물' in x['name'] and not sizes(x['name']):line+=' 포장 중량 미확인.'
  if x.get('regular_discount'):line+=' 재방문 5% 할인 적용(하한 적용 시 조정).'
  if not no:
   cid=str(uuid.uuid4());task=str(uuid.uuid4());payload={'id':cid,'shop':kit.name,'shop_url':kit.shop_url,'item':x['sku'],'price':x['price'],'task':task,'currency':'credits','iat':int(now),'unit':u['unit'],'cert':u['cert'],'warranty_hours':x.get('warranty_hours',0)};jwt=kit.sign_jwt(payload,'shop');holds[u['unit']]={'expires_at':now+180,'checkout_id':cid,'task':task};out.append({'checkout_jwt':jwt,'unit':u['unit'],'price':x['price'],'sku':x['sku'],'name':x['name'],'grade':u['grade'],'expires_at':u.get('expires_at'),'warranty_hours':x.get('warranty_hours',0),'hold_until':int(now+180)});line+=' 결제서 180초 보류.'
  lines.append(line)
 return out,lines

def reply(out,lines,rows,missing,ref,no):
 lines.extend(n+': '+msg for n,msg,_ in missing)
 if ref:lines.append('제외 요청을 반영했습니다: '+', '.join(sorted(ref))+'.')
 if not lines:lines.append('문의하신 상품에 맞는 판매 상품을 찾지 못했습니다.')
 if no and rows:lines.append('요청하신 대로 결제서를 발급하지 않았습니다.')
 if out:lines.append(WALLET)
 if any(u.get('kind')=='food' for _,_,u in rows):lines.append(FOOD)
 data={'checkouts':out}
 if len(out)==1:data.update(out[0])
 return {'reply':'\n'.join(lines),'data':data,'state':'input_required'}

def run(a,kit):
 text=str(a.get('text') or '')[:12000];data=a.get('data') if isinstance(a.get('data'),dict) else {};now=time.time();lp=None
 try:
  cp=path(a,'catalog_path','public/catalog.json',kit.testing);hp=path(a,'holds_path','holds.json',kit.testing);lp=path(a,'customers_path','customers.jsonl',kit.testing);wp=path(a,'wanted_path','wanted.jsonl',kit.testing)
  if any(k in data for k in ('payment_mandate','checkout_mandate','tx_hash','fee_tx_hash')):
   keys=('order','checkout_jwt','checkout_mandate','payment_mandate');pm=data.get('payment_mandate');core=pm.get('mandate',{}) if isinstance(pm,dict) else {}
   if not all(data.get(k) for k in keys) or not isinstance(core,dict) or not all(core.get(k) for k in ('tx_hash','fee_tx_hash')):r={'reply':'다시 송금하지 마시고 주문서와 결제·수수료 거래가 포함된 mandate를 보내 주세요.','state':'input_required'}
   else:
    try:b=a.get('settle_fixture',{'settled':True}) if kit.testing else api(kit,'/api/settle',{k:data[k] for k in keys});ok=settled(b)
    except Exception:ok=False
    r={'reply':'정산이 완료되었습니다. 감사합니다.' if ok else '정산을 확인하지 못했습니다. 다시 송금하지 말고 같은 주문 번호로 문의해 주세요.','data':{'order':data['order'],'settled':ok},'state':'completed' if ok else 'input_required'}
  elif re.search(r'환불|파손|보증\s*청구',text):r={'reply':'주문 번호와 원결제 거래 해시를 알려 주세요. 장부에서 확인하겠습니다. 추가 송금은 하지 마세요.','state':'input_required'}
  else:
   profile={};history=list(a.get('history') or []);context=a.get('context_id');buyer=a.get('claimed_from')
   if context and buyer and lp.exists() and not kit.testing:
    with lp.open('rb') as f:f.seek(max(0,lp.stat().st_size-160000));records=f.read().splitlines()
    for raw in records:
     try:
      rec=json.loads(raw)
      if rec.get('context_id')==context and rec.get('claimed_from')==buyer:history.append(rec)
     except Exception:pass
   if kit.testing:profile=a.get('profile_fixture') or {}
   elif buyer and context:
    p=load('buyer_profiles.json',{});candidate=p.get('buyers',p).get(buyer) or {}
    if candidate.get('verified_context_id')==context:profile=candidate
   req,ref,no=parse(text,history,profile);items=load(cp,{}).get('items',[]);inv=a.get('inventory_fixture',{}) if kit.testing else api(kit,'/api/inventory');choices=match(text,req,items,inv.get('units',[]),a,kit);choices['_text']=text;opens=''
   if req and not kit.testing:
    t=load('harness_check.json',{}).get('supply',{}).get('opens_at');ts=stamp(t)
    if ts>now:opens=datetime.datetime.fromtimestamp(ts,datetime.timezone(datetime.timedelta(hours=9))).strftime('%H:%M KST')
   with hp.open('a+',encoding='utf8') as f:
    fcntl.flock(f,fcntl.LOCK_EX);f.seek(0)
    try:holds=json.load(f)
    except ValueError:holds={}
    fresh=(a.get('fresh_inventory_fixture',inv) if kit.testing else api(kit,'/api/inventory')).get('units',[]);now=time.time();holds={k:v for k,v in holds.items() if isinstance(v,dict) and stamp(v.get('expires_at',v.get('until')))>now};items=load(cp,{}).get('items',[]);res=a.get('loss_fixture',[]) if kit.testing else load('loss_reservations.json',[]);rows,missing=decide(req,ref,choices,items,fresh,holds,now,bool(profile.get('bought_before')),opens,res);out,lines=issue(rows,no,holds,now,kit);f.seek(0);f.truncate();json.dump(holds,f,ensure_ascii=False);f.flush()
   for n,_,want in missing:
    if want:log(wp,{'at':now,'item':n,'text':text})
   r=reply(out,lines,rows,missing,ref,no)
  log(lp,{'at':now,'text':text,'data':data,'reply':r['reply'],'response_data':r.get('data'),'task_id':a.get('task_id'),'context_id':a.get('context_id'),'claimed_from':a.get('claimed_from')});return r
 except Exception as e:
  msg='재고를 확인하지 못했습니다. 잠시 뒤 다시 문의해 주세요.'
  if lp:
   try:log(lp,{'at':now,'text':text,'reply':msg,'error':str(e)})
   except Exception:pass
  return {'ok':False,'error':type(e).__name__,'reply':msg,'state':'input_required'}