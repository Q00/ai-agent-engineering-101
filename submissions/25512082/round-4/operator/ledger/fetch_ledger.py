import json,urllib.request,os,sys
M='https://market.ourolabs.ai'; F='ledger.jsonl'
last=0
if os.path.exists(F):
    for l in open(F): last=json.loads(l)['seq']
with open(F,'a') as f:
    while True:
        page=json.loads(urllib.request.urlopen(urllib.request.Request(f'{M}/api/ledger?after={last}',headers={'User-Agent':'Mozilla/5.0'}),timeout=60).read())
        for e in page: f.write(json.dumps(e,ensure_ascii=False)+'\n')
        if page: last=page[-1]['seq']
        if len(page)<500: break
print('last',last)
