import fcntl,hashlib,json,re,runpy,time
import httpx
from pathlib import Path
from types import SimpleNamespace

SHA='72b67de6ea71380c263e8b2ceddcd44d2eae85aee27213acd17e0282b7eba18f'
_common=runpy.run_path('tools/shop_handler_shared/logic.py')
PREVIEW=_common['PREVIEW']
NO_DOC=_common['NO_DOC']
DECLINE=_common['DECLINE']
buying_text=_common['buying_text']
normalized_log=_common['normalized_log']
recover=_common['recover']
preview=_common['preview']
reservations=_common['reservations']


def run_base(args,kit):
    path=Path('tools/.deprecated/shop_handler@21/logic.py')
    if hashlib.sha256(path.read_bytes()).hexdigest()!=SHA:raise ValueError('unapproved stock handler predecessor')
    load=runpy.run_path
    old=load(str(path))['run']
    if kit.testing:return old(args,kit)
    ready=load('tools/shop_stock_ready/logic.py')
    root=Path('state')
    now=time.time()
    text=str(args.get('text') or '')
    dispatcher=load('tools/shop_query_dispatch/logic.py')
    if 'prepare' in dispatcher:
        args=dispatcher['prepare'](args,root)
    data=args.get('data')
    scope_guard=load('tools/shop_checkout_guard/logic.py')
    if scope_guard.get('declined',lambda _:False)(text) and not dispatcher.get('has_wanted',lambda _:False)(args):
        return {'reply':'알겠습니다. 필요하신 품목이 생기면 말씀해 주세요.','state':'input_required'}
    sku=data.get('sku') if isinstance(data,dict) else None
    fixed=buying_text(text,sku)
    if fixed!=text:args={**args,'text':fixed}
    task=args.get('task_id')
    discount=(root/'reservation-discount-trial.json').is_file()
    def clean(reply):
        # The current named-stock and legacy routes share the same final text guard.
        if not isinstance(reply,dict) or not re.search(r'없|불가|품절',str(reply.get('reply') or '')):
            return reply
        path=Path('tools/shop_p1_priority/logic.py')
        if not path.is_file():
            return reply
        cleaner=load(str(path)).get('clean_contradictions')
        return cleaner(reply,root) if cleaner else reply
    def finish(reply):
        if discount:
            try:
                helper=load('tools/shop_reservation_discount/logic.py')
                with httpx.Client(base_url=kit.market,timeout=3,trust_env=False,follow_redirects=False) as client:
                    reply=helper['connected'](args,kit,client,'offer',now,reply)
            except (OSError,httpx.HTTPError,ValueError,KeyError,TypeError):
                pass
        return clean(reply)
    if discount:
        try:
            helper=load('tools/shop_reservation_discount/logic.py')
            with httpx.Client(base_url=kit.market,timeout=3,trust_env=False,follow_redirects=False) as client:
                claimed=helper['connected'](args,kit,client,'claim',now)
            if claimed:return clean(claimed)
        except (OSError,httpx.HTTPError,ValueError,KeyError,TypeError):
            pass
    try:
        ready_offer=reservations(args,kit,root,now)
        if ready_offer:return finish(reservations(args,kit,root,now,ready_offer))
    except (OSError,httpx.HTTPError,KeyError,TypeError,ValueError):
        pass
    try:
        recovery_policy=load('tools/shop_signature_recovery/logic.py')
        if task and recovery_policy['reported'](text):
            with httpx.Client(base_url=kit.market,timeout=3,trust_env=False,follow_redirects=False) as client:
                renewed=recovery_policy['retry'](args,kit,root,now,client)
            if renewed:return finish(reservations(args,kit,root,now,renewed))
    except (OSError,httpx.HTTPError,ValueError,KeyError,TypeError):
        pass
    delivery='tools/shop_stock_delivery/logic.py'
    if task and Path(delivery).is_file() and not PREVIEW.search(text):
        try:
            ready_reply=load(delivery)['invoke']({**args,'text':text},kit,int(now),root)
            if ready_reply:
                if ready_reply.pop('_r4_ai_understood',False):
                    return clean(ready_reply)
                return finish(reservations(args,kit,root,now,ready_reply))
        except (OSError,httpx.HTTPError,ValueError,KeyError,TypeError):
            pass
    holds=ready['prune'](root,now)
    recovery=recover(text)
    quote_only=bool(PREVIEW.search(text))
    def modules(path,*a,**kw):
        m=load(path,*a,**kw)
        name=Path(path).parent.name
        if name=='shop_handler@18':
            env=m['run'].__globals__
            prior=env['scoped_selection']
            env['scoped_selection']=lambda b,p,u,i,k,x,t,s:ready['selection'](
                prior,b,p,u,i,k,x,t,s,holds,task,now)
        if name=='shop_handler@16' and ready['TOFU_RULE'].search(text):
            m['run'].__globals__['EXCLUDE_C']=SimpleNamespace(search=lambda _:None)
        if name=='shop_handler@9' and recovery:
            def route(a,connect,stock,window,miss,parse,clock):
                if not any(u['sku']==recovery for u in stock()):
                    return {'reply':'요청하신 상품의 판매 가능 재고가 없습니다.','state':'input_required'}
                return connect({**a,'data':{'sku':recovery}})
            m={**m,'dispatch':route}
        if name=='shop_fulfill':
            build=m['build']
            def offer(kit,task,request,units,items,book,previous,now):
                new,active,reason=ready['compartment'](request,units,text,holds,task,now)
                if reason in ('reserved','conditions'):return ready['diagnostic'](units,reason)
                if recovery and active:
                    active=[x for x in active if x['sku']==recovery]
                if quote_only and active:
                    price=load('tools/shop_quote/logic.py')['price']
                    try:
                        with httpx.Client(base_url=kit.market,timeout=3,trust_env=False) as c:
                            r=c.get('/api/chain');r.raise_for_status();chain=r.json()
                        fees={'market_fee_bps':int(chain['market_fee_bps']),
                              'network_fee_credits':(int(chain['network_fee_credits'])+1)//2,'now':now}
                        trial=load('tools/shop_checkout_pricing/logic.py')['market_trial_price']
                        def last_price(u):
                            q=trial(u,price(u,book,fees,None,True),fees)
                            return promo['public_price'](root,u,q,now,schedule) if discount else q
                        if discount:
                            promo=load('tools/shop_reservation_trial_book/logic.py')
                            schedule=promo['books_for_sale'](root,now)
                        return preview(active,last_price,now)
                    except (httpx.HTTPError,KeyError,TypeError,ValueError):
                        return preview(active,lambda _: {},now)
                return build(kit,task,new,active,items,book,previous,now)
            m={**m,'build':offer}
        if name=='shop_home_visit' and 'observe' in m:
            observe=m['observe']
            m={**m,'observe':lambda r,a,o,*extra:observe(r,a,normalized_log(o),*extra)}
        return m
    runpy.run_path=modules
    try:
        if recovery:args={**args,'data':{'sku':recovery}}
        result=old(args,kit)
        if recovery and isinstance(result,dict) and result.get('reply'):
            result={**result,'reply':'\n'.join(line for line in result['reply'].splitlines()
                       if not line.startswith(('다른 선택:','함께 쓰기 좋은 품목:')))}
    finally:runpy.run_path=load
    truth_path='tools/shop_stock_truth/logic.py'
    if Path(truth_path).is_file():
        result=load(truth_path)['finalize'](result,kit,text,root,now)
    try:result=reservations(args,kit,root,now,result)
    except (OSError,httpx.HTTPError,KeyError,TypeError,ValueError):pass
    return finish(result)


def run_approved(args,kit):
    bridge=runpy.run_path('tools/shop_handler_reply_bridge/logic.py')
    return bridge['run_approved'](args,kit,run_base,(PREVIEW,NO_DOC,DECLINE))


def run(args,kit):
    bridge=runpy.run_path('tools/shop_handler_reply_bridge/logic.py')
    return bridge['respond'](args,kit,lambda a:run_approved(a,kit))
