def test(run,kit):
 rows=[{'ts':i,'text':'event '+str(i)} for i in range(12)]
 out=run({'mode':'test_compact','rows':rows,'now':12},kit)
 assert len(out['working'])==8 and out['working'][0]['ts']==4,out
 no=run({'mode':'test_promote','event':{'kind':'settlement','text':'paid','verified':False},'now':1},kit)
 yes=run({'mode':'test_promote','event':{'kind':'settlement','text':'paid','verified':True},'now':1},kit)
 assert no['promotable'] is False and yes['promotable'] is True,(no,yes)
 recalled=run({'mode':'test_recall','rows':[{'ts':1,'text':'계란 판매 성공'},{'ts':2,'text':'쌀 판매 성공'}],'query':'계란','limit':2},kit)
 assert len(recalled['episodes'])==1 and '계란' in recalled['episodes'][0]['text'],recalled

