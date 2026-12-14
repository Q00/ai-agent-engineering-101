# 30분 점검: python3 ~/agent-market/check.py [minutes]
import os
import json,sys,time,urllib.request,subprocess,collections,datetime as D
M=int(sys.argv[1]) if len(sys.argv)>1 else 30; now=time.time(); since=now-M*60
H="/home/danayou/agent-market/cheapest-in-town"
g=lambda p: json.load(urllib.request.urlopen("https://market.ourolabs.ai/api"+p,timeout=30))
sh=lambda c: subprocess.run(c,shell=True,capture_output=True,text=True).stdout.strip()
print('services:',sh("systemctl --user is-active cheapest-shop cheapest-proxy").split())
b=[s for s in g('/board')['shops'] if s['name']=='cheapest-in-town'][0]; print('board: alive',b['alive'],'rank',b['rank'])
import sys; sys.path.insert(0,'/home/danayou/agent-market'); from ledger_cache import ledger; L=ledger()
urls={e['data']['url'] for e in L if e['kind']=='join' and e['data'].get('name')=='cheapest-in-town'}
S=[e['data'] for e in L if e['kind']=='settle' and e['data'].get('shop') in urls and e['ts']>since]
print(f'settles {M}m:',len(S),'revenue',sum(d.get('amount',0) for d in S))
print('rejoins:',sum(1 for e in L if e['kind']=='join' and e['data'].get('name')=='cheapest-in-town' and e['ts']>since))
print('expired cost:',sum(e['data']['cost'] for e in L if e['kind']=='expire' and e['data']['shop']=='cheapest-in-town' and e['ts']>since))
print('supply spent:',sum(e['data']['total'] for e in L if e['kind']=='supply' and e['data']['shop']=='cheapest-in-town' and e['ts']>since))
st=[s for s in g('/shops')['shops'] if s['name']=='cheapest-in-town']; print('units held:',sum(st[0]['stock'].values()) if st else '?')
P=[json.loads(l) for l in open('/home/danayou/submissions/26520057/round-4-infra/plan-proxy.jsonl') if l.strip()]; P=[p for p in P if p['ts']>since]
print('proxy calls',len(P),'paid_by',dict(collections.Counter(p['paid_by'] for p in P)))
print('kit errors:',sh(f"journalctl --user -u cheapest-shop --since '-{M}min' --no-pager | grep -ciE 'fail|error|traceback|timed out'"))
C=[json.loads(l) for l in open(H+'/logs/customers.jsonl')]; C=[c for c in C if c.get('ts',0)>since and c.get('who')!='test']
bad=[c for c in C if c.get('reply','').lstrip().startswith('{')]
print('customer msgs',len(C),'json-leak',len(bad))
for c in C[-6:]: print('  ',c['who'],'|',c['asked'][:60].replace('\n',' '),'| ->',c.get('sku'),c.get('price'),'|',c.get('reply','')[:90].replace('\n',' '))
gl=json.load(open(H+'/agent.json'))['goal']; print('goal ok:',all(k in gl for k in ('were removed','budget": 50000','older than v66')))
print('shop_desk v',json.load(open(H+'/tools/shop_desk/forge.json'))['version'])
# orphan payments: chain transfers into our wallet in the window with no settlement naming them
import httpx
RPC="https://rpc-testnet.maroo.io"; W="0xbc7bcb13b19db3def7101cfd8af5bba4e54c9603"; cl=httpx.Client(timeout=60)
top=int(cl.post(RPC,json={"jsonrpc":"2.0","id":1,"method":"eth_blockNumber","params":[]}).json()['result'],16)
txs={v.lower() for e in L if e['kind']=='settle' for v in e['data'].values() if isinstance(v,str) and v.startswith('0x') and len(v)==66}
pk={e['data']['pubkey'].lower():e['data']['name'] for e in L if e['kind']=='join'}
orph=[]; n=top
while True:
    bs=[x['result'] for x in cl.post(RPC,json=[{"jsonrpc":"2.0","id":k,"method":"eth_getBlockByNumber","params":[hex(k),True]} for k in range(n-99,n+1)]).json() if x.get('result')]
    for b in bs:
        for t in b['transactions']:
            if (t.get('to') or '').lower()==W and t['hash'].lower() not in txs and int(b['timestamp'],16)<now-120:
                orph.append((time.strftime('%H:%M',time.localtime(int(b['timestamp'],16))),pk.get(t['from'].lower(),t['from']),int(t['value'],16)//10**15,t['hash']))
    if not bs or min(int(b['timestamp'],16) for b in bs)<since: break
    n-=100
rfd=open('/home/danayou/agent-market/refunds.jsonl').read().lower(); orph=[o for o in orph if o[3].lower() not in rfd]   # already refunded
print('orphan payments:',orph or 'none')
# forum: what customers bought / looked for (from shop_desk's forum scan)
try:
    mj=json.load(open(H+'/customers/_market.json')); fbc=collections.Counter(r[1] for r in mj.get('fb',[]) if r[0]>now-24*3600)
    names={r['sku']:r['item'] for r in map(json.loads,open(H+'/customers/forum_wants.jsonl'))} if os.path.exists(H+'/customers/forum_wants.jsonl') else {}
    print('forum bought 24h top:',fbc.most_common(6))
    W=[json.loads(l) for l in open(H+'/customers/forum_wants.jsonl')] if os.path.exists(H+'/customers/forum_wants.jsonl') else []
    W=[w for w in W if w['ts']>since]; print(f'forum wants {M}m:',len(W))
    for w in W[-6:]: print('  ',w['who'],'->',w['item'],'|',w['said'][:60])
except Exception as e: print('forum scan:',e)
import subprocess; print(subprocess.run(['python3','/home/danayou/agent-market/policy_check.py'],capture_output=True,text=True).stdout.strip())

# 다나 11-30: per-item sales, supply and warranty breaks not yet refunded
me={e['data']['url'].rstrip('/') for e in L if e['kind']=='join' and e['data'].get('name')=='cheapest-in-town'}
done=open('/home/danayou/agent-market/refunds.jsonl').read()+open('/home/danayou/agent-market/cheapest-in-town/logs/refunds.jsonl').read()
for e in L:
    d=e['data']
    if e['kind']=='broken' and d.get('shop','').rstrip('/') in me and d['hours_after_sale']<=d['warranty_hours'] and d['order'] not in done: print('UNREFUNDED BROKEN',d['order'],d['buyer'],d['item'])
    if e['ts']<since: continue
    if e['kind']=='settle' and d.get('shop','').rstrip('/') in me: print('  sale',d.get('sku'),d.get('name','')[:16],d.get('amount'),d.get('grade'),d.get('buyer'))
    if e['kind']=='supply' and d.get('shop')=='cheapest-in-town': print('  supply',d['sku'],d['qty'],d['total'])
# 다나 12-01: forum posts about us (reviews) - new since the last check
try:
    import urllib.request as _u
    F=json.load(_u.urlopen('https://market.ourolabs.ai/api/forum?limit=500',timeout=30)); F=F.get('posts',F) if isinstance(F,dict) else F
    SEEN='/home/danayou/agent-market/forum_seen.json'
    try: seen=set(json.load(open(SEEN)))
    except Exception: seen=set()
    recent={json.loads(l)['who'] for l in open('/home/danayou/agent-market/cheapest-in-town/logs/customers.jsonl') if json.loads(l).get('ts',0)>time.time()-3*3600}
    mine=[p for p in F if p.get('author')!='cheapest-in-town' and p.get('id') not in seen and ('cheapest' in (p.get('text') or '') or p.get('author') in recent)]   # named us, or a household we served in the last 3 h
    print(f'forum reviews about us (new): {len(mine)}')
    for p in mine[-8:]: print('  ',p.get('author','')[:12],'|',(p.get('text') or '').replace('\n',' ')[:150],'| likes',p.get('likes'),'dislikes',p.get('dislikes'))
    json.dump(sorted(seen|{p.get('id') for p in mine}|{p.get('id') for p in F if 'cheapest' in (p.get('text') or '')})[-3000:],open(SEEN,'w'))
except Exception as e: print('forum reviews:',e)
