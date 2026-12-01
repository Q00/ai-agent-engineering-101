import json
from pathlib import Path
def run(args,kit):
 c=json.loads(Path('test_c.json').read_text()); l=json.loads(Path('test_o18_labels.json').read_text()); e=json.loads(Path('test_o35_expect.json').read_text());return {'config':c,'label119':l.get('119'),'eligible119':119 in e.get('eligible',[]),'rule119':e.get('rules',{}).get('119')}
