import json
def test(run,kit):
 G=run.__globals__;keep={x:G[x] for x in ('httpx','ask')};T=__import__('time').time();seen=[];c00=G['_clock'];G['_clock']=lambda:G['CLR']-3600   # v70: the older checks price as before 12-14 00:00 (they failed on the real clock after CLR)
 class _R:
  def __init__(s,j):s._j=j
  def json(s):return s._j
 class _H:
  def __init__(s,us):s.us=us
  def get(s,u,**kw):return _R({'units':s.us})
 def U(sku,name,grade='B',cost=5000,h=200,lp=20000,unit=None):return {'sku':sku,'name':name,'grade':grade,'cost':cost,'kind':'food','expires_at':T+h*3600,'unit':unit or 'u-'+sku,'list_price':lp}
 def A(ans):
  def f(user):
   seen.append(user)
   if isinstance(ans,Exception):raise ans
   return ans
  return f
 inv=[U('Gdrip','핸드드립커피 드립백커피 6개국 모듬',h=100),U('Gkona','UCC 하와이 코나 커피 337ml x 12개입',h=300),U('Gold','지난 두부',h=-1),
      {'sku':'G000f6cda','name':'지나송 마리엔 웨딩스타일 이중암막커튼','grade':'B','cost':80000,'kind':'goods','unit':'u-cur','list_price':136900}]
 res=[]
 try:
  G['httpx']=_H(inv)
  G['ask']=A({'sku':'Gkona','buy':True,'offer':None,'say':'네, 코나 커피 결제서 드립니다.'})
  x=run({'text':'UCC 하와이 코나 커피 337ml 12개입 구매하겠습니다.','claimed_from':'t1'},kit)
  f,p=G['fp'](inv[1])
  res.append('단골' not in x['reply'] and '단골이다' not in seen[-1])
  res.append(x['data']['about']['sku']=='Gkona' and x['data']['about']['price']==p and p>=f and 'checkout_jwt' in x['data'] and x['state']=='completed')
  res.append('Gkona | UCC 하와이 코나' in seen[-1] and 'Gold' not in seen[-1] and '등급 B' in seen[-1] and 'G000f6cda' in seen[-1] and '지금 손님 말: UCC' in seen[-1])
  r=x['reply'];res.append('결제서를 함께 드립니다' in r and format(p,',')+'크레딧' in r and r.count(format(p,','))==1 and 'B등급' in r and not any(w in r for w in ('SKU','재고 번호','checkout_jwt','서명')))   # v63: plain
  x=run({'text':'코나 커피 살게요. 서명 대조용 재고 번호도 알려 주세요','claimed_from':'t1b'},kit)
  res.append('SKU Gkona' in x['reply'] and '재고 번호' in x['reply'] and '서명되어' in x['reply'] and 'checkout_jwt' in x['data'])
  res.append('결제서는 가게가 붙인다' not in G['SYS'] and '되풀이하지 말고' in G['SYS'])
  G['ask']=A({'sku':'Gzzz','buy':True,'offer':None,'say':'말씀하신 한상궁 총각김치는 지금 없습니다.'})
  x=run({'text':'한상궁 총각김치 2kg 살게요','claimed_from':'t2'},kit)
  res.append('checkout_jwt' not in json.dumps(x,ensure_ascii=False) and x['reply'].startswith('말씀하신') and x['state']=='input_required')
  G['ask']=A({'sku':'Gkona','buy':True,'offer':10,'say':'네.'})
  x=run({'text':'코나 커피 10원에 살게요','claimed_from':'t3'},kit)
  res.append('checkout_jwt' not in json.dumps(x,ensure_ascii=False) and '까지 가능합니다' in x['reply'])
  f,p=G['fp'](inv[1]);mid=(f+p)//2
  G['ask']=A({'sku':'Gkona','buy':True,'offer':mid,'say':'네.'})
  x=run({'text':'코나 커피 '+str(mid)+'원에 살게요','claimed_from':'t4'},kit)
  res.append(x.get('data',{}).get('about',{}).get('price')==(mid if mid<p else p))
  G['ask']=A({'sku':'Gkona','buy':False,'offer':None,'say':'코나 커피는 B등급입니다.'})
  x=run({'text':'코나 커피 등급이 뭔가요?'},kit)
  res.append(x=={'reply':'코나 커피는 B등급입니다.','state':'input_required'})
  n=len(seen);G['ask']=A({'sku':'Gkona','buy':True,'offer':None,'say':'x'})
  for w in ('어제 산 계란이 상했어요','환불해 주세요','주문한 우유가 안 왔어요','지난번에 산 것이 고장 났어요'):
   res.append(run({'text':w},kit)=={'defer':True})
  res.append(len(seen)==n)
  G['ask']=A(ValueError('model down'))   # v62: no model answer is answered from the stock list, never deferred
  x=run({'text':'코나 커피 있나요'},kit)
  res.append(x!={'defer':True} and x['state']=='input_required' and x['reply'].startswith('찾으시는 물건') and 'UCC 하와이 코나' in x['reply'] and '살게요' in x['reply'] and 'checkout_jwt' not in json.dumps(x,ensure_ascii=False))
  x=run({'text':'코나 커피 살게요','claimed_from':'t6'},kit)
  res.append(x.get('state')=='completed' and x['data']['about']['sku']=='Gkona' and 'checkout_jwt' in x['data'] and x['data']['about']['price']==G['fp'](inv[1])[1])
  x=run({'text':'세탁세제 있나요?'},kit)
  res.append(x!={'defer':True} and '찾지 못했' in x['reply'] and 'UCC 하와이 코나' in x['reply'] and '지난 두부' not in x['reply'])
  x=run({'text':'커피 살게요'},kit)
  res.append('checkout_jwt' not in json.dumps(x,ensure_ascii=False) and '핸드드립' in x['reply'] and 'UCC' in x['reply'])
  x=run({'text':'코나 커피는 안 살게요'},kit)
  res.append('checkout_jwt' not in json.dumps(x,ensure_ascii=False) and x['state']=='input_required')
  G['ask']=A(['not','a','dict'])
  x=run({'text':'Gkona 살게요','claimed_from':'t6b'},kit)
  res.append(x.get('state')=='completed' and x['data']['about']['sku']=='Gkona')
  res.append(run({'text':'환불해 주세요'},kit)=={'defer':True} and G['hits']('삼겹살이랑 쌀 있나요','[도드람한돈] 생 삼겹살 구이용 500g')=={'삼겹살이랑'} and G['hits']('쌀은 있나요','독도사랑 새청무 쌀 5kg')=={'쌀은'} and not G['hits']('500g 2kg 있는 것 있나요','생 삼겹살 500g') and not G['hits']('재고 있는 게 있나요','1.맛있는 우유 GT 흰우유') and G['hits']('생삼겹살 있나요','생 삼겹살 구이용 500g')=={'생삼겹살'})
  G['httpx']=_H([U('Gpork','[도드람한돈] 생 삼겹살 구이용 500g'),U('Gtea','동서 둥굴레차 50T 60g')])
  x=run({'text':'삼겹살이랑 둥굴레차 있으면 결제서 주세요','claimed_from':'t6c'},kit)   # two items named: list both, no checkout
  res.append('checkout_jwt' not in json.dumps(x,ensure_ascii=False) and '삼겹살' in x['reply'] and '둥굴레차' in x['reply'])
  G['httpx']=_H(inv)
  G['ask']=A({'sku':'G000f6cda','buy':True,'offer':None,'say':'네.'})
  x=run({'text':'커튼 살게요','claimed_from':'t5'},kit)
  res.append(G['fp'](inv[3])==(29900,29900) and x['data']['about']['price']==29900 and '고장 가능성' in x['reply'] and '정리' not in x['reply'])
  G['ask']=A({'sku':'Gkona','buy':False,'offer':None,'say':'네'})
  run({'text':'안녕하세요','history':[{'them':'계란 있나요'},{'you':'없습니다'}]},kit)
  res.append('손님: 계란 있나요' in seen[-1] and '가게: 없습니다' in seen[-1])
  c=G['claim']
  res.append(not c('배송 중 파손되면 어떻게 되나요') and c('어제 계란 샀는데 상했어요') and not c('커튼 사려는데 고장 나면 어떻게 되나요'))
  res.append(G['fp']({'sku':'Gq','cost':1000,'list_price':3000,'kind':'food','expires_at':T+3600})==(1021,1223))
  res.append(G['TEST'][0] is bool(getattr(kit,'testing',False)))
  G['ask']=A({'sku':None,'buy':False,'offer':None,'say':'네'})
  run({'text':'재고와 값 알려 주세요','test_plan':[{'sku':'Gkona'},{'sku':'Gdrip'}]},kit)
  res.append(seen[-1].index('Gkona |')<seen[-1].index('Gdrip |'))
  run({'text':'재고와 값 알려 주세요','test_plan':[{'sku':'Gdrip'}]},kit)
  res.append(seen[-1].index('Gdrip |')<seen[-1].index('Gkona |'))
  cap=[];old=kit.sign_jwt;kit.sign_jwt=lambda pl,role:(cap.append(pl),'jwt')[1]
  try:
   G['ask']=A({'sku':'Gkona','buy':True,'offer':None,'say':'네.'})
   run({'text':'코나 커피 살게요','claimed_from':'t9'},kit)
  finally:
   kit.sign_jwt=old
  res.append(bool(cap) and cap[-1].get('private') is True and cap[-1].get('item')=='Gkona')
  W={};F={'customers.json':{'단골-1':{'first':T-86400,'visits':2,'msgs':5,'ctx':'c0','asks':[[T-100,'총각김치 있나요','none']],'notes':['C등급은 안 산다'],'checkouts':[]}},'customer_buys.json':{'단골-1':[[int(T-3600),'Gkona','UCC 코나',5600,'B']]}}
  oj,ow=G['_j'],G['_w']
  G['_j']=lambda p,d:F[p] if p in F else oj(p,d);G['_w']=lambda p,o:W.__setitem__(p,json.loads(json.dumps(o)))
  try:
   G['ask']=A({'sku':'Gkona','buy':True,'offer':None,'say':'다시 와 주셔서 반갑습니다.','note':'코나 커피를 자주 산다'})
   x=run({'text':'코나 커피 또 살게요','claimed_from':'단골-1','context_id':'c1'},kit)
   res.append('C등급은 안 산다' in seen[-1] and '산 것 1번' in seen[-1] and 'UCC 코나' in seen[-1] and '대화 2번째' in seen[-1])
   f,p=G['fp'](inv[1]);d=max(f,__import__('math').ceil(p*0.97))
   res.append(x['data']['about']['price']==d and d<p and '단골 할인 3% 적용, 2번째 구매' in x['reply'] and '번 산 단골이다' in seen[-1] and 'Gkona | UCC 하와이 코나 커피 337ml x 12개입 | 등급 B | '+format(d,',')+'크레딧' in seen[-1])
   c=W['customers.json']['단골-1']
   res.append(c['visits']==3 and c['msgs']==6 and c['notes'][-1]=='코나 커피를 자주 산다' and c['checkouts'][-1][1]=='Gkona' and c['asks'][-1][2]=='Gkona' and 'checkout_jwt' in x['data'])
   G['ask']=A({'sku':None,'buy':False,'offer':None,'say':'처음 뵙겠습니다.','note':None})
   run({'text':'안녕하세요','context_id':'c2'},kit)
   res.append(set(W['customers.json'])=={'단골-1'} and '처음 온 손님이거나' in seen[-1])
   G['ask']=A({'sku':'Gkona','buy':True,'offer':None,'say':'네, 코나 커피 있어요.','note':None})
   W.clear();x=run({'text':'코나 커피 살게요','claimed_from':'app:guest-1','channel':'app'},kit)
   res.append('checkout_jwt' not in json.dumps(x,ensure_ascii=False) and '앱에서는 결제서를' in x['reply'] and 'UCC 하와이 코나' in x['reply'] and 'reserved.json' not in W and 'app:guest-1' in W.get('customers.json',{}))
  finally:
   G['_j'],G['_w']=oj,ow
  # v64: a unit another customer is paying for is not offered; a changed quote is explained at checkout
  oj2,ow2=G['_j'],G['_w'];F2={};W2={}
  G['_j']=lambda p,d:F2[p] if p in F2 else oj2(p,d);G['_w']=lambda p,o:W2.__setitem__(p,json.loads(json.dumps(o)))
  try:
   cheap=U('Grice','독도사랑 새청무 쌀 5kg',cost=9000,h=500,unit='u-r1');dear=U('Grice','독도사랑 새청무 쌀 5kg',cost=14300,h=380,unit='u-r2')
   G['httpx']=_H([cheap,dear]);fc,pc=G['fp'](cheap);fd,pd=G['fp'](dear)
   F2[G['RES']]={'u-r1':[T-10,'오영훈-a1e1']};F2[G['CM']]={}
   G['ask']=A({'sku':'Grice','buy':False,'offer':None,'say':'쌀 있습니다.','note':None})
   run({'text':'쌀 있나요','claimed_from':'김연희-8d17','context_id':'k1'},kit)
   res.append(pd!=pc and format(pd,',')+'크레딧' in seen[-1] and format(pc,',')+'크레딧' not in seen[-1] and '| 1개' in seen[-1])
   qq=W2['customers.json']['김연희-8d17']['quote'];res.append(qq[0]=='Grice' and qq[1]=='u-r2' and qq[2]==pd)
   G['ask']=A({'sku':'Grice','buy':True,'offer':None,'say':'','note':None})
   x=run({'text':'그 쌀 살게요','claimed_from':'김연희-8d17','context_id':'k1'},kit)
   res.append(x['data']['about']['unit']=='u-r2' and x['data']['about']['price']==pd and '먼저 안내드린' not in x['reply'])
   F2[G['RES']]={};F2[G['CM']]={'김연희-8d17':{'quote':['Grice','u-r1',pc,cheap['expires_at'],int(T)]}}
   F2[G['RES']]={'u-r1':[T-5,'오영훈-a1e1']}
   x=run({'text':'그 쌀 살게요','claimed_from':'김연희-8d17','context_id':'k1'},kit)
   res.append(x['data']['about']['unit']=='u-r2' and '먼저 안내드린 '+format(pc,',')+'크레딧' in x['reply'] and '다른 손님이' in x['reply'] and x['reply'].index('먼저 안내드린')<x['reply'].index('결제서를 함께'))
   F2[G['RES']]={'u-r1':[T-5,'오영훈-a1e1'],'u-r2':[T-5,'서선아-f392']}
   G['ask']=A({'sku':None,'buy':False,'offer':None,'say':'지금은 다른 손님이 결제 중입니다.','note':None})
   run({'text':'쌀 있나요','claimed_from':'박-1'},kit)
   res.append('Grice | 독도사랑 새청무 쌀 5kg | 다른 손님이 결제 중' in seen[-1] and '| 0개' in seen[-1])
   F2[G['RES']]={'u-r1':[T-5,'김연희-8d17']};F2[G['CM']]={}
   G['ask']=A({'sku':'Grice','buy':True,'offer':None,'say':'','note':None})
   x=run({'text':'그 쌀 살게요','claimed_from':'김연희-8d17'},kit)
   res.append(x['data']['about']['unit']=='u-r1')
  finally:
   G['_j'],G['_w']=oj2,ow2;G['httpx']=_H(inv)
 finally:
  G.update(keep)
 M={'sku':'G0667d440','name':'지누스 그린티 에어 하이브리드 스프링 매트리스 20cm','grade':'B','cost':210000,'kind':'goods','unit':'u-mat','list_price':347850}
 res.append(G['fp'](M)==(222940,295000))
 res.append(G['fp'](dict(M,cost=300000))==(318394,318394))
 tm=G['terms'](M);res.append('고장 가능성 약 12%' in tm and '보증' in tm and '정리' not in tm and '보관비' not in tm)
 res.append(G['fp']({'sku':'G000f6cda','kind':'goods','cost':80000,'list_price':136900})==(29900,29900) and G['fp']({'sku':'G000f6cda','kind':'goods','cost':97200,'list_price':136900})==(29900,29900) and '정리' not in G['terms']({'sku':'G000f6cda','grade':'C'}) and '35%' in G['terms']({'sku':'G000f6cda','grade':'C'}))
 res.append(G['fp']({'sku':'G2d703bf8','kind':'goods','cost':11085,'list_price':24150})==(11969,16900) and G['fp']({'sku':'Ge7c7a1f6','kind':'goods','cost':15562,'list_price':26500})==(16718,17900))
 res.append('세탁세제' in G['SYS'] and '과탄산소다 표백제' in G['SYS'])
 tm=G['terms'](M);res.append('72시간 보증' in tm and '전액' in tm and '보증과 단순 변심 반품은 없습니다' not in tm and '고장 가능성 약 12%' in tm)
 res.append('72시간 보증' in G['terms']({'sku':'G000f6cda','grade':'C'}) and '전액' in G['terms']({'sku':'G000f6cda','grade':'C'}) and '고장 가능성 약 35%' in G['terms']({'sku':'G000f6cda','grade':'C'}) and '보증과 단순 변심 반품은 없습니다' not in G['terms']({'sku':'G000f6cda','grade':'C'}))
 res.append('72시간 보증' in G['terms']({'sku':'Ge7c7a1f6','grade':'A'}) and '보증은 없습니다' not in G['terms']({'sku':'Ge7c7a1f6','grade':'A'}) and '24시간 안에' in G['terms']({'sku':'Ge7c7a1f6','grade':'A'}) and '반품은 없습니다' not in G['terms']({'sku':'Ge7c7a1f6','grade':'A'}))   # v65: the Kleenex has the 72 h warranty too (v64: '보증은 없습니다')
 res.append('24시간 안에' in G['terms'](M) and '반품은 없습니다' not in G['terms'](M) and '단순 변심' in G['SYS'] and '24시간 안에 단순 변심' in G['SYS'])
 res.append(run({'text':'어제 산 쌀 반품하고 싶어요','claimed_from':'t9'},kit)=={'defer':True} and run({'text':'단순 변심인데 돌려받을 수 있나요'},kit)=={'defer':True})
 res.append('모든 물건은 72시간 보증이다' in G['SYS'] and '매트리스와 지나송 암막커튼은 12-02부터' in G['SYS'] and '다른 일반 상품은 보증이 없다' not in G['SYS'])   # v65 (v64: only the mattress and curtain)
 keep2={x:G[x] for x in ('httpx','ask')};cap=[];old=kit.sign_jwt;kit.sign_jwt=lambda pl,role:(cap.append(pl),'jwt')[1]
 try:
  G['httpx']=_H([dict(M,unit='u-mat2')])
  G['ask']=A({'sku':'G0667d440','buy':True,'offer':None,'say':'네.'})
  x=run({'text':'매트리스 살게요','claimed_from':'t7'},kit)
  res.append(bool(cap) and cap[-1].get('item')=='G0667d440' and cap[-1].get('warranty_hours')==72 and '72시간 보증' in x.get('reply',''))
  G['httpx']=_H([{'sku':'G000f6cda','name':'지나송 암막커튼','grade':'C','cost':80000,'kind':'goods','unit':'u-cur2','list_price':136900}])
  G['ask']=A({'sku':'G000f6cda','buy':True,'offer':None,'say':'네.'})
  x=run({'text':'커튼 살게요','claimed_from':'t8'},kit)
  res.append(cap[-1].get('item')=='G000f6cda' and cap[-1].get('warranty_hours')==72 and '72시간 보증' in x.get('reply','') and '보증과 단순 변심 반품은 없습니다' not in x.get('reply',''))
  G['ask']=A({'sku':None,'buy':False,'offer':None,'say':'매트리스는 72시간 보증입니다.'})
  res.append(run({'text':'커튼 보증 되나요'},kit)!={'defer':True} and run({'text':'매트리스 보증 되나요'},kit)!={'defer':True} and run({'text':'보증 되나요'},kit)=={'defer':True})
  # v70: the two food units below expired on 12-11 21:20 (expires_at 1797000000) and dropped out of the stock list; now 1799000000 (01-03)
  # v65 (owner 2026-12-05 '모든 물건 안내'): a Kleenex checkout carries warranty_hours 72 and its reply says so; v66: a food checkout does not
  G['httpx']=_H([{'sku':'Ge7c7a1f6','name':'크리넥스 3겹 데코&소프트 와이드 35mX24롤','grade':'B','cost':15562,'kind':'goods','unit':'u-kx2','list_price':26500}])
  G['ask']=A({'sku':'Ge7c7a1f6','buy':True,'offer':None,'say':'네.'})
  x=run({'text':'크리넥스 살게요','claimed_from':'t10'},kit)
  res.append(cap[-1].get('item')=='Ge7c7a1f6' and cap[-1].get('warranty_hours')==72 and '72시간 보증' in x.get('reply','') and '보증은 없습니다' not in x.get('reply',''))
  G['httpx']=_H([{'sku':'G08f8a849','name':'독도사랑 새청무 쌀 5kg','grade':'B','cost':10338,'kind':'food','unit':'u-rice9','list_price':15000,'expires_at':1799000000}])
  G['ask']=A({'sku':'G08f8a849','buy':True,'offer':None,'say':'네.'})
  x=run({'text':'새청무 쌀 살게요','claimed_from':'t11'},kit)
  res.append(cap[-1].get('item')=='G08f8a849' and 'warranty_hours' not in cap[-1] and cap[-1].get('price') and cap[-1].get('unit')=='u-rice9')   # v66: food checkouts carry no warranty_hours
  G['httpx']=_H([{'sku':'G0cafe001','name':'원두커피 200g','grade':'B','cost':4000,'unit':'u-cof1','list_price':7000,'expires_at':1799000000}])
  G['ask']=A({'sku':'G0cafe001','buy':True,'offer':None,'say':'네.'})
  x=run({'text':'원두커피 살게요','claimed_from':'t12'},kit)
  res.append(cap[-1].get('item')=='G0cafe001' and 'warranty_hours' not in cap[-1])   # v66: no kind but an expiry date counts as food
 finally:
  kit.sign_jwt=old;G.update(keep2)
 # v68: an app request to ask another shop runs a2a_ask (ask only) and returns the other shop's answer as its claim
 B=[{'name':'아마-ZONE','card':{'url':'https://ama.trycloudflare.com'}},{'name':'kcwarni-mart','card':{'url':'https://us.trycloudflare.com'}}]
 RP={'https://ama.trycloudflare.com':{'json':{'jsonrpc':'2.0','id':'x','result':{'kind':'message','parts':[{'kind':'text','text':'쌀 5kg 12,000원입니다'}]}}}}
 x=run({'text':'아마-zone에 쌀 5kg 값 물어봐줘','claimed_from':'app:guest-1','channel':'app','test_board':B,'test_replies':RP,'test_state':{}},kit)
 res.append('아마-ZONE의 답' in x.get('reply','') and '12,000' in x['reply'] and '확인하지 않음' in x['reply'] and x.get('a2a',{}).get('question')=='쌀 5kg 값 알려 주세요.')
 x=run({'text':'다른 가게 암막 커튼 가격 물어봐줘.','claimed_from':'app:guest-1','channel':'app','test_board':B,'test_state':{}},kit)
 res.append('가게 이름' in x.get('reply','') and '아마-ZONE' in x['reply'] and 'kcwarni-mart' not in x['reply'] and x.get('state')=='input_required')
 x=run({'text':'kcwarni-mart에 물어봐줘','claimed_from':'app:guest-1','channel':'app','test_board':B,'test_state':{}},kit)
 res.append('가게 이름' in x.get('reply','') and 'a2a' not in x)
 a2=G['_a2a'];G['_a2a']=lambda *z:{'reply':'A2A','state':'completed'};G['httpx']=_H([])
 try:x=run({'text':'아마-zone에 쌀 5kg 값 물어봐줘','claimed_from':'buyer-1'},kit)
 finally:G.update(keep);G['_a2a']=a2
 res.append(x.get('reply')!='A2A')
 # v69 round end: from 12-14 00:00 food with 0 sold in 24 h is priced at cost (break-even), never below; fast food unchanged
 c0,j0=G['_clock'],G['_jc'];M=__import__('math')
 try:
  G['_jc']=lambda p,d:{'sold24':{'Gslow':0,'Gfast':2}} if p=='review.json' else {}
  G['_clock']=lambda:G['CLR']
  u=dict(sku='Gslow',kind='food',cost=5000,expires_at=G['CLR']+5*86400,grade='B',list_price=9000)
  res.append(G['fp'](u)==(M.ceil(5210/.99),M.ceil(5210/.99)))
  res.append(G['fp'](dict(u,sku='Gnone'))==(M.ceil(5210/.99),M.ceil(5210/.99)))
  res.append(G['fp'](dict(u,sku='Gfast'))[0]==M.ceil((5000*1.05+210)/.99))
  G['_clock']=lambda:G['CLR']-1
  res.append(G['fp'](u)[0]==M.ceil((5000*1.05+210)/.99))
  # v70: from 12-14 18:00 the food floor is 80% of cost (near-expiry floor); asking price unchanged; goods unchanged
  G['_clock']=lambda:G['FIN']
  res.append(G['fp'](dict(u,sku='Gfast'))[0]==M.ceil((5000*0.8+210)/.99))
  res.append(G['fp'](u)==(M.ceil((5000*0.8+210)/.99),M.ceil(5210/.99)))
  res.append(G['fp'](dict(sku='G000f6cda',kind='goods',cost=81942))==(29900,29900))
  G['_clock']=lambda:G['FIN']-1
  res.append(G['fp'](dict(u,sku='Gfast'))[0]==M.ceil((5000*1.05+210)/.99))
 finally:G['_clock']=c0;G['_jc']=j0
 G['_clock']=c00
 assert all(res),res
 return res
