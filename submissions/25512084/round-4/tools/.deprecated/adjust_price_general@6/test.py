def test(run,kit):
 f=run.__globals__['transform'];rows=run.__globals__['rows'];sku='g00b8acf0';src="GRADE_CAP={\n ('g00b8acf0','b'):3400,('g00b8acf0','A'):4300,('g0746760c','c'):2000\n} # 가격표\nGRADE_CAP={(k[0].lower(),k[1].upper()):v for k,v in GRADE_CAP.items()}\n";u={'unit':'u-1','sku':'G00b8acf0','grade':'B','expires_at':150,'list_price':5400}
 assert list(rows({'items':[u,{'sku':sku}]}))==[u]
 new,old=f(src,sku,'B',3250,[u],100);ns={};exec(new,ns);assert old==3400;assert ns['GRADE_CAP']=={(sku,'B'):3250,(sku,'A'):4300,('g0746760c','C'):2000};assert '# 가격표' in new;assert f(new,sku,'B',3250,[u],100)[0]==new
 assert f(src,sku,'B',213,[u],100)[0]!=src
 for price,us in [(212,[u]),(6000,[u]),(3200,[dict(u,expires_at=99)]),(3200,[dict(u,grade='A')]),(3200,[])]:
  try:f(src,sku,'B',price,us,100)
  except ValueError:continue
  raise AssertionError((price,us))