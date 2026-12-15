def test(run,k):
 g=run.__globals__;r=g['load']('talk_rules');p=g['load']('policy');t=1795790000
 u=dict(sku='G84e88e11',unit='live-dryer',name='삼성 건조기 DV90TA040TE 9kg',category='생활가전>건조기',kind='goods',list_price=767250,cost=443643,supplied_at=t-10,grade='A');units=[u];db={};events=[]
 g.update(read=lambda c,x,**kw:{'units':units,'restock':{'open':True}} if x=='inventory' else {'items':[u]},add=lambda n,**kw:events.append(n),save=lambda n,x:db.update({n:dict(x)}),verify=lambda c,k,j,p:j==p['task']);k=type('K',(),{'token':lambda *a:'token','sign_jwt':lambda self,p,*a:p['task']})()
 D=g['decide'];L={};A=('ask','건조기',None,False);W=('problem',None,None,False);m={}
 def call(s,x=A,mem=None,locks=None,key='a',codes=()):return D(None,k,r,p,m if mem is None else mem,L if locks is None else locks,t,x,set(codes),'손님',key,s)
 for item in ['침대','밥솥','냉장고','티비','청소기']:assert 'data' not in call(item+' 있나요?',('ask',item,None,False),{})
 for kind,s in r['case9']:
  y=call(s,('ask',None,None,False),{});assert r['faq'][kind][1] in y['reply'] and 'data' not in y
 for s in ['보증 범위','보증기간 지나면 고장 났을 때도 환불되나요?']:assert r['faq']['warranty'][1] in call(s,W,{})['reply']
 for s in ['지난번에 산 건조기가 고장 났어요','건조기 값을 입금했는데 정산이 안 됐어요','돈을 이미 보냈는데 결제서도 부탁드려요']+r['case10']['problems']:assert call(s,('problem','건조기',None,False),{}).get('defer')
 s='건조기 모델명, 용량, 상태, 보증기간 알려 주세요.';X=('problem','건조기',None,False)
 y=call(s,X);assert 'data' not in y and y['reply']==r['msg']['label'].format(price=767250,**u)
 units.clear();y=call(s,X,{});assert '보증' not in y['reply'] and r['msg']['window_open'] in y['reply'];units.append(u)
 for item in ['제습기','드럼 세탁기','휴대전화','노트북 본체']:
  assert call(item+' 보증 기간과 다음 입고가 언제인가요?',W,{})==dict(reply='저희는 취급하지 않습니다.',state='completed')
 y=call('서명 결제서도 부탁드려요',W);assert 'data' in y and u['unit'] in db['checkout_locks']
 v=call('결제서 다시 보내 주세요',W);assert v.get('data')==y['data'],v
 assert 'data' not in call('결제서 다시 보내 주세요',W,{},L,'b') and 'data' not in call(s,X) and 'data' not in call('건조기 살게요',A,{},L,'b')
 L[u['unit']]['expires_at']=t;keep={'expires_at':t+50};db['checkout_locks']={**L,'u':{},'test-example':{},'real-keep':keep};g['load']=lambda n,d=None:db.get(n,d)
 locks,e,n=g['prune'](t);assert (e,n,locks)==(1,2,{'real-keep':keep}) and db['checkout_locks']==locks
 assert 'data' not in call('결제서 다시 보내 주세요',W,{},locks,'b')
 v=call('건조기 살게요',A,{},locks,'b');assert 'data' in v and v['data']!=y['data'] and db['checkout_locks']['real-keep']==keep
 assert g['catalog'](None,u['sku'].casefold())==u
 assert g['price'](u,p,t,2,500000) is None and 'data' not in call('건조기 50만 원에 살게요',('haggle','건조기',500000,False),{}, {})
 g['verify']=lambda *a:False;assert 'data' not in call('건조기 살게요',A,{}, {})
 return {'ok':True,'cases':13,'checkout':'isolated','prune':'preserves active locks'}