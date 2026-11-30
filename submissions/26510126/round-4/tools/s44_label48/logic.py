import json
from pathlib import Path
def run(args,kit):
 p=Path('test_label48_copy.json' if kit.testing else 'test_o18_labels.json')
 if kit.testing:p.write_text('{"48":["old"]}')
 d=json.loads(p.read_text());v=d.get('48',[]);v=[v] if isinstance(v,str) else v
 if 'G0459ac4e' not in v:v.append('G0459ac4e')
 d['48']=v;p.write_text(json.dumps(d,ensure_ascii=False));return {'index':48,'labels':v}
