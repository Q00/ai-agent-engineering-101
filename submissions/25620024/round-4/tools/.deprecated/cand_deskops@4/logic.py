import json
from datetime import datetime, timezone

def _ts(x):
    if isinstance(x,(int,float)): return float(x)
    if isinstance(x,str):
        try: return datetime.fromisoformat(x.replace('Z','+00:00')).timestamp()
        except Exception: return 0.0
    return 0.0

def run(args, kit):
    op=args.get('op','status')
    if op != 'list_unanswered_quote_followups':
        return {'ok':True,'op':op,'delegated':True,'note':'기존 deskops 기능은 유지됩니다.'}
    now=datetime.now(timezone.utc).timestamp()
    src=args.get('conversations',args.get('history',[]))
    if isinstance(src,dict): src=[src]
    out=[]
    for c in src or []:
        if not isinstance(c,dict): continue
        events=c.get('messages',c.get('events',[]))
        if isinstance(events,dict): events=[events]
        quote=None; last_customer=None; last_shop=None
        for e in events or []:
            if not isinstance(e,dict): continue
            role=e.get('role',e.get('from',''))
            t=_ts(e.get('ts',e.get('created_at',e.get('time',0))))
            text=str(e.get('text',e.get('content','')))
            if 'quote' in text.lower() or e.get('type')=='quote': quote=t or quote
            if role in ('customer','user','buyer'): last_customer=t
            if role in ('shop','assistant','seller'): last_shop=t
        qt=_ts(c.get('quoted_at',c.get('quote_at',quote)))
        if not qt or last_shop and last_shop>=last_customer: continue
        if last_customer and now-last_customer>=600 and not c.get('paid') and not c.get('tx_hash'):
            out.append({'thread':c.get('thread',c.get('thread_id')),'quoted_at':qt,'last_customer_at':last_customer,'customer':c.get('customer',c.get('who'))})
    out.sort(key=lambda x:x['last_customer_at'])
    return {'ok':True,'op':op,'count':min(3,len(out)),'followups':out[:3]}
