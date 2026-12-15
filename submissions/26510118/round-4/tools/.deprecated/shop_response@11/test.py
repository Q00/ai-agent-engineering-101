from pathlib import Path
from hashlib import sha256

EXTRA='''
 fridge=dict(u,sku='G4e4eabdb',unit='fridge-s',name='[삼성무료설치] 일반형 냉장고 RT31CG5624S9 298L 2도어 1등급',list_price=649000,cost=403830)
 carrier=dict(fridge,sku='Ga2374a1e',unit='fridge-c',name='캐리어 모드비 MFNO122SKM1 김치 에디션 소형 냉장고 실버 메탈 122L 방문설치',cost=348063)
 units[:]=[carrier,fridge,dict(fridge,unit='fridge-s2')];mem={};locks={};X=('ask','냉장고',None,False)
 y=call('냉장고 있나요?',X,mem,locks);assert '298L' in y['reply'] and '122L' in y['reply'] and not locks,y
 s='삼성 298l로 하겠습니다. 서명 checkout 보내 주세요.';y=call(s,X,mem,locks);assert 'data' in y and set(locks)=={'fridge-s'},y
 pp=locks['fridge-s']['p'];assert (pp['item'],pp['claim'],pp['warranty_hours'],pp['private'])==('G4e4eabdb','A',72,True),pp
 for _ in range(2):assert call(s,X,mem,locks).get('data')==y['data'] and len(locks)==1
 for sn in ['rt31cg5624s9','298리터','삼성',fridge['name'].casefold()]:
  v=call(sn+'로 하겠습니다. 서명 checkout 보내 주세요.',('ask',None,None,False),{'item':'냉장고','offer':carrier['sku'].casefold(),'quote':['fridge-c',649000]},{});assert 'data' in v and '298L' in v['reply'],v
 for sn in ['삼성 122l','298l와 122l','캐리어 rt31cg5624s9','128l','냉장고']:
  assert 'data' not in call(sn+' 서명 checkout 보내 주세요.',X,{},{}),sn
 assert 'data' not in call('삼성 298l 모델명 알려 주세요',X,{},{})
 assert 'data' not in call('삼성 298l 서명 checkout 보내 주세요.',X,{},{},codes=[carrier['sku'].casefold()])
 assert 'data' not in call(s,('ask','냉장고',10000,False),{},{})
 units[:]=[carrier];assert 'data' not in call(s,X,{},{});units[:]=[carrier,fridge];assert 'data' not in call(s,X,{},locks,'other')
 units[:]=[u]
'''
def test(run,kit):
 b=Path('data/response_v10_test.py').read_bytes();assert sha256(b).hexdigest()=='86381166202fe97c1bc7bef163c2b2c09b6904a2c53bd05db887510b00aa1cd1'
 s=b.decode();mark=" g['verify']=lambda *a:False;";assert s.count(mark)==1
 g={};exec(compile(s.replace(mark,EXTRA+mark,1),'<v10-regression-and-fridge-selection>','exec'),g);out=g['test'](run,kit);assert out['ok'];out['fridge_selection']='three requests, one locked unit; conflicts, budget and availability checked';return out