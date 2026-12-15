from pathlib import Path
import json,hashlib,types,tempfile,os,shutil,urllib.request,uuid,datetime,base64
HERE=Path(__file__).resolve().parent;ROOT=HERE.parents[2]
# Independent manifest/raw receipt verification and immutable dependency snapshots.
manifest={}
for name in ['shop_checkout_status','publish_shop_card','shop_customer_gateway','existing_offer_validate']:
 folder=ROOT/'tools'/name;receipt=json.loads((folder/'forge.json').read_text())
 actual={f:hashlib.sha256((folder/f).read_bytes()).hexdigest() for f in receipt['sha256']}
 assert actual==receipt['sha256']
 dest=HERE/'deployed-source'/name;shutil.copytree(folder,dest,dirs_exist_ok=True)
 manifest[name]={'version':receipt['version'],'sha256':actual}
for ver in [22,26]:
 p=ROOT/f'tools/.deprecated/shop_checkout_status@{ver}'
 shutil.copytree(p,HERE/'deployed-source'/f'shop_checkout_status@{ver}',dirs_exist_ok=True)
# Publisher mismatch rejects changed executable before any card write/network.
ns={};p=ROOT/'tools/publish_shop_card/logic.py';exec(compile(p.read_bytes(),str(p),'exec'),ns)
prev=Path.cwd()
with tempfile.TemporaryDirectory(dir=HERE) as td:
 os.chdir(td)
 try:
  f=Path('tools/shop_checkout_status/logic.py');f.parent.mkdir(parents=True);f.write_text('raise Exception("tampered")')
  r=ns['run']({},types.SimpleNamespace(testing=False));assert r.get('error')=='gateway_sha_mismatch';assert not Path('card.json').exists()
 finally:os.chdir(prev)
# Continue the exact busy diagnostic task, without another purchase-looking word.
base='https://priced-expressed-glossary-starts.trycloudflare.com'
prior=json.loads((HERE/'public-summary.json').read_text(encoding='utf8'))['results'][0]
task=prior['response']['result']['task'];ident='diagnostic-routing-followup-'+uuid.uuid4().hex
body={'jsonrpc':'2.0','id':ident,'method':'SendMessage','params':{'message':{'messageId':ident,'taskId':task['id'],'contextId':task['contextId'],'role':'ROLE_USER','parts':[{'text':'총각김치 2kg 재고와 가격만 문의합니다.'}]}}}
req=urllib.request.Request(base+'/',data=json.dumps(body,ensure_ascii=False).encode(),headers={'Content-Type':'application/json','A2A-Version':'1.0'})
with urllib.request.urlopen(req,timeout=100) as resp:out=json.load(resp)
(HERE/'kimchi-followup.json').write_text(json.dumps({'body':body,'response':out},ensure_ascii=False,indent=2),encoding='utf8')
reply=' '.join(x.get('text','') for x in out['result']['task']['status']['message']['parts'])
assert '재고' in reply and '없' in reply and 'G0026722f' not in reply
# Isolated fixture JWT is authentic ephemeral crypto, never the live authority.
from eth_account import Account
from eth_account.messages import encode_defunct
fixture=next(HERE.glob('gateway-fixture-*/race/fixtureoffer.json'))
offer=json.loads(fixture.read_text());h,b,s=offer['jwt'].split('.');sig=base64.urlsafe_b64decode(s+'='*((-len(s))%4))
recovered=Account.recover_message(encode_defunct(text=h+'.'+b),signature=sig)
summary={'manifest':manifest,'publisher_tamper_rejected':True,'kimchi_followup_reply':reply,'fixture_jwt_crypto_recovered':recovered,'no_real_signer_used':True}
(HERE/'verified.json').write_text(json.dumps(summary,ensure_ascii=False,indent=2),encoding='utf8');print(json.dumps(summary,ensure_ascii=False))
