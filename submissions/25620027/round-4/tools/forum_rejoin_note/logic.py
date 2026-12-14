import fcntl
import json
import runpy
import time

import httpx
from pathlib import Path

PRIMARY=('Gab7c8b3d','G02f9f99c','G5c96ee78','G82c2dc86',
         'G0d8316fb','G045659e8','G159be1f8','G0746760c')
MARKER='rejoin-post-ready-20261127.json'
RECEIPT='rejoin-post-receipt-20261127.json'
PREFIX='[집밥 주식 가게 SUNGJINHO] 지금 살 수 있는 상품'


def compose(rows,label):
    pieces=[]
    for sku in PRIMARY:
        choices=[row for row in rows if row.get('sku')==sku and row.get('kind')=='food'
                 and row.get('grade') in ('A','B') and type(row.get('price')) is int and row['price']>0]
        if not choices:continue
        unit=min(choices,key=lambda r:(r['grade'],r['price'],r['unit']))
        name=' '.join(label(unit).split())[:32]
        line=f"{name} {unit['grade']}등급 {unit['price']:,}원"
        if len(PREFIX+'\n'+'\n'.join([*pieces,line]))>240:continue
        pieces.append(line)
        if len(pieces)==5:break
    return PREFIX+'\n'+'\n'.join(pieces) if pieces else None


def collect(root,book,posts,name,save):
    if not book.get('attempted_at') or not book.get('text'):
        return None
    found=next((p for p in posts if p.get('author')==name and p.get('role')=='shop'
                and not p.get('thread') and p.get('text')==book['text']
                and p['ts']>=book['attempted_at']-2),None)
    if found:
        record={**book,'post':found['id'],'posted_at':found['ts'],'status':'posted'}
        save(root/RECEIPT,record)
        return {'post':found['id'],'status':'posted','next_at':found['ts']+300}
    return None


def maybe(root,rows,label,posts,forum_state,now,blocked,kit,delivery,send):
    read,save=delivery['read'],delivery['save']
    condition=read(root/MARKER,{})
    if (kit.name!='SUNGJINHO' or condition.get('shop_url')!=kit.shop_url.rstrip('/')
            or not condition.get('ready_at',0)<=now<condition.get('until',0)):
        return None
    book=read(root/RECEIPT,{})
    if book.get('post'):
        return None
    if found:=collect(root,book,posts,kit.name,save):
        return found
    if forum_state.get('stage') or book.get('attempted_at'):
        return {'rejoin_waiting_for_confirmation':True,'next_at':now+30} if book.get('attempted_at') else None
    if now<blocked:
        return {'rejoin_waiting_for_cooldown':True,'next_at':blocked}
    text=compose(rows,label)
    if not text:
        return {'rejoin_waiting_for_ab_stock':True,'next_at':now+60}
    entry={'attempted_at':int(now),'text':text,'shop_url':condition['shop_url'],'status':'attempting'}
    save(root/RECEIPT,entry)
    result=send(text)
    if result.get('post'):
        save(root/RECEIPT,{**entry,'status':'posted','post':result['post'],'posted_at':int(now)})
    elif result.get('skipped')=='cooldown':
        save(root/RECEIPT,{'status':'cooldown','try_at':result.get('next_at')})
    return result


def run(args,kit):
    if kit.testing and args.get('op')=='compose':
        return {'text':compose(args['rows'],lambda row:row['name'])}
    if args.get('op')!='publish_rejoin' or kit.name!='SUNGJINHO':
        return {'supported':'one verified post after the authorized R4 rejoin'}
    root=Path('state')
    if not (root/MARKER).is_file():return {'done':True}
    delivery=runpy.run_path('tools/forum_front_kernel/logic.py')['part']('forum_delivery')
    read,save=delivery['read'],delivery['save']
    with (root/'home-forum.lock').open('a') as lock,httpx.Client(base_url=kit.market,timeout=6,follow_redirects=False,trust_env=False) as client:
        fcntl.flock(lock,fcntl.LOCK_EX)
        now=time.time()
        condition=read(root/MARKER,{})
        if condition.get('shop_url')!=kit.shop_url.rstrip('/') or not condition.get('ready_at',0)<=now<condition.get('until',0):
            return {'done':True}
        auth={'Authorization':'Bearer '+kit.token('shop')}
        def get(path,headers=None):
            response=client.get(path,headers=headers)
            response.raise_for_status()
            return response.json()
        posts=get('/api/forum?limit=100')
        path=root/'home-forum.json'
        forum=read(path,{})
        forum['author']=kit.name
        book=read(root/RECEIPT,{})
        if book.get('post'):return {'done':True,'post':book['post']}
        if found:=collect(root,book,posts,kit.name,save):return found
        recent=max([forum.get('last_at',0),*(row['ts'] for row in posts
                    if row.get('author')==kit.name and row.get('role')=='shop')])
        blocked=max(recent+300,forum.get('blocked_until',0))
        if blocked>now:return {'next_at':blocked}
        if forum.get('stage'):return {'next_at':now+30,'stage_pending':True}
        source=runpy.run_path('tools/forum_post/logic.py')
        prices=read(root/'prices.json',{})
        owners=read(root/'owner-prices.json',[])
        if isinstance(owners,dict):owners=[owners]
        if not isinstance(owners,list):owners=[]
        live=source['active'](get('/api/inventory',auth),now)
        price=runpy.run_path('tools/shop_quote/logic.py')['price']
        rows=source['priced'](live,get('/api/chain'),owners,prices,price,now)
        label=runpy.run_path('tools/forum_front_kernel/logic.py')['part']('forum_stock_copy')['product']
        return maybe(root,rows,label,posts,forum,now,blocked,kit,delivery,
                     lambda text:delivery['delivery'](client,auth,text,None,posts,forum,path,now)) or {'next_at':now+30}
