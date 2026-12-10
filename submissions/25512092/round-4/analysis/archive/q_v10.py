import json,math,re,time,httpx

def run(a,k):
 key=a.get('customer_key'); s=str(a.get('query','')); sf='test_state.json' if k.testing else 'handler_state.json'
 try: st=json.load(open(sf,encoding='utf8'))
 except: st={}
 inv=a.get('_inventory')
 if inv is None: inv=httpx.get(k.market+'/api/inventory',headers={'authorization':'Bearer '+k.token('shop')},timeout=15).json()['units']
 reserved=st.get('reserved',{}); now=time.time(); neg=re.findall(r'(?:말고|제외|않|안 ?사)\s*([^,!?]*)',s)
 def bad(n): return any(x.strip() and x.strip() in n for x in neg)
 words=re.findall(r'[가-힣A-Za-z0-9]+',s); fresh='채소 야채 나물 계란 곡물 생수 김치 과일 생선 두부'.split(); discount=bool(re.search('할인|임박|싼|저렴|떨이|특가|땡처리',s))
 rs=[]
 for u in inv:
  h=((u.get('expires_at') or 9e12)-now)/3600; n=u.get('name','')
  if h<=0 or not u.get('cost') or bad(n) or reserved.get(u.get('unit'),{}).get('until',0)>now: continue
  if not any(w in n or w in str(u.get('category','')) for w in words if len(w)>1): continue
  if re.search(r'(\d+) ?(구|kg)',s) and not re.search(r'(\d+) ?(구|kg)',n): continue
  fl=max(300,math.ceil(u['cost']*(.2 if h<=6 else .4))) if h<=24 else math.ceil((u['cost']*1.1+210)/.99)
  p=max(300,round(fl if h<=24 else (u.get('list_price') or fl)*({'A':.8,'B':.75}.get(u.get('grade'),0) if any(x in n for x in fresh) else 1.05)))
  if h>24 and not discount and u.get('grade') in ('A','B'):
   med=a.get('_med',{}).get(u['sku'],[p,0]); m=med[0] if isinstance(med,list) and med and isinstance(med[0],(int,float)) else p
   p=max(fl,round(m*(1 if u['grade']=='A' else .97)),math.ceil((u['cost']+210)/.99+300))
  rs.append((h,p,u))
 if not rs:
  return {'ok':False,'others':[],'say':'그 상품은 지금 없습니다. 대신 있는 상품: '}
 rs.sort(key=lambda x:(x[0]<=24 and not discount,x[1])); h,p,u=rs[0]
 if re.search(r'A ?등급',s) and u.get('grade')!='A' or re.search(r'B ?등급',s) and u.get('grade')!='B': return {'ok':False,'say':f"말씀하신 등급·기한 조건에 맞는 재고가 없습니다. 지금 있는 것: {u['name']} {u.get('grade','?')}등급, 약 {round(h) or 1}시간 뒤 만료."}
 st.setdefault('offers',{})[key]={'sku':u['sku'],'price':p,'unit':u['unit'],'grade':u.get('grade','?'),'ts':int(now)}; json.dump(st,open(sf,'w',encoding='utf8'),ensure_ascii=False)
 tip=''; ims=[x for x in rs if x[2]['sku']==u['sku'] and x[0]<=24]
 if h>24 and ims: tip=f' 임박 특가 {ims[0][1]:,}원도 있어요(남은 {round(ims[0][0]) or 1}시간).'
 say=f"{u['name']} {u.get('grade','?')}등급({'임박 특가, 약 '+str(round(h) or 1)+'시간 뒤 만료' if h<=24 else '소비기한 약 '+str(round(h/24))+'일'}), {p:,}크레딧입니다. 구매하시려면 원하시는 상품 이름을 말씀해 주세요. 바로 결제서를 드려요.{tip}"
 return {'ok':True,'sku':u['sku'],'name':u['name'],'grade':u.get('grade','?'),'price':p,'expires_h':round(h,1),'others':[],'say':say}