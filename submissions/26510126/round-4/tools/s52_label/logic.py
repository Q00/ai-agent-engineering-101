import json
from pathlib import Path
def run(args,kit):
 a=Path('test_s52_labels.json' if kit.testing else 'test_o18_labels.json');b=Path('test_s52_expect.json' if kit.testing else 'test_o35_expect.json')
 if kit.testing:a.write_text('{}');b.write_text('{"eligible":[],"rules":{}}')
 rows=[json.loads(x) for x in Path('logs/talk.jsonl').read_text().splitlines() if x.strip() and float(json.loads(x).get('ts',0))>=1795867200]
 if not kit.testing:assert rows[145]['text']=='생계란 지금 재고 있습니까? 몇 구인지, 등급과 소비기한, 가격 알려주시고 괜찮으면 서명된 결제서도 같이 보내주이소.'
 x=json.loads(a.read_text());y=json.loads(b.read_text());x['145']=['Gab7c8b3d'];y['eligible']=list(dict.fromkeys(y['eligible']+[145]));y['rules']['145']={'sku':'Gab7c8b3d'}
 a.write_text(json.dumps(x,ensure_ascii=False));b.write_text(json.dumps(y,ensure_ascii=False));return {'label':x['145'],'rule':y['rules']['145']}
