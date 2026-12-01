import json
from pathlib import Path
def run(args,kit):
 p=Path('test_o35_expect.json');d=json.loads(p.read_text());d['eligible'].append(151);d['rules']['151']={'sku':'G0746760c'};p.write_text(json.dumps(d,ensure_ascii=False));q=Path('test_o18_labels.json');e=json.loads(q.read_text());return {'expect':d['rules']['151'],'label_structure':str(e)[:350]}
