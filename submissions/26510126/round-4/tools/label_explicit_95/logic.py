import json
from pathlib import Path
def run(args,kit):
 a=Path('test_label95_labels.json' if kit.testing else 'test_o18_labels.json'); b=Path('test_label95_expect.json' if kit.testing else 'test_o35_expect.json')
 if kit.testing:a.write_text('{}');b.write_text('{"eligible":[],"rules":{}}')
 rows=[json.loads(x) for x in Path('logs/talk.jsonl').read_text().splitlines() if x.strip() and float(json.loads(x).get('ts',0))>=1795867200]
 t=rows[95]['text'];assert 'G045659e8' in t and '손질 가자미 특대 4~6미 1.4kg내외' in t and '결제서 부탁' in t
 x=json.loads(a.read_text());y=json.loads(b.read_text());x['95']=['G045659e8'];y['eligible']=list(dict.fromkeys(y['eligible']+[95]));y['rules']['95']={'sku':'G045659e8'}
 a.write_text(json.dumps(x,ensure_ascii=False));b.write_text(json.dumps(y,ensure_ascii=False));return {'row':95,'label':x['95']}
