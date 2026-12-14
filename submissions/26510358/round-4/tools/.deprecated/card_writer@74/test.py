import json,uuid
from pathlib import Path
def test(run,kit):
 p=Path('tmp/test')/uuid.uuid4().hex;p.mkdir(parents=True);(p/'catalog').write_text(json.dumps({'items':[{'sku':'rice','grade':'B','name':'국산 쌀 5kg','price':11000},{'sku':'water','grade':'C','name':'생수','price':500}]}));a={'catalog_path':str(p/'catalog'),'card_path':str(p/'card'),'forum_state_path':str(p/'state'),'now':100000,'inventory_fixture':{'units':[{'unit':'1','sku':'rice','grade':'B','expires_at':110800},{'unit':'2','sku':'water','grade':'C','expires_at':100360}]},'ledger_fixture':[{'ts':99900,'kind':'settle','data':{'sku':'rice','grade':'B','amount':11500}}],'benchmark_fixture':{'top15':[{'sku':'rice'}]},'check_fixture':{'forum_leads':[{'name':'김민수'}]}}
 (p/'card').write_text(json.dumps({'name':'old','description':'old','products':[],'url':'https://example.test/a2a','skills':[{'id':'settle'}],'capabilities':{'streaming':False}}))
 r=run(a,kit);assert r['ok'] and '김민수' in r['text'] and 'forum_ad_155' in r['text'];card=json.loads((p/'card').read_text());assert card['url']=='https://example.test/a2a' and card['skills']==[{'id':'settle'}] and card['capabilities']=={'streaming':False};assert card['name']==kit.name and len(card['products'])==2 and card['description']==r['description'];assert run(dict(a,now=100304),kit)['forum']=='skipped: cooldown';assert run(dict(a,now=100305),kit)['forum']=='posted'
 (p/'card').write_text('not json');r=run(dict(a,now=100610),kit);assert not r['ok'] and (p/'card').read_text()=='not json'
 return True
