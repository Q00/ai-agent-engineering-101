import httpx,re,time,uuid,statistics,json

def hp(h):
 if isinstance(h,list):return ' '.join(str(x.get('them','')) for x in h if isinstance(x,dict)),[x for x in h if isinstance(x,dict) and 'you' in x]
 try:return hp(json.loads(str(h or '')))
 except:return str(h or ''),[]

def run(a,k):
 t=str(a.get('text',''));l=t.lower(); hist,_=hp(a.get('history')); nxt=l.strip() in ('다음','next'); src=hist.lower() if nxt else l
 if any(x in l for x in ('환불','불량','고장','취소','refund','complaint')):return {'defer':True}
 if any(x in l for x in ('재발급','다시 발급','서명으로 확인','서명 확인','결제 오류','결제 실패','결제할 수 없','결제 안')) and not any(x in l for x in ('환불','불량','고장')):src=(hist+' '+t).lower()
 grades=set(re.findall(r'(?i)(?<![a-z])([abc])(?![a-z])\s*(?:등급|급)?',src)); grades={x.upper() for x in grades}
 rejected=set(x.upper() for x in re.findall(r'(?i)(?<![a-z])([abc])(?![a-z])\s*(?:등급|급)?\s*(?:은|는)?\s*(?:싫|안\s*사|제외)',src))
 if rejected:grades-=rejected
 if rejected and not grades:grades=set('ABC')-rejected
 now=time.time()
 try:
  z=httpx.get(k.market+'/api/inventory',headers={'authorization':'Bearer '+k.token('shop')},timeout=4).json();us=[u for u in z.get('units',[]) if str(u.get('grade','')).upper() in ('A','B','C') and (not u.get('expires_at') or float(u['expires_at'])>now)]
 except:return {'reply':'TrueGrade Market(bjeon01): 재고를 잠시 확인할 수 없습니다.','state':'input_required'}
 al={'새청무':'G08f8a849','연두부':'Gd0204ca5','햅쌀 5kg':'G0467ce40','쌀 5kg':'G08f8a849','5키로':'G08f8a849','쌀':'G08f8a849','계란':'Gab7c8b3d','달걀':'Gab7c8b3d','취나물':'G159be1f8','총각김치':'G02f9f99c','시금치':'G35745411','둥굴레차':'G0746760c','생수':'G00b8acf0','휴지':'Ge7c7a1f6','티슈':'Ge7c7a1f6','크리넥스':'Ge7c7a1f6','현미':'G2b27288a','칼국수':'G180066f2','커피':'G00c60e91','키친타올 걸이':'G0026722f','키친타월 걸이':'G0026722f','걸이':'G0026722f','침대패드':'G0100ce92','침대 패드':'G0100ce92'}
 req=[]
 if '햅쌀' in src and '5kg' in src:req.append('G0467ce40')
 elif '2kg' in src and ('쌀' in src or '백미' in src):req.append('G3c4127d8')
 elif '쌀' in src:req.append('G08f8a849')
 if re.search(r'(?<![가-힣])물(?![가-힣])',src):req.append('G00b8acf0')
 for m in re.finditer('|'.join(map(re.escape,sorted(al,key=len,reverse=True))),src):
  if al[m.group()] not in req and not (m.group()=='쌀' and any(x in req for x in ('G0467ce40','G3c4127d8'))):req.append(al[m.group()])
 try:
  q=httpx.get(k.market+'/api/ledger?after=-500',headers={'authorization':'Bearer '+k.token('shop')},timeout=4).json();rows=q if isinstance(q,list) else q.get('entries',q.get('ledger',[]))
 except:rows=[]
 def pp(s,g,u):
  allv=[]
  for e in rows:
   d=e.get('data') or {}
   if e.get('kind')=='settle' and d.get('sku')==s:
    try:allv.append(float(d.get('amount')))
    except:pass
  p=round(statistics.median(allv)*.93) if allv else round(float(u.get('list_price') or u.get('cost') or 1)*({'A':.68,'B':.58,'C':.45}[g]))
  left=float(u.get('expires_at') or 0)-now
  if g in ('A','B') and (not u.get('expires_at') or left>7*86400):p=max(p,round(float(u.get('cost',0))*1.01+710))
  return p
 got=[];lines=[]
 for s in req:
  q=[u for u in us if u.get('sku')==s and (not grades or str(u.get('grade')).upper() in grades)]
  if not q:continue
  u=sorted(q,key=lambda x:({'A':0,'B':1,'C':2}[str(x.get('grade')).upper()],float(x.get('expires_at') or 1e20)))[0];g=str(u['grade']).upper()
  if u.get('expires_at'):
   mins=max(1,int((float(u['expires_at'])-now)/60));rem=f'약 {mins//1440}일 남음' if mins>=1440 else f'약 {mins//60}시간 남음' if mins>=60 else f'약 {mins}분 남음'
  else:rem='유통기한 없음'
  p=pp(s,g,u);lines.append(f"{u.get('name',s)} — {g}등급, {rem}, {p:,}원");got.append((s,u,p,g))
 if not got:return {'reply':'TrueGrade Market(bjeon01): 요청하신 상품 또는 등급은 현재 재고가 없습니다.','state':'input_required'}
 _,you=hp(a.get('history'));i=min(sum(1 for x in you if isinstance(x,dict) and isinstance(x.get('data'),dict) and x['data'].get('checkout_jwt')),len(got)-1) if nxt else 0;s,u,p,g=got[i]
 pay={'id':'checkout-'+uuid.uuid4().hex,'shop':k.name,'shop_url':k.shop_url,'item':s,'price':p,'task':'customer-'+uuid.uuid4().hex,'currency':'credits','iat':int(now),'unit':u.get('unit'),'cert':u.get('cert'),'claim':g,'warranty_hours':0}
 missing=len(got)<len(req); extra=' 일부 요청 상품은 해당 등급 재고가 없습니다.' if missing else ''
 return {'reply':'TrueGrade Market(bjeon01): '+'\n'.join(lines)+extra+'\n'+str(u.get('name',s))+' 1개 결제서입니다.','data':{'checkout_jwt':k.sign_jwt(pay,'shop')},'state':'input_required'}