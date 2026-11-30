import json
from pathlib import Path
def run(a,k):
 rows=[json.loads(x) for x in Path('logs/talk.jsonl').read_text().splitlines() if x.strip()];return [dict(line=i+1,**r) for i,r in enumerate(rows) if any(n in str(r.get('from','')) for n in ('김수규','전정순'))]