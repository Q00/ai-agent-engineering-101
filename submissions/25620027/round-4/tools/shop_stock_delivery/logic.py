import fcntl,json,re,runpy,time
import httpx
from pathlib import Path

NO_BUY=re.compile(r'주문\s*취소|(?:이번엔|이번에는)\s*(?:사지\s*않|구매하지\s*않)|결제서.{0,12}(?:발급하지\s*(?:말|마)|보내지\s*(?:말|마))|checkout(?:_jwt)?.{0,12}(?:발급하지\s*(?:말|마)|보내지\s*(?:말|마))',re.I)
ASK_SMALL=re.compile(r'소포장|소량|작은\s*(?:포장|것|단위)|적은\s*(?:양|수량)|(?:혼자|두\s*식구).{0,9}(?:먹|쓸)')
SIGNAL=re.compile(r'재고|가격|상품|판매|있(?:나요|습니까|는지|어요)|살|구매|결제|checkout|체크아웃|주문|부탁|찾|원',re.I)
GRADE=re.compile(r'(?<![A-Za-z])([ABC])\s*등급',re.I)
ONLY=re.compile(r'[ABC]\s*등급.{0,6}(?:만|필수|아니면|이외|미만 제외)|C\s*등급.{0,8}(?:안\s*사|사지\s*않|제외)|유통기한.{0,12}(?:이상|최소)',re.I)
NAMED_C={'G02f9f99c','Gab7c8b3d','G159be1f8'}

def named_stockout(*args):
    return mod('shop_named_stockout')['named_stockout'](*args)


def named_c_policy(fixed,stock,request,policy,profile,now):
    named=set(fixed)&NAMED_C
    if not named:return policy
    text=request['text']
    if ((profile or {}).get('hide_c') or policy['NO_C'].search(text)
            or policy['MIN_B'].search(text) or request.get('grade') in ('A','B')):
        return policy
    ab={u['sku'] for u in stock if u['grade'] in ('A','B')}
    targets=named-ab
    if not targets:return policy
    allowed=policy['allowed']
    def accepts(unit,req,stamp):
        if unit['sku'] not in targets or unit['grade']!='C':
            return allowed(unit,req,stamp)
        due=req.get('deadline')
        if type(due) not in (int,float) and type(req.get('need_hours')) in (int,float):
            due=stamp+3600*req['need_hours']
        expires=unit.get('expires_at')
        earliest=(profile or {}).get('earliest_expiry') or 0
        return (unit.get('kind')=='food' and type(expires) in (int,float) and expires>stamp+1800
                and expires>=earliest and (type(due) not in (int,float) or expires>=due))
    return {**policy,'allowed':accepts}


def mod(name):
    return runpy.run_path('tools/'+name+'/logic.py')

def responds(text):
    return bool(text.strip() and not NO_BUY.search(text) and (SIGNAL.search(text) or len(text)<60))

def info(state,path,default):
    try:return state['read'](path,default)
    except (OSError,ValueError):return default

def visit_variant(root,task,profile,now):
    if not profile:return None
    path=root/'response-visit-variants.json'
    seen={}
    if path.is_file():
        try:
            seen={k:v for k,v in json.loads(path.read_bytes()).items() if now-v['at']<21600}
        except (OSError,ValueError,KeyError,TypeError):return None
    prior=seen.get(task)
    if prior and prior['variant']!=profile.get('variant'):return None
    if not prior:
        seen[task]={'at':int(now),'variant':profile['variant']}
        stage=path.with_suffix('.tmp')
        stage.write_text(json.dumps(seen)+'\n')
        stage.replace(path)
    return profile

