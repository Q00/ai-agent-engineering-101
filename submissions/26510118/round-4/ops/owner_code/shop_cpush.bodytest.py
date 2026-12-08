def test(run,kit):
 g=run.__globals__;c=g['push_core'];w=g['push_want'];A='x'
 assert w('세탁기 고장','')==['G84e88e11'] and w('건조기 말고 세탁기','')==[] and w('김치냉장고랑 식탁 의자','')==['Ga2374a1e','G2cb8041b']
 L=[];U=[dict(sku='G84e88e11',name='삼성 건조기',list_price=767250,grade='C',kind='goods')]
 g.update(push_units=lambda k:U,push_recent=lambda n,t:set(),push_log=L.extend,load=lambda n,d=None:{},bounds=lambda u,p,t:(1,230175),_prev_core4=lambda a,k:dict(reply=A))
 assert c(dict(text='세탁기'),None)['reply'].startswith(A+'\n정리 특가: 삼성 건조기 DV90TA040TE 9kg 현재 C등급 230,175원(정가 767,250원, 코드 G84e88e11).') and len(L)==1
 g['push_recent']=lambda n,t:{'G84e88e11'};assert c(dict(text='세탁기'),None)['reply']==A
 g['push_recent']=lambda n,t:set();g['push_units']=lambda k:1/0;assert c(dict(text='세탁기'),None)['reply']==A
 return run({},kit)['ok'] is False
