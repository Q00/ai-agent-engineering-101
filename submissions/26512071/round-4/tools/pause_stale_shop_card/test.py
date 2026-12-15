def test(run,kit):
 c={'name':'살림맞춤','products':[{'sku':'x','remaining_hours':2}],'provider':{'organization':'shop'},'skills':[{'id':'a'}]}
 r=run({'fixture':c},kit);assert r['ok'] and r['card']['products']==[]
 assert r['card']['name']==c['name'] and r['card']['provider']==c['provider'] and r['card']['skills']==c['skills']
 assert c['products'] and '확인 중' in r['card']['description']
 assert not run({'fixture':{'products':'bad'}},kit)['ok']
