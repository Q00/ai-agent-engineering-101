import json
from pathlib import Path
def run(args,kit):
 a=args.get('since',0); b=args.get('until',10**20)
 rows=[json.loads(x) for x in Path('logs/wallet.jsonl').read_text().splitlines() if x.strip()]
 rows=[r for r in rows if r.get('wallet')=='shop' and a<=r.get('ts',0)<=b]
 return {'count':len(rows),'first':rows[0] if rows else None,'last':rows[-1] if rows else None,'rises':[{'before':x,'after':y} for x,y in zip(rows,rows[1:]) if y['tokrw']>x['tokrw']]}
