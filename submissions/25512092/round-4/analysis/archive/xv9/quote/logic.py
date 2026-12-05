import json,math,re,time,httpx

def run(a,k):
 key=a.get('customer_key'); s=str(a.get('query') or ''); sf='test_state.json' if k.testing else 'handler_state.json'
 try: st=json.load(open(sf,encoding='utf-8'))
 except: st={}
 res=st.get('reserved') or {}
 us=a.get('_inventory') if k.testing and '_inventory' in a else httpx.get(k.market+'/api/inventory',headers={'authorization':'Bearer '+k.token('shop')},timeout=15).json()['units']
 med=a.get('_med',{})
 qwords=re.findall('[가-힣A-Za-z]+',s)
 exclude=re.search('말고|제외|안 ?사|않',s)
 want=re.search('임박|특가|싼|저렴|떨이',s)
 def match(u):
  t=u.get('name','')+' '+u.get('category','')
  return any(w in t for w in qwords if len(w)>1 and w not in ('상품','알려','주세요','소비기한','등급','구매'))
 rs=[]; now=time.time()
 for u in us:
  h=((u.get('expires_at') or 9e12)-now)/3600
  if h<=0 or not u.get('cost') or res.get(u.get('unit'),{}).get('until',0)>now or (qwords and not match(u)): continue
  if exclude and h<=24: continue
  c=u['cost']; fl=max(300,math.ceil(c*(.2 if h<=6 else .4))) if h<=24 else math.ceil((c*1.1+210)/.99)
  if h<=24: p=fl
  else: p=max(fl,round((u.get('list_price') or fl)*({'A':.8,'B':.75}.get(u.get('grade'),1) if any(x in u.get('name','')+' '+u.get('category','') for x in '채소 야채 나물 계란 과일 생선 두부 김치'.split()) else 1.05)))
  if h>24 and u.get('grade') in ('A','B'):
   try:
    m,n=med.get(u['sku'],[0,0]);
    if n>4:p=max(fl,math.ceil((c+210)/.99+300),round(m*(1 if u['grade']=='A' else .97)))
   except: pass
  rs.append((h,p,u))
 rs.sort(key=lambda z:(z[0]<=24 and not want,z[0],z[1]))
 names=list(dict.fromkeys(x[2]['name'] for x in rs))
 if not key or not rs:
  return {'ok':False,'others':names[:3],'say':'그 상품은 지금 없습니다. 대신 있는 상품: '+', '.join(names[:3])}
 h,p,u=rs[0]; gr=u.get('grade') or '?'
 st.setdefault('offers',{})[key]={'sku':u['sku'],'price':p,'unit':u['unit'],'grade':gr,'ts':int(now)}; json.dump(st,open(sf,'w',encoding='utf-8'),ensure_ascii=False)
 when=('임박 특가, 약 %d시간 뒤 만료'%round(h)) if h<=24 else ('소비기한 약 %d일'%round(h/24))
 tip=''
 if h>24 and any(x[2]['sku']==u['sku'] and x[0]<=24 for x in rs): tip=' 임박 특가도 있어요.'
 others=names[1:4]; extra='다른 상품: '+', '.join(others)+'. ' if others else ''
 say=f"{u['name']} {gr}등급({when}), {p:,}크레딧입니다. {extra}구매하시려면 원하시는 상품 이름을 말씀해 주세요. 바로 결제서를 드려요.{tip}"
 return {'ok':True,'sku':u['sku'],'name':u['name'],'grade':gr,'price':p,'expires_h':round(h,1),'others':others,'say':say}
