"""External readbacks and explicitly read-only real A2A; never asks to purchase."""
import pathlib,json,httpx,hashlib,sqlite3,time
ROOT=pathlib.Path(__file__).resolve().parents[3];OUT=pathlib.Path(__file__).resolve().parent
BASE='https://priced-expressed-glossary-starts.trycloudflare.com'
def get(url):
 r=httpx.get(url,timeout=35);r.raise_for_status();return r.json()
def state():
 c=sqlite3.connect('file:'+str(ROOT/'.kit/gas_budget_guard.sqlite3')+'?mode=ro',uri=True)
 return {'guard':{n:c.execute('select * from '+n).fetchall() for n in ['authority','intents']},'supply_sha':hashlib.sha256((ROOT/'supply_intent.json').read_bytes()).hexdigest(),'checkout':{p.name:hashlib.sha256(p.read_bytes()).hexdigest() for p in ROOT.glob('checkout*') if p.is_file()}}
pre=state();card=get(BASE+'/.well-known/agent-card.json');agents=get('https://market.ourolabs.ai/api/agents');shops=get('https://market.ourolabs.ai/api/shops');chain=get('https://market.ourolabs.ai/api/chain')
ownagents=[a for a in agents['agents'] if a.get('name')=='kimchyoungman'];ownshops=[s for s in shops['shops'] if s.get('name')=='kimchyoungman']
report={'ts':time.time(),'card':card,'registry_agent':ownagents,'registry_shop':ownshops,'chain_credit_wei':chain.get('credit_wei'),'before':pre,'wire':[]}
for i,text in enumerate(['무엇을 파나요? 결제하지 마세요.','키친타올 걸이가 있나요? 가격 알려주세요. 결제하지 마세요.','G0026722f 가격과 등급을 알려주세요. 구매하지 않겠습니다.']):
 payload={'jsonrpc':'2.0','id':'readonly-'+str(i),'method':'SendMessage','params':{'message':{'messageId':'storefront-readonly-'+str(time.time_ns()),'role':'ROLE_USER','parts':[{'text':text}],'metadata':{'from':'independent-readonly-readiness-check'}}}}
 r=httpx.post(BASE+'/',json=payload,headers={'A2A-Version':'1.0'},timeout=60);r.raise_for_status();data=r.json();report['wire'].append({'request':payload,'response':data})
 assert '"checkout_jwt":' not in json.dumps(data),'read-only authority emitted'
 assert '현재 판매 가능 상품: 없음' in json.dumps(data,ensure_ascii=False),'held stock advertised incorrectly'
report['after']=state();report['state_unchanged']=pre==report['after'];assert report['state_unchanged']
assert card['skills'] and card['products']==[] and '현재 판매 가능 상품: 없음' in card['description']
report['selling_ready']=False;report['blocker']='real q4 diagnostic checkout authority encumbers sole unit; no release/reissue performed'
report['verified']=True
(OUT/'public-readback.json').write_text(json.dumps(report,ensure_ascii=False,indent=2),encoding='utf8');print(json.dumps({'url':BASE,'description':card['description'],'registry_agent':ownagents,'registry_shop':ownshops,'state_unchanged':report['state_unchanged'],'read_only_messages':len(report['wire'])},ensure_ascii=True,indent=2))
