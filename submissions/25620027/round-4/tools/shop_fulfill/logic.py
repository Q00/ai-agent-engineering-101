import base64,fcntl,hashlib,json,re,runpy,time
from pathlib import Path
from uuid import uuid4
import httpx
from eth_account import Account
from eth_account.messages import encode_defunct

AUTHENTICATED_CLEARANCE=True
ROOT=Path('state')

def load(name):
    return runpy.run_path('tools/'+name+'/logic.py')

def read(path,default):
    try:return json.loads(path.read_bytes())
    except (OSError,ValueError):return default

def save(path,value):
    tmp=path.with_suffix('.new')
    tmp.write_text(json.dumps(value,ensure_ascii=False)+'\n')
    tmp.replace(path)

def verify(token,payload,address):
    try:
        h,b,s=token.split('.')
        def dec(x):return base64.urlsafe_b64decode(x+'='*(-len(x)%4))
        return json.loads(dec(h)).get('alg')=='EIP191' and json.loads(dec(b))==payload and (
            Account.recover_message(encode_defunct(text=h+'.'+b),signature=dec(s)).lower()==address.lower())
    except (ValueError,TypeError,AttributeError):return False

def reservation(holds,u,task,now):
    entry=holds.get(u['unit'],{})
    return entry.get('until',0)>now and entry.get('task')!=task

def block(root,code,now,task):
    path=root/'checkout-blocks.json';old=read(path,{})
    with (root/'checkout-blocks.jsonl').open('a') as file:
        file.write(json.dumps({'reason':code,'ts':now,'task':task})+'\n')
    if code not in old or now-old[code]>=600:
        old[code]=now;save(path,old)
        with (root.parent/'notes.md').open('a') as file:
            file.write('\n[주인 알림] checkout 보류 · '+code+'\n')

EXPIRING=re.compile(r'임박|떨이|마감\s*특가')
NO_EXPIRING=re.compile(r'(?:임박|떨이|마감\s*특가)[^.!?]{0,20}(?:빼|제외|말고|안\s*사|사지\s*않)')


def sale_life(unit, text, now):
    if unit.get('kind')!='food':
        return True
    expires=unit.get('expires_at')
    if type(expires) not in (int,float) or expires<=now+1800:
        return False
    return (unit.get('grade')!='C' or expires>=now+10800
            or bool(EXPIRING.search(text) and not NO_EXPIRING.search(text)))


def issue(kit,task,request,units,book,previous,now,root,fetch,policy,quote,bargain):
    kernel=load('shop_checkout_fulfill_kernel')
    return kernel['issue'](kit,task,request,units,book,previous,now,root,fetch,policy,quote,bargain,
                           (read,save,verify,reservation,block,sale_life))


def build(kit,task,request,units,items,book,previous,now):
    policy=load('shop_checkout_pricing');quote=load('shop_quote')['price'];bargain=load('shop_bargain')['decide']
    with (ROOT/'checkout-reservations.lock').open('a') as lock,httpx.Client(base_url=kit.market,timeout=4,trust_env=False) as c:
        fcntl.flock(lock,fcntl.LOCK_EX)
        def get(path):
            auth={'Authorization':'Bearer '+kit.token('shop')} if path=='/api/inventory' else None
            result=c.get(path,headers=auth);result.raise_for_status();return result.json()
        return issue(kit,task,request,units,book,previous,int(now),ROOT,get,policy,quote,bargain)

def run(args,kit):
    if args.get('op')=='p1_life_fixture' and kit.testing:
        unit={'kind':'food','expires_at':args['seconds']+100,'grade':args['grade']}
        return {'allowed':sale_life(unit,args['text'],100)}
    return build(kit,args['task'],args['request'],args['units'],args['items'],args['price_book'],args.get('previous'),args['now'])
