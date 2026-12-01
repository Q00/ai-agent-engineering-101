import json
from pathlib import Path
def run(args,kit):
 e=json.loads(Path('test_o35_expect.json').read_text()); b=json.loads(Path('test_o18_labels.json').read_text());return {'keys':list(e),'eligible119':119 in e.get('eligible',[]),'rule119':e.get('rules',{}).get('119'),'label119':b.get('119')}
