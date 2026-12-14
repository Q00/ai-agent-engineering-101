import hashlib, json, re, runpy, time

INTERNAL='_r4_ai_understanding'
MODE='first_personal'
PAUSE=re.compile(r'환불|중복\s*송금|결제\s*취소|구매\s*취소|서명.{0,18}(?:불일치|거절|오류|실패)|결제서.{0,18}(?:발급하지\s*마|보내지\s*마|필요\s*없)')
SKU=re.compile(r'(?<![a-z0-9_])G[0-9a-f]{8}(?![a-z0-9_])',re.I)
PRICE=re.compile(r'(?<!\d)(?:\d{1,3}(?:,\d{3})+|\d{3,})\s*(?:원|credits|크레딧)',re.I)
PRODUCT=re.compile(r'새청무|자반\s*고등어|실큰\s*두부|총각\s*김치|한계란|둥굴레\s*차|취나물|두절\s*가자미|냉장고|RT31CG5624S9')
NAME_KEY=re.compile(r'[^a-z0-9가-힣]')


def mod(name, root=None):
    prefix = '' if root is None else str(root.parent)+'/'
    return runpy.run_path(prefix+'tools/'+name+'/logic.py')


def checkout_already_interpreted():
    try:
        from checkout_turn_transport import current_server_turn
    except ImportError:
        return False
    return current_server_turn() is not None


def named(text, products):
    if SKU.search(text) or PRICE.search(text) or PRODUCT.search(text):
        return True
    key=NAME_KEY.sub('',text.casefold())
    for product in products:
        full=NAME_KEY.sub('',str(product.get('name') or '').casefold())
        if len(full)>=8 and full in key:
            return True
    return False


def rules_reply(args, decision, original):
    if not decision or decision[0]!='ok' or not decision[1]:
        return original({k:v for k,v in args.items() if k!=INTERNAL})
    return None


def prepare(args,root,*,current_review=False):
    if not current_review and checkout_already_interpreted():
        return {k:v for k,v in args.items() if k!=INTERNAL}
    reader=mod('shop_query_reader',root if current_review else None)
    flag=reader['policy'](root)
    text=str(args.get('text') or '').strip()
    if flag.get('enabled') is not True or flag.get('mode')!=MODE or not text or not args.get('task_id'):
        return {k:v for k,v in args.items() if k!=INTERNAL}
    catalog=reader['read'](root/'catalog_index.json',{}).get('items') or {}
    products=catalog.values() if isinstance(catalog,dict) else catalog
    if (current_review and PAUSE.search(text)
            or not current_review and named(text,(v for v in products if isinstance(v,dict)))):
        return {k:v for k,v in args.items() if k!=INTERNAL}
    now=int(time.time())
    arm,card=mod('shop_query_preferences',root if current_review else None)['info'](root,args,now)
    state,items,preference=reader['dispatch'](root,text,card,True)
    with (root/'mini-understanding-first-ingress.jsonl').open('a',encoding='utf-8') as f:
        f.write(json.dumps({'at':now,'arm':arm,'outcome':state,'service':bool(PAUSE.search(text)),
              'visit':hashlib.sha256(args['task_id'].encode()).hexdigest()})+'\n')
    return {**args,INTERNAL:(state,items,preference,arm,card)}


def has_wanted(args):
    value=args.get(INTERNAL)
    return bool(value and value[0]=='ok' and value[1])


def handle(args,kit,root,now,original):
    if checkout_already_interpreted():
        return original({k:v for k,v in args.items() if k!=INTERNAL})
    task=args.get('task_id')
    raw=str(args.get('text') or '').strip()
    decision=args.get(INTERNAL)
    if decision is None:
        decision=prepare(args,root).get(INTERNAL)
    if PAUSE.search(raw):
        return original({k:v for k,v in args.items() if k!=INTERNAL})
    if not decision or decision[0]!='ok' or not decision[1]:
        if decision and decision[0]!='ok':
            mod('shop_query_reader')['app_log'](root,{'at':int(now),'source':'rules','outcome':decision[0]})
        return rules_reply(args,decision,original)
    status,rows,model,arm,card=decision
    reader=mod('shop_query_reader')
    scope=mod('shop_query_scope')
    intent=mod('shop_query_intent')
    items=intent['catalog'](reader,root)
    plans=intent['plans'](rows,raw,items,scope)
    if not plans:
        return rules_reply(args,None,original)
    return mod('shop_query_offers')['run_quote'](root,now,args,plans,items,raw,task,arm,card,model,
             original,reader,scope,intent,mod('shop_query_preferences'),mod('shop_reply_recovery'))


def run(args,kit):
    return {'mode':'model first and anonymous V1 arm routing'}
