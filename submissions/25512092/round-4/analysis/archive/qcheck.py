import sys,time,importlib.util,os,json,tempfile
spec=importlib.util.spec_from_file_location("q",sys.argv[1]); q=importlib.util.module_from_spec(spec); spec.loader.exec_module(q)
class K: testing=True
os.chdir(tempfile.mkdtemp())
t=time.time()
inv=[dict(unit='a1',sku='R',name='라면',category='식품>라면',grade='A',cost=1000,list_price=3000,expires_at=t+9e5),
     dict(unit='a2',sku='P',name='시금치',category='신선야채',grade='B',cost=4000,list_price=10900,expires_at=t+9e5),
     dict(unit='a3',sku='P',name='시금치',category='신선야채',grade='C',cost=4000,list_price=10900,expires_at=t+3e4),
     dict(unit='a4',sku='W',name='생수',category='생수',grade='A',cost=2000,list_price=5000)]
for qq in ['시금치','라면','생수','우유','']:
    r=q.run(dict(customer_key='Z',query=qq,_inventory=inv),K()); print(qq,'->',r.get('ok'),r.get('price'),r.get('say'))
print(json.load(open('test_state.json')))
