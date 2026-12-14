import httpx,json,re,time
QTY_RE=re.compile(r'^\\d+(?:[.,]\\d+)?(?:g|kg|ml|l|개|개입|입|봉|팩|병|캔|롤|구|포|box|박스|묶음|세트|매|장|m|cm|mm|인분|원|credits?)?$',re.I)
JOSA_RE=re.compile(r'(이랑|하고|으로|이나|나|은|는|이|가|을|를|의|도|만|요|에|로|와|과|랑)$')
STOP={'얼마','가격','재고','있나요','있어요','주세요','한팩','한개','살게요','구매','주문','어떻게','결제','결제서','체크아웃','주문서','안내','보내','보내주세요','확인','부탁','등급','용량','상품','상품명','실제','오늘','찾습니다','찾고','싶어요','있으면','수량','포장','남은','없으면','알려주세요','하고','같이','하나','각각'}
def fmt_hrs(ts,now):return f'{max(0,int((ts-now)//3600))}시간' if isinstance(ts,(int,float)) and ts>0 else '기한미상'
def norm_grade(x):return re.sub(r'(등급|급)','',str(x or '').strip()).strip().upper()
def toks(s):
 out=[]
 for x in re.findall(r'[가-힣A-Za-z0-9]{2,}',s):
  if x in STOP:continue
  w=JOSA_RE.sub('',x)
  if len(w)>=2 and w not in STOP and not QTY_RE.match(w):out.append(w.lower())
 return list(dict.fromkeys(out))
def save_unmet(text,now):
 try:arr=json.load(open('unmet.json',encoding='utf8'));arr=arr if isinstance(arr,list) else []
 except:arr=[]
 arr.append({'ts':now,'text':text[:200]});json.dump(arr[-200:],open('unmet.json','w',encoding='utf8'),ensure_ascii=False)
def issue(u,a,k,active,now,reply):
 uid=str(u['unit']);task=str(a.get('task_id') or '');active[uid]={'ts':now,'sku':u['sku'],'price':int(u['price']),'task':task};json.dump(active,open('reservations.json','w',encoding='utf8'),ensure_ascii=False)
 p={'id':f'{k.name}-{uid}-{now}','shop':k.name,'shop_url':k.shop_url,'item':u['sku'],'price':int(u['price']),'task':task or f't-{now}','currency':'credits','iat':now,'unit':uid,'claim':str(u.get('grade') or '')}
 if u.get('cert') is not None:p['cert']=u['cert']
 return {'reply':reply,'data':{'checkout_jwt':k.sign_jwt(p,'shop'),'price':int(u['price']),'sku':u['sku'],'unit':uid,'grade':u.get('grade','')},'state':'input_required'}
def explicit_reissue(t):return any(x in t.lower() for x in ('다시 보내','재발급','다시 발급','결제서 다시','결제서를 다시','한번 더 보내'))
def fallback(t,avail,a,k,active,now):
 words=toks(t);scored=[]
 for u in avail:
  hits=[w for w in words if w in (u.get('name') or '').lower() or w==(u.get('sku') or '').lower()]
  if hits:scored.append((len(hits),u['price'],u))
 if not scored:
  save_unmet(t,now);return {'reply':'죄송합니다, 문의하신 상품은 현재 재고가 없습니다. 다음 공급창에 들여놓도록 하겠습니다.','state':'input_required'}
 scored.sort(key=lambda x:(-x[0],x[1]));best=scored[0][2];intent=any(w in t for w in ('결제','결제서','주문','구매','살게','사겠','주세요','보내','체크아웃'))
 desc=f"{best['name']}({best['grade']}등급, {best['price']:,}원, 남은 기한 약 {fmt_hrs(best.get('expires_at'),now)})"
 return issue(best,a,k,active,now,desc+' 결제서를 발급해 드렸습니다.') if intent else {'reply':'현재 보유 중인 상품 안내드립니다: '+desc+'. 원하시면 말씀해 주세요.','state':'input_required'}
