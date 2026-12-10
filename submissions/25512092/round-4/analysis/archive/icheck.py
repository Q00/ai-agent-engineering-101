import sys,time,importlib.util,os,tempfile
spec=importlib.util.spec_from_file_location("q",sys.argv[1]); q=importlib.util.module_from_spec(spec); spec.loader.exec_module(q)
class K: testing=True; name='choo-chu'
os.chdir(tempfile.mkdtemp()); t=time.time()
inv=[dict(unit='a%d'%i,sku='S%d'%i,name=nm,category=c,grade=g,cost=cost,list_price=lp,expires_at=t+hh*3600) for i,(nm,c,g,cost,lp,hh) in enumerate([
 ('당일수확 GAP인증 쌈채소 모듬 4종 1kg','신선야채','C',5000,14000,5),('국내산 시금치 1kg','신선야채','B',4600,10900,10),('제철과일 사과 가정용 2kg (14-16과)','과일','A',5000,12900,20),
 ('국내산 부추 1kg','신선야채','C',4000,9900,22),('[반찬천국] 취나물','나물','A',1900,4900,90),('Fresh 한끼해줘 1+등급란 40구 특란','계란','B',9000,19900,60),('2026년 햅쌀 5kg','곡물','A',11000,26900,400)])]
r=q.run(dict(_inventory=inv),K()); print(r['chars'],r['description'])
