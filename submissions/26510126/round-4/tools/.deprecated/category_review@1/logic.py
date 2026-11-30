import json
from pathlib import Path
def run(args, kit):
    rows=json.loads(Path('test_compare_signing.json').read_text(encoding='utf-8'))
    term=args.get('name','신옥례')
    records=[json.loads(x) for x in Path('logs/talk.jsonl').read_text(encoding='utf-8').splitlines() if x.strip()]
    records=[r for r in records if float(r.get('ts',0))>=1795867200]
    return [{'record':r,'replay':rows[i]} for i,r in enumerate(records) if term in r.get('from','') and i<len(rows)]