def invoke_locked(args,kit,now,root):
    with httpx.Client(base_url=kit.market,timeout=4,trust_env=False,follow_redirects=False) as c:
        cache={}
        def get(path):
            if path not in cache:
                auth={'Authorization':'Bearer '+kit.token('shop')} if path=='/api/inventory' else None
                r=c.get(path,headers=auth)
                r.raise_for_status()
                value=r.json()
                if path=='/api/inventory':
                    cache[path]=value
                return value
            return cache[path]
        with (root/'checkout-reservations.lock').open('a') as lock:
            fcntl.flock(lock,fcntl.LOCK_EX)
            helpers=(info,responds,visit_variant,named_c_policy,mod,GRADE,ONLY,ASK_SMALL)
            result=mod('shop_query_baseline_kernel')['deliver'](args,kit,now,get,root,mod('shop_named_scope'),
                mod('shop_match'),mod('shop_fulfill'),mod('shop_checkout_pricing'),mod('shop_quote')['price'],
                mod('shop_bargain')['decide'],mod('shop_reply_recovery'),helpers)
            text=str(args.get('text') or '')
            if not result.get('reply') and responds(text):
                fallback={**result,'reply':'어떤 품목을 찾으시는지 한 번 더 말씀해 주세요.',
                          'state':'input_required'}
                try:
                    resolved=named_stockout(fallback,text,root,now,get,mod('shop_query_answer_facts'))
                    if resolved!=fallback:
                        return resolved
                except (OSError,httpx.HTTPError,ValueError,KeyError,TypeError,AttributeError):
                    pass
            return result

def invoke_customer(args,kit,now,root):
    try:
        followup=mod('shop_followup_context')['followup_route'](args,now,root)
    except (OSError,ValueError,KeyError,TypeError,AttributeError):
        followup=None
    if followup:
        return followup
    original_response=[]
    def original(changed):
        if changed is not args:return invoke_locked(changed,kit,now,root)
        if not original_response:original_response.append(invoke_locked(changed,kit,now,root))
        return original_response[0]
    if (root/'mini-understanding-policy.json').is_file() and Path('tools/shop_query_dispatch/logic.py').is_file():
        try:
            flag=json.loads((root/'mini-understanding-policy.json').read_bytes())
        except (OSError,ValueError,AttributeError):flag={}
        if flag.get('enabled') is True:
            try:return mod('shop_query_dispatch')['handle'](args,kit,root,now,original)
            except (OSError,ValueError,KeyError,TypeError,AttributeError,httpx.HTTPError):pass
    return original(args)


def invoke_fridge(args,kit,now,root):
    promo=Path('tools/shop_clearance_offer/logic.py')
    inside=args.get('_r4_clearance56_inside')
    if inside or not promo.is_file():
        return invoke_customer(args,kit,now,root)
    if args.get('r4_customer_profile'):
        fridge=Path('tools/shop_fridge_sale/logic.py')
        if fridge.is_file():
            preview=runpy.run_path(str(fridge)).get('fridge_preview')
            if preview and (answer:=preview(args,kit,root,now)):
                return answer
    answer=runpy.run_path(str(promo))['promotion'](args,kit,
        lambda a:invoke_customer(a,kit,now,root),root,now)
    if args.get('r4_customer_profile'):
        fridge=Path('tools/shop_fridge_sale/logic.py')
        if fridge.is_file():
            module=runpy.run_path(str(fridge))
            if module['FRIDGE_TEXT'].search(str(args.get('text') or '')):
                return module['fridge_checkout_copy'](answer,args.get('task_id'))
            return module['fridge_recent'](args,kit,answer,root,now)
    return answer


def invoke(args,kit,now,root):
    text=str(args.get('text') or '')
    if args.get('task_id') and re.search(r'서명|not signed',text,re.I):
        recovery=mod('shop_signature_recovery')
        if recovery['reported'](text):
            with httpx.Client(base_url=kit.market,timeout=4,trust_env=False,follow_redirects=False) as client:
                return recovery['retry'](args,kit,root,now,client)
    path=Path('tools/shop_reply_57/logic.py')
    if (args.get('r4_customer_profile') and not args.get('_r4_clearance56_inside') and path.is_file()
            and (root/'stockout-57-policy.json').is_file()):
        return runpy.run_path(str(path))['reply'](args,kit,lambda a:invoke_fridge(a,kit,now,root),root,now)
    return invoke_fridge(args,kit,now,root)


def run(args,kit):
    if args.get('op')=='personalized' and not kit.testing:
        return invoke(args,kit,int(time.time()),Path('state'))
    return {'eligible':responds(str(args.get('text') or ''))}
