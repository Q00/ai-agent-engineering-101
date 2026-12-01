import json
from pathlib import Path
def run(args,kit):
 c=json.loads(Path('test_c.json').read_text()); x=c[8:15]; y=c[15:]; e=json.loads(Path(x[4]).read_text()); return {'files':x,'eligible':e.get(y[7]),'row119':e.get(y[8],{}).get('119')}
