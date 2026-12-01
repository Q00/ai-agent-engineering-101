import sys
import time
import sqlite3
from pathlib import Path
sys.dont_write_bytecode=True
sys.path.insert(0, str(Path.cwd()))
import httpx
def run(args,kit):
 op=args.get('op','read')
 if op=='read':
  q={}
  if args.get('since') is not None:q['since']=args['since']
  if args.get('limit') is not None:q['limit']=args['limit']
  if args.get('role') in ('buyer','shop'):q['role']=args['role']
  with httpx.Client(base_url=kit.market,timeout=15) as c:
   r=c.get('/api/forum',params=q); r.raise_for_status(); return r.json()
 if op=='post':
  text=args.get('text')
  if not isinstance(text,str) or not text.strip() or len(text)>2000:return {'error':'invalid_text'}
  refs=args.get('refs',[])
  if not isinstance(refs,list) or len(refs)>10 or any(type(x) is not int or x<=0 or x>=2**53 for x in refs):return {'error':'invalid_refs'}
  if 'thread' in args and args['thread'] is not None and (type(args['thread']) is not int or args['thread']<=0):return {'error':'invalid_thread'}
  body={'text':text,'refs':refs}
  if args.get('thread') is not None:body['thread']=args['thread']
  if 'thread' not in body:
   from shop.forum_outreach import BROADCAST_GAP,new_notice_offer
   from shop.negotiation_bridge import prepare_store
   now=int(time.time())
   store=prepare_store()
   if not new_notice_offer(store,text,now):
    return {'error':'verified_offer_required'}
   with httpx.Client(base_url=kit.market,timeout=6) as reader:
    response=reader.get('/api/forum',params={'role':'shop','limit':100})
    response.raise_for_status()
    posts=response.json()
   if not isinstance(posts,list):
    return {'error':'public_feed_unavailable'}
   if any(p.get('author')==kit.name and p.get('round')==4 and p.get('thread') is None
          and type(p.get('ts')) in (int,float) and 0<=now-p['ts']<BROADCAST_GAP for p in posts):
    return {'error':'notice_cooldown'}
   if not store.claim_work('4','forum','post:'+kit.name,now,30):
    return {'error':'publication_in_progress'}
  headers={'Authorization':'Bearer '+kit.token('shop'),'Content-Type':'application/json'}
  with httpx.Client(base_url=kit.market,headers=headers,timeout=15) as c:
   r=c.post('/api/forum',json=body)
   if r.status_code==429:return {'status':429,'body':r.json() if r.content else {}}
   r.raise_for_status()
   result=r.json()
   if 'thread' in body and isinstance(result,dict) and type(result.get('post')) is int:
    from shop.forum_outreach import record_forum_reply
    from shop.negotiation_bridge import prepare_store
    now=int(time.time())
    try:
     record_forum_reply(prepare_store(),post_id=result['post'],thread=body['thread'],content=text,
                        posted_at=now,now=now)
    except (OSError,sqlite3.OperationalError):
     result['attribution_deferred']=True
   return result
 return {'error':'unsupported_op'}
