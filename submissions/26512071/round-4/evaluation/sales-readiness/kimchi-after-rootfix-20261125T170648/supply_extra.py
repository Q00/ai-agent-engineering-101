"""Isolated real-path procurement acceptance. No live Kit/auth/wallet/network."""
import copy,os,json,pathlib,tempfile,types,time,importlib.util
from unittest.mock import patch
ROOT=pathlib.Path(__file__).resolve().parents[3]
OUT=pathlib.Path(__file__).resolve().parent
import httpx
SOURCE=(ROOT/'tools/safe_supply_kimchi/logic.py').read_text(encoding='utf-8-sig')
TX='0x'+'ab'*32
SKU='G02f9f99c'
class Response:
 def __init__(self,status,data):self.status_code=status;self.data=data
 def json(self):return copy.deepcopy(self.data)
def case(mode):
 ns={'__file__':str(ROOT/'tools/safe_supply_kimchi/logic.py')};exec(compile(SOURCE,ns['__file__'],'exec'),ns)
 calls=[];confirmed=[];now=int(time.time())
 old={'unit':'OLD-HOLDER','sku':'G0026722f','grade':'A'}
 unit={'unit':'FIXTURE-FOOD','sku':SKU,'grade':'A','kind':'food','expires_at':now+36000}
 unit['cert']={'cert':{'unit':unit['unit'],'sku':SKU,'shop':'kimchyoungman','kind':'food','supplied_at':now,'expires_at':unit['expires_at'],'grade':'A'},'sig':'synthetic-market-cert'}
 q={'quote':'real-schema-string-ID','total':10000,'goods':9800,'storage':200,'pay':{'to':'0x'+'12'*20,'wei':str(10000*10**15),'data':'0xabcd'},'units':[unit]}
 if mode=='wei_mismatch':q['pay']['wei']=str(9999*10**15)
 if mode=='wrong_sku':q['units'][0]['sku']='G99999999'
 if mode=='two_units':q['units'].append(copy.deepcopy(unit))
 if mode=='expired':q['units'][0]['expires_at']=now-1
 if mode=='missing_goods':del q['goods']
 if mode=='negative_storage':q['goods']=10200;q['storage']=-200
 if mode=='wrong_total':q['total']=10001;q['pay']['wei']=str(10001*10**15)
 def get(url,**kw):
  if url.endswith('/api/chain'):return Response(503 if mode=='chain503' else 200,{'credit_wei':True if mode=='credit_bool' else 10**15})
  if url.endswith('/api/inventory'):return Response(503 if mode=='inventory503' else 200,{} if mode=='inventory_schema' else {'units':[old]+([unit] if confirmed else [])})
  raise AssertionError('Unknown GET '+url)
 def post(url,**kw):
  assert url=='https://fixture.invalid/api/supply';body=kw['json']
  if 'sku' in body:
   assert body=={'sku':SKU,'qty':1};return Response(402,q)
  assert body=={'quote':'real-schema-string-ID','tx_hash':TX};confirmed.append(body);return Response(200,{'ok':True,'units':[unit]})
 def pay(to,wei,data,role=None):
  assert role=='shop';assert (to,wei,data)==(q['pay']['to'],int(q['pay']['wei']),q['pay']['data'])
  st=json.loads(pathlib.Path('kimchi_supply_intent.json').read_text());assert st['state']=='PAYMENT_PENDING'
  calls.append((to,wei,data))
  if mode=='unknown':raise TimeoutError('synthetic broadcast unknown')
  return TX
 kit=types.SimpleNamespace(testing=False,name='kimchyoungman',market='https://fixture.invalid',token=lambda r:'synthetic',pay=pay)
 a={'sku':SKU,'qty':1,'execute':True,'go':True,'mandate_id':'kimchi-one-unit-20261125-v1','max_tokrw':20}
 if mode=='qty_bool':a['qty']=True
 if mode=='qty_float':a['qty']=1.0
 cwd=os.getcwd()
 with tempfile.TemporaryDirectory(dir=OUT) as td:
  # The wrapper must be able to read only its pinned own source from the fixture.
  dest=pathlib.Path(td)/'tools/safe_supply_one';dest.mkdir(parents=True)
  import shutil;shutil.copyfile(ROOT/'tools/safe_supply_one/logic.py',dest/'logic.py')
  os.chdir(td)
  try:
   with patch.object(httpx,'get',get),patch.object(httpx,'post',post):
    result=ns['run'](a,kit)
    if mode=='normal':
     assert result.get('ok') is True and result.get('state')=='SETTLED',result
     assert len(calls)==len(confirmed)==1
     second=ns['run'](a,kit);assert second.get('ok') is not True and len(calls)==1,second
    elif mode=='unknown':
     assert result.get('ok') is not True and len(calls)==1,result
     second=ns['run'](a,kit);assert second.get('ok') is not True and len(calls)==1,second
    else:assert result.get('ok') is not True and not calls,result
    assert not pathlib.Path('supply_intent.json').exists()
   return {'passed':True,'payments':len(calls),'confirmations':len(confirmed)}
  except Exception as e:return {'passed':False,'error':str(e),'payments':len(calls)}
  finally:os.chdir(cwd)
modes=['normal','qty_bool','qty_float','wei_mismatch','wrong_sku','two_units','expired','wrong_total','unknown','missing_goods','negative_storage','chain503','credit_bool','inventory503','inventory_schema']
r={m:case(m) for m in modes};print(json.dumps(r,indent=2));(OUT/'supply-acceptance.json').write_text(json.dumps(r,indent=2))