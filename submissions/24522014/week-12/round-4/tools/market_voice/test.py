def test(run,kit):
 M='kcwarni-mart'
 ps=[{'id':1,'role':'buyer','text':M+' 가자미는 C등급이라 안 샀어요. 다음엔 살게요'},
  {'id':2,'role':'buyer','text':'yms979에서 취나물 샀고 친절했어요. '+M+'는 답이 답답했어요'},
  {'id':3,'role':'shop','text':M+' 광고: 계란 싸게 팝니다'}]
 a={'test_posts':ps,'test_names':[M,'yms979'],'test_share':[{'shop':'yms979'},{'shop':'B'},{'shop':M}]}
 x=run(a,kit)
 v={y['shop']:y for y in x['voice']}
 assert [y['shop'] for y in x['voice']]==[M,'yms979','B'] and x['forum_last_id']==3, x
 assert v[M]['posts']==2 and v[M]['neg']==2 and v[M]['pos']==0 and v[M]['neg_words']==['안 샀','C등급','답답'] and v[M]['pos_words']==[] and v[M]['neg_last']==[M+'는 답이 답답했어요'], v[M]
 assert v['yms979']['pos']==1 and v['yms979']['pos_words']==['친절','샀고'] and v['B']['posts']==0, v
 assert x['best'][0]['shop']=='yms979', x['best']
 assert run(dict(a,test_voice={'F':3,'S':{}}),kit)['voice'][0]['posts']==0
 bd={'shops':[{'name':'yms979','rank':1,'card':{'description':'신선한 A·B등급 위주'}},{'name':'B','rank':2},{'name':M,'rank':3},{'name':'Z','rank':None}]}
 it={'fin':[{'shop':M,'cash':100,'stock':50,'pl':-10,'expired':30},{'shop':'B','cash':200,'stock':0,'pl':5,'expired':0}],'share24':{'shops':[{'shop':M,'n':2,'skus':1,'price_ratio':1.1},{'shop':'B','n':10,'skus':5,'price_ratio':1.0}]}}
 d=run(dict(a,test_board=bd,test_intel=it),kit)['diag']
 assert d['rank']==3 and d['of']==3 and d['above']['shop']=='B' and d['first']['card']=='신선한 A·B등급 위주', d
 assert d['above']['gaps']==['손익: 우리 -10, B 5','라운드 폐기 원가: 우리 30, B 0','포럼 칭찬-불만: 우리 -2, B 0'], d['above']
 return True
