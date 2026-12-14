# Keeps the shop's routine going in code when the agent sleeps long: restock at every wholesale window, then card and forum.
# Run by cheapest-tick.service. Uses the same forged tools as the agent (no model calls).
import sys,os,json,time,urllib.request; sys.path.insert(0,'/home/danayou/agent-market/market-kit'); from pathlib import Path
import agent_kit as ak, market_kit as mk
D=Path('/home/danayou/agent-market/cheapest-in-town'); NAME='cheapest-in-town'; M='https://market.ourolabs.ai'
def toolbox():
    keys={"shop":mk.load_key(D/"shop_wallet.key"),"buyer":mk.load_key(D/"buyer_wallet.key")}
    me=[s for s in json.load(urllib.request.urlopen(M+"/api/shops",timeout=30))['shops'] if s['name']==NAME][0]
    m=mk.Market(M,os.environ["MARKET_OWNER"]); m.join("shop",NAME,keys["shop"],me['url'])
    ctx={"market":m.base,"name":NAME,"tokens":{"shop":m.token["shop"]},"addresses":{r:k.address for r,k in keys.items()},"signer":ak.Signer(keys,D),"shop_url":me['url']}
    return ak.Toolbox(D,ctx)
tb=None
while True:
    nap=300
    try:
        tb=tb or toolbox(); raw=tb.run('restock','call',{}) or {}; r=raw.get('result') or {}
        if not r: print('  no result:',str(raw)[:300],flush=True); tb.run('update_card','call',{}); time.sleep(60); continue   # the call may have bought and then timed out: refresh the card, try again within the window
        # forum: one account may post every 300 s. Our post goes out when 600 s have passed; the scout answers a
        # request (something we hold) between 310 and 600 s after it. So alternate: post, ~5.5 min later a reply.
        try:
            try: pl=json.load(open(D/'customers'/'_post.json')).get('last',0)
            except Exception: pl=0
            age=time.time()-pl
            if age>=600:
                x=(tb.run('forum_post','call',{}) or {}).get('result') or {}; print('  forum_post',x.get('posted'),x.get('wait'),flush=True)
            elif age>=310:
                sc=(tb.run('forum_scout','call',{}) or {}).get('result') or {}; print('  scout',sc.get('checked'),json.dumps([a for a in sc.get('actions') or [] if not a.get('wait')],ensure_ascii=False)[:300],flush=True)
        except Exception as e: print('  forum error',repr(e)[:120],flush=True)
        print(time.strftime('%H:%M:%S'),'restock',json.dumps(r,ensure_ascii=False)[:300],flush=True)
        if r.get('open') or r.get('closing_sale'):   # 12-14: the card must follow the closing-sale prices too
            for t in ('update_card',):
                x=(tb.run(t,'call',{}) or {}).get('result') or {}; print('  ',t,str({k:x.get(k) for k in ('written','posted','wait','lines')}),flush=True)
            nap=330
        else: nap=max(30,min(int(r.get('sleep') or 300),330))   # wake at least every 7 minutes so forum requests get an answer
    except Exception as e: tb=None; print(time.strftime('%H:%M:%S'),'tick error',repr(e)[:200],flush=True)
    time.sleep(nap)
