import time
def test(run, kit):
 now=int(time.time())
 def fu(sku,name,grade,cost,lp,n,exp=None):
  return [{'sku':sku,'kind':'food','name':name,'grade':grade,'cost':cost,'list_price':lp,'expires_at':exp or now+86400*5,'supplied_at':now} for _ in range(n)]
 cur=[{'sku':'G000f6cda','kind':'goods','name':'암막커튼 540x230cm','grade':'A'},{'sku':'G000f6cda','kind':'goods','name':'암막커튼 540x230cm','grade':'B'}]
 sofa=[{'sku':'G00327e80','kind':'goods','name':'소파 다우닝 4인 천연가죽','grade':'A','cost':100000,'list_price':300000}]
 food=[]
 for i,s in enumerate(['Gab7c8b3d','G02f9f99c','G0011e806','G35745411','Gdd41552f','G1f5bc355']):
  food+=fu(s,'식품'+str(i),'A',1000,3000,1)
 base={'test_plan':{},'test_prices':{},'test_tuning':{},'test_turn':0}
 r=run(dict(base,test_units=cur,test_goods=True),kit)
 assert r.get('ok') and r['mode']=='goods', r
 assert '모든 물건 72시간 안 고장 시 전액 환불' in r['text'] and '29,900원(A/B, 72시간 보증)' in r['text'] and '보증 없음' not in r['text'] and '고장율' in r['text'] and '소파' not in r['text'], r['text']
 r=run(dict(base,test_units=cur+food),kit)
 assert r.get('ok') and r['mode']=='mix' and len(r['text'])<=240 and r['text'].index('커튼')<r['text'].index('(A,')<160, r
 assert '소파' not in r['text'] and len(r['text'].split('. ')[0])<=160 and '모든 물건 72시간 안 고장 시 전액 환불' in r['text'] and '보증 없음' not in r['text'] and '매트리스' not in r['text'], r['text']
 r=run(dict(base,test_units=food),kit)
 assert r.get('ok') and '보증' not in r['text'], r
 r=run(dict(base,test_units=sofa+cur,test_goods=True),kit)
 assert r.get('ok') and '72시간' in r['text'], r
 r=run(dict(base,test_units=sofa+cur+food),kit)
 assert r.get('ok') and r['mode']=='mix' and '소파 보증' not in r['text'] and '소파' not in r['text'] and '모든 물건 72시간 안 고장 시 전액 환불' in r['text'], r
 r=run(dict(base,test_units=cur,test_goods=True,test_last='',test_last_mode='goods'),kit)
 assert r.get('ok') and r['mode']=='goods', r
 r=run(dict(base,test_units=cur+food,test_goods=True,test_last='',test_last_mode='goods'),kit)
 assert r.get('ok') and r['mode']=='mix', r
 r=run(dict(base,test_units=fu('G35745411','시금치','C',1000,3000,1,now+3600)),kit)
 assert r.get('ok') and r['prices']==[[1223,1021]], r
 r=run(dict(base,test_units=cur,test_goods=True),kit)
 assert '29,900' in r['text'] and '136,900' not in r['text'] and '정리' not in r['text'], r['text']
 r=run(dict(base,test_units=cur+food),kit)
 assert '9,900' not in r['text'].replace('29,900','') and '35,000' not in r['text'] and len(r['text'])<=240, r['text']
 r=run(dict(base,test_units=fu('G35745411','시금치','A',1000,30000,1),test_prices={'G35745411':2000}),kit)
 assert r.get('ok') and r['prices']==[[2000,1273]], r
 r=run(dict(base,test_units=fu('G35745411','시금치','C',1000,30000,1),test_prices={'G35745411':2000},test_grade={'G35745411':{'C':1500}}),kit)
 assert r.get('ok') and r['prices']==[[1500,1273]], r
 hotc=fu('G08f8a849','쌀','B',5000,15000,1)+fu('Gab7c8b3d','계란','A',3000,9000,1)+fu('G42d033fd','부추','C',2000,6000,1,now+3600)+fu('G3c4127d8','백미','C',2000,6000,1)
 r=run(dict(base,test_units=hotc,test_plan={'G08f8a849':86,'Gab7c8b3d':56,'G3c4127d8':17}),kit)
 assert r.get('ok') and r['skus']==['G08f8a849','Gab7c8b3d','G42d033fd','G3c4127d8'] and '임박' in r['text'] and r['text'].startswith('[kcwarni-mart] 단순변심 24시간 환불 · 쌀'), r
 assert not any(s in r['text'] for s in r['skus']) and r['text'].startswith('[kcwarni-mart] 단순변심 24시간 환불 · 쌀 '), r['text']
 mat=[{'sku':'G0667d440','kind':'goods','name':'지누스 그린티 에어 하이브리드 스프링 매트리스 (SS)','grade':'B','cost':210000,'list_price':347850}]
 r=run(dict(base,test_units=mat+cur,test_goods=True),kit)
 t=r['text']
 assert r.get('ok') and r['mode']=='goods' and len(t)<=240 and 'G0667d440' not in t and '295,000' in t and 'G000f6cda' not in t and '29,900' in t and t.index('매트리스')<t.index('커튼'), t
 assert '모든 물건 72시간 안 고장 시 전액 환불' in t and '295,000원(B, 72시간 보증)' in t and '29,900원(A/B, 72시간 보증)' in t and '보증 없음' not in t and '정리' not in t and '고장율' in t, t
 r=run(dict(base,test_units=mat+cur,test_goods=True),kit)
 assert r['mode']=='goods' and r['text'].count('단순변심')==1 and r['text'].startswith('[kcwarni-mart] 단순변심 24시간 환불 · '), r['text']
 r=run(dict(base,test_units=mat,test_goods=True),kit)
 assert r.get('ok') and r['mode']=='goods' and '정리 값' not in r['text'] and '커튼' not in r['text'] and 'G0667d440' not in r['text'] and '매트리스' in r['text'], r['text']
 old={'sku':'G35745411','kind':'food','name':'시금치','grade':'A','cost':1000,'list_price':3000,'expires_at':now+86400*5,'supplied_at':now-130*3600}
 r=run(dict(base,test_units=[old],test_prices={'G35745411':1000}),kit)
 assert r.get('ok') and r['prices']==[[1273,1273]], r
 two=fu('G08f8a849','쌀','B',14300,20900,1,now+86400*3)+fu('G08f8a849','쌀','B',8500,20900,1,now+86400*20)
 r=run(dict(base,test_units=two,test_grade={'G08f8a849':{'B':12000}}),kit)
 assert r.get('ok') and r['prices']==[[12000,9228]], r
 chw=fu('G159be1f8','[반찬천국] 취나물','B',1000,3000,1)
 post={'id':5,'ts':now-60,'author':'김양진-2e73','text':'오늘 lee-sungsoo에 취나물 문의했는데 지금은 없다고 하네요. 급한 건 아니라 그냥 왔어요.','thread':None}
 r=run(dict(base,test_units=chw,test_posts=[post],test_pairs={'p5':'G159be1f8'}),kit)
 assert r.get('ok') and r['mode']=='lead' and r['thread']==5 and r['text'].startswith('[kcwarni-mart] 김양진-2e73님, 찾으시던 취나물 저희에게') and len(r['text'])<=240, r
 assert r['text'].endswith('결제서 드려요. 단순변심 24시간 환불.') and '매트리스' not in r['text'], r
 # v41: with the mattress and curtain in stock the lead carries them when it fits in 160 chars
 r=run(dict(base,test_units=chw+mat+cur,test_posts=[post],test_pairs={'p5':'G159be1f8'}),kit)
 assert r['mode']=='lead' and r['text'].endswith('결제서 드려요. 매트리스 295,000원·커튼 29,900원(72시간 보증), 단순변심 24시간 환불.') and len(r['text'])<=160, (len(r['text']), r)
 r=run(dict(base,test_units=chw+cur,test_posts=[post],test_pairs={'p5':'G159be1f8'}),kit)
 assert r['text'].endswith('결제서 드려요. 커튼 29,900원(72시간 보증), 단순변심 24시간 환불.'), r
 lp=dict(post,author='아주긴이름'*15)
 r=run(dict(base,test_units=chw+mat+cur,test_posts=[lp],test_pairs={'p5':'G159be1f8'}),kit)
 assert r['mode']=='lead' and r['text'].endswith('결제서 드려요.') and len(r['text'])>145, r
 r=run(dict(base,test_units=chw,test_posts=[post],test_pairs={'p5':'G159be1f8'}),kit)
 assert r['text'].endswith('결제서 드려요. 단순변심 24시간 환불.') and len(r['text'])<=160, r
 assert run(dict(base,test_units=chw,test_posts=[post],test_pairs={}),kit)['mode']=='food'
 assert run(dict(base,test_units=chw,test_posts=[post],test_pairs={'p5':'Gnothere'}),kit)['mode']=='food'
 for p in (dict(post,ts=now-4000),dict(post,text='kcwarni-mart에 취나물 없다고 하네요'),dict(post,text='취나물 B등급 샀어요. 좋네요'),dict(post,thread=3)):
  assert run(dict(base,test_units=chw,test_posts=[p],test_pairs={'p5':'G159be1f8'}),kit)['mode']=='food'
 assert run(dict(base,test_units=chw,test_posts=[post],test_pairs={'p5':'G159be1f8'},test_state={'seen_posts':[5]}),kit)['mode']=='food'
 urg=fu('G159be1f8','[반찬천국] 취나물','B',1000,3000,1,now+3600)
 assert run(dict(base,test_units=urg,test_posts=[post],test_pairs={'p5':'G159be1f8'}),kit)['mode']=='food'
 g=run.__globals__
 assert g['_match']('사토노유키 실큰두부는 품절이라 했어요.',[('두부 어묵바 1,000(B,x)',1,1,1,0,'Gt','B','온밀담 두부 어묵바','x')],True) is None
 assert g['_match']('쌀이 없다고 해서 그냥 왔어요',[('쌀',1,1,1,0,'Gr','B','독도사랑 새청무 쌀','x')],True)[5]=='Gr'
 kim=fu('G02f9f99c','총각김치','B',5000,15000,1)
 cu={'단골-1':{'asks':[[now-100,'총각김치 있나요','none']]},'다른-2':{'asks':[[now-100,'총각김치 있나요','G02f9f99c']]}}
 r=run(dict(base,test_units=kim+chw,test_customers=cu,test_pairs={'a0':'G02f9f99c'}),kit)
 assert r['mode']=='food' and r['text'].startswith('[kcwarni-mart] 단골-1님 찾으시던 총각김치 2kg 들어왔어요 · ') and 'G02f9f99c' not in r['text'] and r['mention']==[['단골-1','G02f9f99c']] and len(r['text'])<=240, r
 r=run(dict(base,test_units=kim+chw,test_customers=cu,test_pairs={'a0':'G02f9f99c'},test_state={'notified':[['단골-1','G02f9f99c']]}),kit)
 assert '찾으시던' not in r['text'] and r['mention']==[], r
 r=run(dict(base,test_units=kim+chw,test_customers=cu,test_pairs={}),kit)
 assert '찾으시던' not in r['text'], r
 cons=[{'sku':'G2d703bf8','kind':'goods','name':'표백제 유한젠','grade':'B'},{'sku':'Ge7c7a1f6','kind':'goods','name':'크리넥스','grade':'A'}]
 r=run(dict(base,test_units=mat+cons+cur,test_goods=True),kit)
 t=r['text']
 assert r.get('ok') and len(t)<=240 and '과탄산소다 표백제 2kg(빨래 얼룩·살균) 16,900원(B)' in t and '크리넥스 3겹 24롤 17,900원(A)' in t and '29,900원' in t and '295,000원' in t, (len(t), t)
 assert t.index('매트리스')<t.index('표백제')<t.index('크리넥스')<t.index('커튼') and 'G2d703bf8' not in t, t
 food2=[{'sku':'Grice','kind':'food','name':'쌀','grade':'B','cost':5000,'list_price':12000,'expires_at':int(time.time())+5*86400}]
 # v40: a mix post identical to the last one swaps in the next food item; with one food item it stays the same
 f3=food2+[{'sku':'Gegg','kind':'food','name':'계란','grade':'A','cost':3000,'list_price':8000,'expires_at':int(time.time())+5*86400}]
 a1=run(dict(base,test_units=mat+cur+f3),kit)['text']
 a2=run(dict(base,test_units=mat+cur+f3,test_last=a1),kit)
 assert a2.get('ok') and a2['mode']=='mix' and a2['text']!=a1 and '72시간 보증' in a2['text'] and len(a2['text'].split('. ')[0])<=160, (a1,a2)
 a3=run(dict(base,test_units=mat+cur+f3,test_last=a2['text']),kit)
 assert a3['text']==a1, (a1,a3)
 b1=run(dict(base,test_units=mat+cur+food2),kit)['text']
 assert run(dict(base,test_units=mat+cur+food2,test_last=b1),kit)['text']==b1
 r=run(dict(base,test_units=mat+cur+food2),kit)
 t=r['text']
 assert r.get('ok') and r['mode']=='mix' and t.startswith('[kcwarni-mart] 단순변심 24시간 환불 · 지누스 스프링 매트리스 295,000원(B, 72시간 보증) · 지나송 암막커튼 29,900원(A/B, 72시간 보증) · 쌀 ') and r['skus']==['Grice'], r
 assert len(t.split('. ')[0])<=160 and len(t)<=240 and '모든 물건 72시간 안 고장 시 전액 환불, 고장율' in t and t.count('단순변심')==1 and '반품 없음' not in t and '보증 없음' not in t and t.endswith('물건 이름만 보내세요'), t
 many=[]
 for i,s in enumerate(['Gab7c8b3d','G02f9f99c','G0011e806','G35745411','Gdd41552f','G1f5bc355']): many+=fu(s,'아주 긴 이름의 식품 상품 '+str(i),'A',1000,3000,1)
 r=run(dict(base,test_units=mat+cur+many,test_plan={s:9 for s in ['Gab7c8b3d','G02f9f99c','G0011e806','G35745411','Gdd41552f','G1f5bc355']}),kit)
 t=r['text']
 assert r['mode']=='mix' and 1<=len(r['skus'])<5 and len(t.split('. ')[0])<=160 and len(t)<=240 and t.index('커튼')<t.index('(A,'), (len(t.split('. ')[0]),t)
 r=run(dict(base,test_units=mat+cons[1:]+cur+food2),kit)
 t=r['text']
 assert t.count('단순변심')==1, t
 assert r['mode']=='mix' and '크리넥스' in t and t.index('단순변심 24시간 환불')<t.index('매트리스')<t.index('크리넥스')<t.index('커튼')<t.index(' 쌀 ') and len(t.split('. ')[0])<=160, t
 r=run(dict(base,test_units=mat+cur,test_goods=True),kit)
 assert r['mode']=='goods', r
 r=run(dict(base,test_units=kim+chw+mat+cur,test_customers=cu,test_pairs={'a0':'G02f9f99c'}),kit)
 assert r['mode']=='food' and '찾으시던' in r['text'] and '커튼' not in r['text'], r
 # v45 (owner 2026-12-05 '모든 물건 안내'): goods with only the Kleenex still carry the 72 h note (v44: none), food-only posts none
 kx=[{'sku':'Ge7c7a1f6','kind':'goods','name':'크리넥스 3겹 데코&소프트 와이드 35mX24롤','grade':'B'}]
 r=run(dict(base,test_units=kx,test_goods=True),kit)
 assert r.get('ok') and '모든 물건 72시간 안 고장 시 전액 환불' in r['text'] and '. ,' not in r['text'], r
 r=run(dict(base,test_units=food),kit)
 assert r.get('ok') and '보증' not in r['text'] and '고장 시' not in r['text'], r
 return True
