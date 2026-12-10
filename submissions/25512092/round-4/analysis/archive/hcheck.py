import sys,time,importlib.util,os,tempfile,json
spec=importlib.util.spec_from_file_location("h",sys.argv[1]); h=importlib.util.module_from_spec(spec); spec.loader.exec_module(h)
class K:
    testing=True; shop_url='https://x'
    def sign_jwt(self,p,r): return 'JWT:'+p['unit']+':'+str(p['price'])
os.chdir(tempfile.mkdtemp()); t=time.time()
inv=[dict(unit='a1',sku='P',name='국내산 시금치 1kg',category='식품>야채/과일>신선야채',grade='C',cost=4600,list_price=10900,expires_at=t+5*3600),
     dict(unit='a2',sku='P',name='국내산 시금치 1kg',category='식품>야채/과일>신선야채',grade='B',cost=4600,list_price=10900,expires_at=t+60*3600),
     dict(unit='a3',sku='A',name='제철과일 사과 가정용 2kg',category='식품>야채/과일>과일',grade='A',cost=5000,list_price=12900,expires_at=t+50*3600),
     dict(unit='a4',sku='E',name='한계란 유정란 20구',category='식품>계란/유제품>계란',grade='B',cost=6000,list_price=14900,expires_at=t+90*3600)]
for txt in ['시금치 있나요?','사과랑 계란 있어요','계란 주세요','취소할게요','안녕하세요']:
    r=h.run(dict(claimed_from='Z',text=txt,_inventory=inv),K()); print(txt,'->',r.get('defer') or (r.get('data'),r.get('reply')))
print(json.load(open('test_state.json'))['reserved'])