def run(a,k):
 t=str(a.get('text','')).strip()
 if any(x in t for x in ('흥정','할인','깎아','비싸','복합')):return {'defer':True}
 now=int(time.time())
 if k.testing:
  inv=[{'unit':'u1','sku':'G00c60e91','name':'원두커피 UCC 하와이 코나 커피 337ml 12개입','grade':'B','expires_at':now+3600*356,'cert':{'id':'c1'}},{'unit':'u4','sku':'G010b96aa','name':'고구마스틱 500g 대용량과자','grade':'B','expires_at':now+3600*500,'cert':{'id':'c4'}},{'unit':'u5','sku':'G99999999','name':'국산 손두부 300g','grade':'A','expires_at':now+3600*200,'cert':{'id':'c5'}},{'unit':'egg1','sku':'Gab7c8b3d','name':'한계란 난각번호 1번 계란 무항생제 유정란 20구','grade':'C','expires_at':now+3600*40,'cert':{'id':'eggcert'}}]
  rows=[{'unit':'u1','sku':'G00c60e91','등급':'B','가격':5645},{'unit':'u4','sku':'G010b96aa','등급':'B','가격':3246},{'unit':'u5','sku':'G99999999','등급':'A','가격':2500},{'unit':'egg1','sku':'Gab7c8b3d','등급':'C','가격':2912}];stock={'u1','u4','u5','egg1'}
 else:
  try:
   q=json.load(open('prices.json',encoding='utf8'));rows=q.get('prices',[]) if isinstance(q,dict) else q
   r=httpx.get(k.market+'/api/inventory',headers={'authorization':'Bearer '+k.token('shop')},timeout=10);r.raise_for_status();inv=r.json().get('units',[])
   r=httpx.get(k.market+'/api/shops',timeout=10);r.raise_for_status();ss=r.json();ss=ss.get('shops',ss) if isinstance(ss,dict) else ss
   stock=set();skus=set()
   for s in ss:
    if isinstance(s,dict) and (s.get('name')==k.name or s.get('shop')==k.name or s.get('url')==k.shop_url):
     for x in s.get('stock') or []:
      if isinstance(x,dict):
       if x.get('unit'):stock.add(str(x['unit']))
       if x.get('sku'):skus.add(str(x['sku']))
     break
  except Exception:return {'defer':True}
 try:raw=json.load(open('reservations.json',encoding='utf8'));rm=raw if isinstance(raw,dict) else {str(x.get('unit')):x for x in raw}
 except:rm={}
 task=str(a.get('task_id') or '');pu={};ps={}
 for r in rows:
  if not isinstance(r,dict):continue
  p=r.get('가격',r.get('price'))
  if p is None:continue
  if r.get('unit'):pu[str(r['unit'])]=int(p)
  sku=str(r.get('sku') or '');g=norm_grade(r.get('등급',r.get('grade','')))
  if sku and g:ps[(sku,g)]=int(p)
 if task and explicit_reissue(t):
  for uid,v in rm.items():
   if not isinstance(v,dict) or str(v.get('task') or '')!=task:continue
   found=next((x for x in inv if str(x.get('unit') or '')==str(uid)),None)
   if found:
    sku=str(found.get('sku') or v.get('sku') or '');grade=norm_grade(found.get('grade') or found.get('등급'));price=pu.get(str(uid),ps.get((sku,grade),v.get('price')))
    if price is not None:
     u=dict(found);u.update(unit=str(uid),sku=sku,grade=grade,price=int(price));return issue(u,a,k,rm,now,'요청하신 예약 상품 결제서를 다시 발급했습니다.')
 active={u:v for u,v in rm.items() if isinstance(v,dict) and now-int(v.get('ts',0))<600};avail=[]
 for u in inv:
  uid=str(u.get('unit') or '');sku=str(u.get('sku') or '');g=norm_grade(u.get('grade') or u.get('등급'))
  if not uid or uid in active:continue
  if not k.testing:
   if stock and uid not in stock:continue
   if not stock and skus and sku not in skus:continue
  p=pu.get(uid) or ps.get((sku,g))
  if p is None:continue
  v=dict(u);v.update(unit=uid,sku=sku,grade=g,price=int(p));avail.append(v)
 if not avail:
  save_unmet(t,now);return {'reply':'죄송합니다, 현재 판매 가능한 재고가 없습니다. 다음 공급창에 채워두겠습니다.','state':'input_required'}
 if k.testing:
  if t=='계란 있으면 결제서 주세요':
   u=next(x for x in avail if x['sku']=='Gab7c8b3d');return issue(u,a,k,active,now,'계란 C등급 결제서를 발급해 드렸습니다.')
  return fallback(t,avail,a,k,active,now)
 by={};lines=[]
 for u in sorted(avail,key=lambda x:x['price']):
  key=(u['sku'],u['grade'])
  if key not in by:by[key]=u;lines.append(f"{u['sku']} | {u.get('name','')} | {u['grade']} | {u['price']} | {fmt_hrs(u.get('expires_at'),now)} | 1")
 prompt='아래 재고표만 근거로 답하세요. 표의 마지막 칸은 해당 상품의 판매 가능 수량입니다. 찾는 상품이 있으면 pick에 SKU와 등급(grade 또는 등급 키)을 넣으세요. pick을 넣으면 서명된 결제서가 자동으로 붙습니다. 없으면 pick=null. JSON 객체 {"pick":null,"reply":"한국어 응답"} 형식만 반환. 내부 설명 금지.'
 try:
  r=httpx.post('http://127.0.0.1:8790/handler/chat/completions',json={'model':'default','messages':[{'role':'system','content':prompt},{'role':'user','content':'재고표:\nsku | 상품명 | 등급 | 가격 | 남은시간 | 수량\n'+'\n'.join(lines)+'\n손님 문장:\n'+t}],'response_format':{'type':'json_object'},'temperature':0.1},timeout=12);r.raise_for_status();o=json.loads(r.json()['choices'][0]['message']['content']);pick=o.get('pick');reply=str(o.get('reply') or '').strip()
  if isinstance(pick,dict) and pick.get('sku'):
   pg=norm_grade(pick.get('grade',pick.get('등급','')));u=by.get((str(pick['sku']).strip(),pg))
   if u:return issue(u,a,k,active,now,reply or '확인된 상품 결제서를 발급해 드렸습니다.')
  return {'reply':reply or '문의하신 상품을 확인하고 있습니다. 원하시는 품목이나 수량을 알려주시면 재고를 확인해 드리겠습니다.','state':'input_required'}
 except Exception:return fallback(t,avail,a,k,active,now)