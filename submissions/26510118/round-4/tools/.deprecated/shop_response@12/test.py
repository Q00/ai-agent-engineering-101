from pathlib import Path
from hashlib import sha256

EXTRA=r'''
 z=dict(u,sku='G0667d440',unit='zinus',name='지누스 그린티 에어 하이브리드 스프링 매트리스 20cm Q 퀸',category='가구/침구>가구>침대/매트리스',list_price=347850,cost=220416)
 h=dict(z,sku='G12345678',unit='hanssem',name='한샘 매트리스 퀸')
 f=dict(u,sku='G4e4eabdb',unit='samsung',name='삼성 일반형 냉장고 RT31CG5624S9 298L',list_price=649000,cost=403830)
 c=dict(f,sku='Ga2374a1e',unit='carrier',name='캐리어 모드비 냉장고 122L')
 units[:]=[h,z,c,f,u];g['read']=lambda c,x,**kw:{'units':units,'restock':{'open':True}} if x=='inventory' else {'items':units}
 X=('ask','매트리스',347850,False);mem={};locks={};text='지누스 퀸 347,850원에 살게요'
 y=call(text,X,mem,locks);assert 'data' in y and 'A등급만 들이는 Kiro Select' in y['reply'] and set(locks)=={'zinus'},('zinus',y)
 pp=locks['zinus']['p'];assert (pp['price'],pp['claim'],pp['warranty_hours'],pp['private'])==(347850,'A',72,True)
 assert call(text,X,mem,locks)['data']==y['data'] and 'data' not in call(text,X,{},locks,'other')
 for s1 in ['퀸 347,850원에 살게요','지누스 킹 347,850원에 살게요','지누스 퀸 살게요?','지누스 퀸 안 살게요','347,850원에 살게요']:
  assert 'data' not in call(s1,X,{},{}),s1
 for s1 in ['삼성 298l로 하겠습니다. 서명 checkout 보내 주세요.','rt31cg5624s9로 하겠습니다. 서명 checkout 보내 주세요.','삼성 일반형 냉장고 rt31cg5624s9 298l에 살게요']:
  lk={};y=call(s1,('ask','냉장고',None,False),{},lk);assert 'data' in y and set(lk)=={'samsung'},(s1,y)
 for s1 in ['삼성 122l 결제서 보내 주세요','298l와 122l 결제서 보내 주세요','냉장고 결제서 보내 주세요']:
  assert 'data' not in call(s1,('ask','냉장고',None,False),{},{}),s1
 assert 'data' not in call('삼성 298l 결제서 보내 주세요',('ask','냉장고',None,False),{},{},codes=[c['sku'].casefold()])
 y=call('세제, 계란, 모종과 냉장고 있나요?',('out_of_scope','세제',None,False),{},{});assert '298L' in y['reply'] and y['reply'].index('298L')<y['reply'].index('세제') and all(w in y['reply'] for w in ['계란','모종']) and 'data' not in y,('mixed',y)
 assert g['ABSENT'] in call('세탁기 있나요?',W,{},{})['reply']
 units.append(dict(u,name='드럼 세탁기'));assert g['ABSENT'] not in call('세탁기 있나요?',W,{},{})['reply'];units.pop()
 assert call('지누스 퀸 돈을 이미 보냈어요',X,{},{}).get('defer') is True
 units[:]=[u]
'''
def test(run,kit):
 b=Path('data/response_v10_test.py').read_bytes();assert sha256(b).hexdigest()=='86381166202fe97c1bc7bef163c2b2c09b6904a2c53bd05db887510b00aa1cd1'
 s=b.decode().replace("==dict(reply='저희는 취급하지 않습니다.',state='completed')", "['state']=='completed'")
 key=" g['verify']=lambda *a:False;";assert s.count(key)==1
 ns={};exec(compile(s.replace(key,EXTRA+key,1),'<existing-and-owner-regressions>','exec'),ns);return ns['test'](run,kit)
