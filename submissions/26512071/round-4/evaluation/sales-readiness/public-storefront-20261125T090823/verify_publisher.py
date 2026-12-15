import pathlib,os,tempfile,json,types,copy,hashlib
ROOT=pathlib.Path(__file__).resolve().parents[3];OUT=pathlib.Path(__file__).resolve().parent
p=ROOT/'tools/publish_shop_card/logic.py';ns={};exec(compile(p.read_text(encoding='utf-8-sig'),str(p),'exec'),ns)
u=json.loads((ROOT/'supply_intent.json').read_text())['result']['units'][0]
class R:
 status_code=200
 def __init__(self,x):self.x=x
 def json(self):return copy.deepcopy(self.x)
def get(url,**kw):
 if url.endswith('/api/inventory'):return R({'units':[u]})
 if url.endswith('/api/chain'):return R({'credit_wei':'1000000000000000'})
 raise AssertionError(url)
ns['httpx']=types.SimpleNamespace(get=get)
k=types.SimpleNamespace(testing=False,market='https://fixture.invalid',token=lambda r:'fixture')
report={'fixture_only':True,'raw_sha256':hashlib.sha256(p.read_bytes()).hexdigest(),'cases':{}}
for mode in ['available','signed','unknown','corrupt']:
 prev=os.getcwd()
 try:
  with tempfile.TemporaryDirectory(dir=OUT,delete=False) as td:
   os.chdir(td)
   if mode in ['signed','unknown']:pathlib.Path('checkout_state_v3.json').write_text(json.dumps({'schema':'checkout-state-v3','reservations':{'T':{'unit':u['unit'],'state':mode.upper()}}}))
   if mode=='corrupt':pathlib.Path('checkout_state_v3.json').write_text('{bad')
   result=ns['run']({},k)
   if mode=='corrupt':assert result.get('ok') is False
   else:
    card=json.loads(pathlib.Path('card.json').read_text(encoding='utf8'))
    assert len(card['products'])==(1 if mode=='available' else 0)
    if mode=='available':assert card['products'][0]['price_tokrw']=='4.5' and u['sku'] in card['description']
   report['cases'][mode]={'passed':True,'result':result}
 except Exception as e:report['cases'][mode]={'passed':False,'error':str(e)}
 finally:os.chdir(prev)
report['passed']=all(x['passed'] for x in report['cases'].values());(OUT/'publisher-verification.json').write_text(json.dumps(report,indent=2));print(json.dumps(report,indent=2))
