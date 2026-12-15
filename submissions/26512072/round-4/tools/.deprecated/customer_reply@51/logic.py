import httpx,re,time,uuid,statistics

def run(a,k):
 t=str(a.get('text',''));h=a.get('history') or [];hist=' '.join(str(x.get('them','')) for x in h if isinstance(x,dict)) if isinstance(h,list) else str(h);nxt=t.strip().lower() in ('다음','next');src=(hist if nxt else t).lower()
 if any(x in t.lower() for x in ('환불','불량','고장','취소','refund','complaint','불만')):return {'defer':True}
 if any(x in t for x in ('재발급','다시 발급','서명 확인','서명으로 확인','결제 오류','결제 실패','결제할 수 없','결제 안')):src=(hist+' '+t).lower()
 gs={x.upper() for x in re.findall(r'(?i)(?<![a-z])([abc])(?![a-z])',src)}
 reject={x.upper() for x in re.findall(r'(?i)(?<![a-z])([abc])(?![a-z])\s*(?:등급|급)?\s*(?:은|는)?\s*(?:싫|안\s*[사삽]|제외)',src)}
 if re.search(r'(?i)c\s*(?:등급|급)?\s*(?:이거나|거나).*?(?:안\s*[사삽]|싫|제외)',src):reject.add('C')
 gs-=reject
 if reject and not gs:gs=set('ABC')-reject
 try:
  now=time.time();z=httpx.get(k.market+'/api/inventory',headers={'authorization':'Bearer '+k.token('shop')},timeout=4).json();us=[u for u in z.get('units',[]) if str(u.get('grade','')).upper() in ('A','B','C') and (not u.get('expires_at') or float(u['expires_at'])>now)]
 except:return {'reply':'TrueGrade Market(bjeon01): 재고를 잠시 확인할 수 없습니다.','state':'input_required'}
 al={'새청무':'G08f8a849','연두부':'Gd0204ca5','두부':'Gd0204ca5','햅쌀 5kg':'G0467ce40','쌀 5kg':'G08f8a849','쌀':'G08f8a849','계란':'Gab7c8b3d','달걀':'Gab7c8b3d','취나물':'G159be1f8','총각김치':'G02f9f99c','시금치':'G35745411','둥굴레차':'G0746760c','생수':'G00b8acf0','휴지':'Ge7c7a1f6','티슈':'Ge7c7a1f6','크리넥스':'Ge77a1f6','현미':'G2b27288a','칼국수':'G180066f2','커피':'G00c60e91','키친타올 걸이':'G0026722f','키친타월 걸이':'G0026722f','걸이':'G0026722f','침대패드':'G0100ce92','침대 패드':'G0100ce92'};al['크리넥스']='Ge7c7a1f6';req=[]
 if ('햅쌀' in src or '씻어나온' in src) and ('5kg' in src or '5 kg' in src):req.append('G0467ce40')
 elif '2kg' in src and ('쌀' in src or '백미' in src):req.append('G3c4127d8')
 elif '쌀' in src:req.append('G08f8a849')
 if re.search(r'(?<![가-힣])물(?![가-힣])',src):req.append('G00b8acf0')
 rejected_skus=set()
 for term,sku in al.items():
  if re.search(re.escape(term)+r'\s*(?:은|는|이|가|을|를)?\s*(?:말고|빼고|제외|싫|안\s*(?:사|살|삽|원|필요)|원하지\s*않|필요\s*없|거절)',src):rejected_skus.add(sku)
 for m in re.finditer('|'.join(map(re.escape,sorted(al,key=len,reverse=True))),src):
  if al[m.group()] not in req and not (m.group() in ('쌀','쌀 5kg') and any(x in req for x in ('G0467ce40','G3c4127d8'))):req.append(al[m.group()])
 if any(x in src for x in ('채소','야채','나물')) and not any(x in src for x in ('시금치','취나물')) and 'G159be1f8' not in req:req.append('G159be1f8')
 req=[s for s in req if s not in rejected_skus]
 missing=[x for x in ('세탁세제','세제','고무장갑','작업장갑','치약','칫솔','베이킹소다','두유','고등어','생선','보성 녹차','보성녹차') if x in src and not (x=='세제' and '세탁세제' in src)]
 try:
  q=httpx.get(k.market+'/api/ledger?after=-500',headers={'authorization':'Bearer '+k.token('shop')},timeout=4).json();rows=q if isinstance(q,list) else q.get('entries',q.get('ledger',[]))
 except:rows=[]
 got=[];lines=[]
 for s in req:
  q=[u for u in us if u.get('sku')==s and (not gs or str(u.get('grade')).upper() in gs) and str(u.get('grade')).upper() not in reject]
  if not q:continue
  u=sorted(q,key=lambda x:({'A':0,'B':1,'C':2}[str(x.get('grade')).upper()],float(x.get('expires_at') or 1e20)))[0];g=str(u['grade']).upper();vals=[]
  for e in rows:
   d=e.get('data') or {}
   if e.get('kind')=='settle' and d.get('sku')==s:
    try:vals.append(float(d.get('amount')))
    except:pass
  p=round(statistics.median(vals)*.93) if vals else round(float(u.get('list_price') or u.get('cost') or 1)*({'A':.68,'B':.58,'C':.45}[g]))
  if g in ('A','B') and (not u.get('expires_at') or float(u['expires_at'])-now>7*86400):p=max(p,round(float(u.get('cost',0))*1.01+710))
  if u.get('expires_at'):
   mins=max(1,int((float(u['expires_at'])-now)/60));rem=f'약 {mins//1440}일 남음' if mins>=1440 else f'약 {mins//60}시간 남음' if mins>=60 else f'약 {mins}분 남음'
  else:rem='유통기한 없음'
  lines.append(f"{u.get('name',s)} — {g}등급, {rem}, {p:,}원");got.append((s,u,p,g))
 if not got:return {'reply':'TrueGrade Market(bjeon01): 요청하신 상품 또는 등급은 현재 재고가 없습니다.','state':'input_required'}
 prefix='TrueGrade Market(bjeon01): '+'\n'.join(lines)+(' 일부 요청 상품은 해당 등급 재고가 없습니다.' if len(got)<len(req) else '')+(' '+', '.join(missing)+'은 현재 재고가 없습니다.' if missing else '')
 if re.search(r'(?:결제서|결제.*서).*?(?:보내지|발급.*하지|발급하지|주지)',t):return {'reply':prefix,'state':'input_required'}
 you=[x for x in h if isinstance(x,dict) and 'you' in x] if isinstance(h,list) else [];i=min(sum(1 for x in you if isinstance(x.get('data'),dict) and x['data'].get('checkout_jwt')),len(got)-1) if nxt else 0;s,u,p,g=got[i]
 pay={'id':'checkout-'+uuid.uuid4().hex,'shop':k.name,'shop_url':k.shop_url,'item':s,'price':p,'task':'customer-'+uuid.uuid4().hex,'currency':'credits','iat':int(now),'unit':u.get('unit'),'cert':u.get('cert'),'claim':g,'warranty_hours':0}
 return {'reply':prefix+'\n'+str(u.get('name',s))+' 1개 결제서입니다.','data':{'checkout_jwt':k.sign_jwt(pay,'shop')},'state':'input_required'}