"""Final public containment readback, not a readiness or paid-sale claim."""
import pathlib,json,hashlib,sqlite3,httpx,time,shutil
ROOT=pathlib.Path(__file__).resolve().parents[3];OUT=pathlib.Path(__file__).resolve().parent
BASE='https://priced-expressed-glossary-starts.trycloudflare.com'
c=httpx.Client(timeout=60)
baseline=json.loads((OUT/'baseline.json').read_text())
card=c.get(BASE+'/.well-known/agent-card.json');card.raise_for_status();card=card.json()
report={'ready':False,'rules_compatible':True,'blocker':'official generated implementation failed independent regression tests after bounded repair attempts','public_card':card,'wire':[],'sources':{}}
for i,text in enumerate(['어떤 상품을 판매하나요?','키친타올 걸이 가격을 알려주세요','G0026722f 가격만 알려줘 결제 안함']):
 payload={'jsonrpc':'2.0','id':'readonly-'+str(i),'method':'SendMessage','params':{'message':{'messageId':'existing-offer-readonly-'+str(time.time_ns()),'role':'ROLE_USER','parts':[{'text':text}],'metadata':{'from':'independent-readonly-verification'}}}}
 r=c.post(BASE+'/',json=payload,headers={'A2A-Version':'1.0'});r.raise_for_status();data=r.json();assert 'checkout_jwt' not in json.dumps(data)
 assert '판매' in json.dumps(data,ensure_ascii=False)
 report['wire'].append({'request':payload,'response':data})
for name in ['shop_checkout_status','publish_shop_card','existing_offer_validate','local_offer_read']:
 d=ROOT/'tools'/name;receipt=json.loads((d/'forge.json').read_text());hashes={f:hashlib.sha256((d/f).read_bytes()).hexdigest() for f in receipt['sha256']}
 assert hashes==receipt['sha256'];dest=OUT/'final-source'/name;dest.mkdir(parents=True,exist_ok=True)
 for f in ['logic.py','permission.yml','test.py','forge.json']:shutil.copy2(d/f,dest/f)
 report['sources'][name]={'receipt':receipt,'hashes_match':True,'permission':(d/'permission.yml').read_text(encoding='utf-8')}
checks={f:hashlib.sha256((ROOT/f).read_bytes()).hexdigest()==h for f,h in baseline['files'].items()}
con=sqlite3.connect('file:'+str(ROOT/'.kit/gas_budget_guard.sqlite3')+'?mode=ro',uri=True)
ledgerhash=hashlib.sha256(('\n'.join(con.iterdump())).encode()).hexdigest()
report['financial_and_authority']={'original_files_unchanged':checks,'financial_guard_dump_unchanged':ledgerhash==baseline['ledger_dump_hash'],'adoption_claim_absent':not (ROOT/'adoption_claim.json').exists(),'ledger_row_counts':{n:con.execute('select count(*) from '+n).fetchone()[0] for n in ['authority','intents']}}
report['contained']=card.get('products')==[] and '전달 게이트 검증 실패로 판매 일시 중지' in card.get('description','')
(OUT/'final-readback.json').write_text(json.dumps(report,ensure_ascii=False,indent=2),encoding='utf-8')
print(json.dumps({'checks':checks,'ledger_unchanged':ledgerhash==baseline['ledger_dump_hash'],'claim_absent':report['financial_and_authority']['adoption_claim_absent'],'contained':report['contained'],'card_products':card.get('products'),'description':card.get('description')},ensure_ascii=True))
assert all(checks.values()) and ledgerhash==baseline['ledger_dump_hash'] and report['financial_and_authority']['adoption_claim_absent'] and report['contained']
report['description_caveat']='Publisher appended suspension notice but retained prior product text in description; products list is empty and actual A2A handler rejects all purchases.'
(OUT/'final-readback.json').write_text(json.dumps(report,ensure_ascii=False,indent=2),encoding='utf-8')
print(json.dumps({'ready':False,'contained':report['contained'],'readonly_messages':len(report['wire']),'authority_and_guard':report['financial_and_authority'],'versions':{n:x['receipt']['version'] for n,x in report['sources'].items()},'description':card['description']},ensure_ascii=True,indent=2))
