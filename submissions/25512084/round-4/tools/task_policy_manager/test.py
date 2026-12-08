def test(run,kit):
 P={'mode':'review','_path':'data/_tp_test.json'}
 run({'mode':'add','id':'t_a','title':'A','criteria':'c','priority':2,'_path':P['_path']},kit)
 run({'mode':'add','id':'t_b','title':'B','criteria':'c','priority':3,'_path':P['_path']},kit)
 r=run({'mode':'next','_path':P['_path']},kit);assert r['active']=='t_a',r
 # 저장된 active(t_a)가 우선순위에서 밀려도 재개되어야 함
 run({'mode':'update','id':'t_b','priority':1,'_path':P['_path']},kit)
 r=run({'mode':'next','_path':P['_path']},kit);assert r['active']=='t_a',r
 r=run({'mode':'next','id':'t_b','_path':P['_path']},kit);assert r['active']=='t_b',r
 r=run({'mode':'next','_path':P['_path']},kit);assert r['active']=='t_b',r
 r=run({'mode':'progress','id':'t_b','detail':'finding: x','next_action':'do y','_path':P['_path']},kit)
 assert r['active']=='t_b',r
 r=run({'mode':'next','_path':P['_path']},kit);assert r['next_action']=='do y',r
 r=run({'mode':'complete','id':'t_b','detail':'completed evidence here','_path':P['_path']},kit)
 r=run({'mode':'next','_path':P['_path']},kit);assert r['active']=='t_a',r
 r=run({'mode':'active','id':'t_a','_path':P['_path']},kit);assert r['active']=='t_a',r
 r=run({'mode':'review','_path':P['_path']},kit)
 assert r['open_count']==1 and r['active']=='t_a',r
 return 'ok'
