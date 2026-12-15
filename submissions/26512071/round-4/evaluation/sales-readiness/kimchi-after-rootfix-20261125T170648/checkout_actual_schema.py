"""Independent fake-only test; no supplied Kit, real network or real keys."""
import pathlib,os,json,time,copy,types,tempfile,hashlib,base64
from eth_account import Account
from eth_account.messages import encode_defunct
ROOT=pathlib.Path(__file__).resolve().parents[3];OUT=pathlib.Path(__file__).resolve().parent
P=ROOT/'tools/kimchi_customer_checkout/logic.py'; source=P.read_text(encoding='utf8');key=Account.create()
def canon(x):return json.dumps(x,sort_keys=True,separators=(',',':')).encode()
def b64(x):return base64.urlsafe_b64encode(x).decode().rstrip('=')
def case(mode):
 ns={};exec(compile(source,str(P),'exec'),ns); now=int(time.time());signs=[]
 u={'unit':'FIXTURE-KIMCHI','sku':'G02f9f99c','list_price':14500,'cost':9000,'kind':'food','grade':'C','expires_at':float(now+3600)}
 u['cert']={'cert':{'unit':u['unit'],'sku':u['sku'],'shop':'kimchyoungman','kind':'food','supplied_at':now-10,'expires_at':u['expires_at'],'grade':None},'sig':'fixture-only-certificate'}
 if mode=='expired':u['expires_at']=now-1
 if mode=='no_sig':del u['cert']['sig']
 class R:
  status_code=503 if mode=='http503' else 200
  def __init__(self,x):self.x=x
  def json(self):return copy.deepcopy(self.x)
 def get(url,**kw):
  if url=='https://fixture.invalid/api/inventory':return R({'units':[u]})
  if url=='https://fixture.invalid/api/catalog':return R([{'sku':u['sku'],'list_price':14500}])
  raise AssertionError('unknown route')
 ns['httpx']=types.SimpleNamespace(get=get)
 def sign(p,role):
  assert role=='shop';st=json.loads(pathlib.Path('kimchi_checkout_state_v1.json').read_text());assert st['reservations']['fixture-task']['state']=='RESERVED'
  assert set(p)==set('id shop shop_url item price task currency iat unit cert claim warranty_hours'.split())
  assert p['item']==u['sku'] and p['unit']==u['unit'] and p['cert']==u['cert'] and p['claim']=='C' and p['price']==14500
  msg=b64(canon({'alg':'EIP191','typ':'JWT'}))+'.'+b64(canon(p));sig=key.sign_message(encode_defunct(text=msg)).signature;token=msg+'.'+b64(sig);signs.append(token);return token
 kit=types.SimpleNamespace(testing=False,name='kimchyoungman',market='https://fixture.invalid',shop_url='https://fixture.invalid/shop',token=lambda role:'fixture',sign_jwt=sign)
 a={'task_id':'fixture-task','data':{'sku':'G02f9f99c','qty':1,'price':14500,'claim':'C','grade':'C'}}
 if mode=='claim':a['data']['claim']='A'
 if mode=='qty_bool':a['data']['qty']=True
 if mode=='qty_float':a['data']['qty']=1.0
 if mode=='use_within':a['data']['use_within_hours']=2
 if mode=='wrong_sku':a['data']['sku']='G00000000'
 previous=os.getcwd()
 with tempfile.TemporaryDirectory(dir=OUT) as td:
  os.chdir(td)
  try:
   if mode=='corrupt':pathlib.Path('kimchi_checkout_state_v1.json').write_text('{}')
   r=ns['run'](a,kit)
   if mode in ('normal','retry_price','retry_claim','retry_grade','retry_expired'):
    assert r.get('state')=='completed',r
    h,p,s=r['data']['checkout_jwt'].split('.');assert Account.recover_message(encode_defunct(text=h+'.'+p),signature=base64.urlsafe_b64decode(s+'='*((-len(s))%4)))==key.address
    if mode=='normal':
     assert ns['run'](a,kit)==r
     assert ns['run'](dict(a,task_id='competing'),kit).get('state')!='completed'
    else:
     if mode=='retry_expired':u['expires_at']=now-1
     else:a['data'][mode.removeprefix('retry_')]=14501 if mode=='retry_price' else 'A'
     assert ns['run'](a,kit).get('state')!='completed','changed retry accepted'
    assert len(signs)==1
   else:assert r.get('state')!='completed' and not signs,r
   return {'passed':True,'state':r.get('state'),'reason':r.get('reason'),'sign_count':len(signs)}
  except Exception as e:return {'passed':False,'error':str(e),'sign_count':len(signs)}
  finally:os.chdir(previous)
modes=['normal','retry_price','retry_claim','retry_grade','retry_expired','claim','qty_bool','qty_float','use_within','expired','no_sig','http503','wrong_sku','corrupt']
r={'source_sha256':hashlib.sha256(P.read_bytes()).hexdigest(),'fixture_only':True,'cases':{m:case(m) for m in modes}};r['all_passed']=all(c['passed'] for c in r['cases'].values());dest=OUT/('checkout-'+r['source_sha256'][:12]+'.json');dest.write_text(json.dumps(r,indent=2));print(json.dumps(r,indent=2))