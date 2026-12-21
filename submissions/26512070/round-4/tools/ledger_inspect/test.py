def test(run,kit):
 import os,json
 os.makedirs('data',exist_ok=True)
 if not os.path.exists('data/ledger.jsonl'):
  with open('data/ledger.jsonl','w') as f: f.write(json.dumps({'seq':1,'type':'test'})+'\n')
 x=run({},kit)
 assert x['rows']>=1 and 'missing_count' in x and 'settlement_skus' in x
