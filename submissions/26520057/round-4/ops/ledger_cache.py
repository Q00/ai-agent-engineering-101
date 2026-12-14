# Incremental ledger: keeps a local copy and fetches only entries after the last seq we have.
import json,os,urllib.request
F='/home/danayou/agent-market/ledger_cache.jsonl'
def ledger():
    L=[json.loads(l) for l in open(F)] if os.path.exists(F) else []
    a=L[-1]['seq'] if L else 0; new=[]
    while True:
        x=json.load(urllib.request.urlopen(f"https://market.ourolabs.ai/api/ledger?after={a}",timeout=120)); new+=x
        if len(x)<500: break
        a=x[-1]['seq']
    if new:
        with open(F,'a') as f:
            for e in new: f.write(json.dumps(e,ensure_ascii=False)+'\n')
    return L+new
