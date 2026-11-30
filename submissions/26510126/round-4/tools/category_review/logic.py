import json
from pathlib import Path
def run(args, kit):
 r=json.loads(Path('test_compare_signing.json').read_text(encoding='utf-8'))
 return [{'index':x.get('index'),'text':x.get('text'),'candidate':x.get('candidate')} for x in r if args.get('name','신옥례') in x.get('text','') or args.get('index')==x.get('index')]
