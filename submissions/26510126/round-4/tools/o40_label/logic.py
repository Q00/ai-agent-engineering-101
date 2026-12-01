import json
from pathlib import Path
def run(args,kit):
 p=Path('test_o18_labels.json');d=json.loads(p.read_text());d['151']=['G0746760c'];p.write_text(json.dumps(d,ensure_ascii=False));return d['151']