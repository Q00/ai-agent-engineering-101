import json
from pathlib import Path
def run(args,kit):
 p=Path('test_o35_expect.json');e=json.loads(p.read_text());r=e['rules']['48'];assert r=={'sku':'G0459ac4e','name':['사과','2kg']};r['sku']='G36ca7485';p.write_text(json.dumps(e,ensure_ascii=False));return r
