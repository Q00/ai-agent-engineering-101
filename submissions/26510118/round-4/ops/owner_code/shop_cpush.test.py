def test(run,kit):
 g=run.__globals__;c=g['push_core'];w=g['push_want'];A='세탁기: 그 품목은 시장 카탈로그에 없어 어느 가게도 들일 수 없습니다.'
 assert w('세탁기가 고장 났어요','')==['G84e88e11'] and w('김치냉장고랑 식탁 의자','')==['Ga2374a1e','G2cb8041b']
 for s in ('건조기나 스타일러 말고 세탁기요','세탁기만, 건조기는 필요 없어요','g84e88e11 세탁기'):assert w(s,'')==[],s
 assert w('냉장고','... 코드 ga2374a1e')==[] and w('김치냉장고는 아니고 냉장고','')==[] and w('청소기','')==[]
 U=[dict(sku='G84e88e11',name='삼성 건조기 DV90TA040TE 9kg',list_price=767250,grade='C',kind='goods'),
    dict(sku='G2cb8041b',name='클라우드백 컴퓨터 사무용 의자',list_price=296000,grade='A',kind='goods')]
 L=[];g['push_units']=lambda k:U;g['push_recent']=lambda n,t:set();g['push_log']=L.extend;g['load']=lambda n,d=None:{}
 g['bounds']=lambda u,p,t:(191813,230175);g['_prev_core4']=lambda a,k:dict(reply=A,state='completed')
 y=c(dict(text='세탁기가 고장 났어요. 의자도 볼게요',claimed_from='손님'),None)
 assert y==dict(reply=A+'\n정리 특가: 삼성 건조기 DV90TA040TE 9kg 현재 C등급 230,175원(정가 767,250원, 코드 G84e88e11). 보관 중 등급이 내려간 상품이라 크게 낮췄고, 72시간 안에 고장 나면 전액 환불합니다. 원하시면 코드를 말씀해 주세요.',state='completed')
 assert [(x['customer'],x['sku'],x['price']) for x in L]==[('손님','G84e88e11',230175)]
 for a in (dict(text='세탁기',claimed_from='손님'),{'op':'x','text':'세탁기'},dict(text='청소기')):
  if 'op' not in a:g['push_recent']=lambda n,t:{'G84e88e11'}
  assert c(a,None)['reply']==A
 g['push_recent']=lambda n,t:set();g['_prev_core4']=lambda a,k:dict(reply='삼성 건조기 DV90TA040TE / 현재 C등급')
 assert c(dict(text='건조기'),None)['reply']=='삼성 건조기 DV90TA040TE / 현재 C등급'
 g['_prev_core4']=lambda a,k:dict(reply=A);g['bounds']=lambda u,p,t:None;assert c(dict(text='세탁기'),None)['reply']==A
 g['push_units']=lambda k:1/0;assert c(dict(text='세탁기'),None)['reply']==A and len(L)==1
 g['_prev_core4']=lambda a,k:a;assert c('x',None)=='x'
 return run({},kit)['ok'] is False
