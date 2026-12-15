"""Isolated actual-source fixtures. NO market access, tokens, or payments."""
import pathlib, json, hashlib, os, tempfile, types, copy, datetime
ROOT=pathlib.Path(__file__).resolve().parents[2]
OUT=ROOT/'evaluation/sales-readiness'/('final-'+datetime.datetime.now().strftime('%Y%m%dT%H%M%S'))
OUT.mkdir()
p=ROOT/'tools/safe_supply_one/logic.py'; source=p.read_text(encoding='utf8')
(OUT/'supply-source.py').write_text(source,encoding='utf8')
quote={'quote':'fixture-quote-id','total':2569,'goods':2569,'storage':0,'pay':{'to':'0x'+'12'*20,'wei':2569*10**15,'data':'0x'},'units':[{'sku':'G0026722f','unit':'fixture-unit','grade':'B','cert':'fixture-certificate'}]}
class Response:
 def __init__(self,body,status=200): self.body=body; self.status_code=status
 def json(self): return copy.deepcopy(self.body)
def case(mode):
 ns={}; exec(compile(source,str(p),'exec'),ns); calls=[]; pays=[]; received=False
 q=copy.deepcopy(quote)
 if mode=='string_wei':q['pay']['wei']=str(q['pay']['wei'])
 if mode=='bad_total':q['total']=True
 if mode=='two_units':q['units']*=2
 if mode=='wrong_sku':q['units'][0]['sku']='WRONG'
 if mode=='bad_to':q['pay']['to']='0x'+'zz'*20
 if mode=='bad_data':q['pay']['data']='0xzz'
 if mode=='bool_wei':q['pay']['wei']=True
 if mode=='float_total':q['total']=2569.0
 if mode=='string_total':q['total']='2569'
 if mode=='wei_leading_zero':q['pay']['wei']='02569000000000000000'
 if mode=='wei_plus':q['pay']['wei']='+2569000000000000000'
 if mode=='wei_space':q['pay']['wei']=' 2569000000000000000'
 if mode=='wei_float':q['pay']['wei']=float(q['pay']['wei'])
 if mode=='over_cap':q['total']=20001; q['pay']['wei']=q['total']*10**15
 def get(url,**kw):
  calls.append(('GET',url))
  if url.endswith('/api/chain'):return Response({'credit_wei':10**15})
  if url.endswith('/api/inventory'):return Response({'units':quote['units'] if received or mode=='existing_stock' else []})
  return Response({'error':'fixture rejects nonexistent endpoint'},404)
 def post(url,json=None,**kw):
  nonlocal received
  calls.append(('POST',url,copy.deepcopy(json)))
  assert url.endswith('/api/supply')
  if 'sku' in json: assert json=={'sku':'G0026722f','qty':1}; return Response(q,402)
  assert json=={'quote':'fixture-quote-id','tx_hash':'0x'+'ab'*32},json
  received=True;return Response({'total':2569,'units':quote['units']})
 def pay(to,wei,data,role=None,**kw):
  assert role=='shop'; assert to==quote['pay']['to'] and int(wei)==quote['pay']['wei'] and data=='0x'
  intent=json.loads(pathlib.Path('supply_intent.json').read_text())
  assert intent.get('state') in ('PAYMENT_PENDING','PENDING','PREINTENT'),intent
  pays.append((to,str(wei),data,role));return '0x'+'ab'*32
 ns['httpx']=types.SimpleNamespace(get=get,post=post)
 kit=types.SimpleNamespace(market='https://fixture.invalid',token=lambda role:'fixture-only',pay=pay)
 args={'sku':'G0026722f','execute':True,'go':True,'mandate_id':'sales-one-unit-20261124-v1','max_tokrw':20}
 prev=os.getcwd()
 with tempfile.TemporaryDirectory(dir=OUT) as td:
  os.chdir(td)
  try:
   try:
    result=ns['run'](args,kit)
    again=ns['run'](args,kit) if result.get('ok') else None
    return {'result':result,'retry':again,'pay_count':len(pays),'calls':calls,'passed':(result.get('ok') is True and len(pays)==1 and not again.get('ok')) if mode in ('normal','string_wei') else (len(pays)==0 and result.get('ok') is not True)}
   except Exception as e:return {'error':type(e).__name__+': '+str(e),'pay_count':len(pays),'calls':calls,'passed':False}
  finally:os.chdir(prev)
report={'source_sha256':hashlib.sha256(source.encode()).hexdigest(),'fixture_only':True,'cases':{m:case(m) for m in ('normal','string_wei','bad_total','two_units','wrong_sku','over_cap','existing_stock','bad_to','bad_data','bool_wei','float_total','string_total','wei_leading_zero','wei_plus','wei_space','wei_float')}}
report['all_passed']=all(x['passed'] for x in report['cases'].values())
(OUT/'supply-independent.json').write_text(json.dumps(report,indent=2),encoding='utf8')
print(json.dumps({'out':str(OUT),'source_sha256':report['source_sha256'],'all_passed':report['all_passed'],'cases':report['cases']},indent=2))
