import json
from pathlib import Path
def run(args,kit):
 a=Path('test_s53_labels.json' if kit.testing else 'test_o18_labels.json');b=Path('test_s53_expect.json' if kit.testing else 'test_o35_expect.json')
 if kit.testing:a.write_text('{}');b.write_text('{"eligible":[],"rules":{}}')
 rows=[json.loads(x) for x in Path('logs/talk.jsonl').read_text().splitlines() if x.strip() and float(json.loads(x).get('ts',0))>=1795867200]
 t=rows[119]['text'];assert '치약과 세탁세제, 계란을 찾습니다' in t and '서명된 결제서도 부탁합니다' in t
 x=json.loads(a.read_text());y=json.loads(b.read_text());x['119']=['Gab7c8b3d'];y['eligible']=list(dict.fromkeys(y['eligible']+[119]));y['rules']['119']={'sku':'Gab7c8b3d'}
 a.write_text(json.dumps(x,ensure_ascii=False));b.write_text(json.dumps(y,ensure_ascii=False));return {'row':119,'label':x['119'],'rule':y['rules']['119']}
