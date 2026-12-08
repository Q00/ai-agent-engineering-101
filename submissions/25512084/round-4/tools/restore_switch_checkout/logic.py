from pathlib import Path
import os
HELPER=r'''
# SWITCH_CHECKOUT_V1
import fcntl,json,os,uuid,math
from pathlib import Path
_SWITCH_BUY=re.compile(r'살게|사겠|구매\s*(?:하겠|할게|합니다|확정|원합니다)|주문\s*(?:하겠|할게|합니다|확정)|결제\s*(?:하겠|할게|합니다)|(?:결제서|체크아웃|checkout)[^?\n]{0,16}(?:부탁|보내\s*주|발급\s*해\s*주|주세요)',re.I)
_SWITCH_NO=re.compile(r'환불|반품|취소|가격만|정보만|(?:구매|결제)\s*하지\s*않|아직\s*(?:구매|결제)\s*(?:안|못)',re.I)
def _explicit_buy(q):
    return bool(_SWITCH_BUY.search(q) and not (_SWITCH_NO.search(q) or REFUSE.search(q)))

def _signed_switch(kit,u,p,task,now,core):
    unit=u.get('unit');sku=u.get('sku');claim=str(u.get('grade') or '').upper()
    if not (unit and sku and claim in ('A','B','C') and type(p) is int and p-p//100-210>0 and isinstance(task,str) and task.strip()):return None,None
    now=time.time(); expiry=u.get('expires_at'); stop=float(expiry) if expiry is not None else now+900
    if not math.isfinite(stop) or stop<=now:return None,None
    path=Path(core._hp())
    with path.with_suffix('.lock').open('a') as fd:
        fcntl.flock(fd,fcntl.LOCK_EX)
        d=json.loads(path.read_text()) if path.exists() else {}
        d={k:v for k,v in d.items() if float(v['exp'])>now}
        key=[task,sku,p,claim,kit.shop_url]
        prior=d.get(unit)
        if prior:
            if prior.get('checkout_key')==key and prior.get('jwt'):return prior['jwt'],claim
            return None,None
        payload=dict(id='checkout-'+uuid.uuid4().hex,shop=kit.name,shop_url=kit.shop_url,item=sku,price=p,task=task,currency='credits',iat=int(now),unit=unit,claim=claim)
        for k in ('cert','certificate','unit_cert'):
            if u.get(k):payload['cert']=u[k];break
        jwt=kit.sign_jwt(payload,'shop')
        if not isinstance(jwt,str) or len(jwt.split('.'))!=3 or not all(jwt.split('.')):return None,None
        d[unit]=dict(task=task,exp=min(stop,now+900),checkout_key=key,jwt=jwt)
        tmp=path.with_suffix('.switch.tmp');tmp.write_text(json.dumps(d));os.replace(tmp,path)
        return jwt,claim
'''

def patch(src):
    if '# SWITCH_CHECKOUT_V1' in src:return src
    pairs=[("task=args.get('task_id')","task=args.get('task_id') or args.get('context_id')"),('if not (BUY.search(q) and not COND.search(q)):', 'if not (_explicit_buy(q) and not COND.search(q)):'),('jwt,claim=m.checkout(kit,u,p,task,now)','try:\n        jwt,claim=_signed_switch(kit,u,p,task,now,core)\n    except Exception:\n        return {\'reply\':\'지금 결제서를 발급하지 못했습니다. 잠시 후 다시 시도해 주세요.\',\'state\':\'input_required\'}'),('그대로 결제하시면 됩니다.','이 상품과 가격으로 구매자 주문을 연 뒤 함께 드린 결제서를 사용해 주세요.')]
    for old,new in pairs:
        if src.count(old)!=1:raise ValueError('marker mismatch: '+old)
        src=src.replace(old,new,1)
    return src+'\n'+HELPER

def run(args,kit):
    mode=args.get('mode','dry_run')
    if mode not in ('dry_run','apply'):return {'ok':False,'error':'mode'}
    p=Path('data/merchant_switch.py');src=p.read_text();out=patch(src);compile(out,str(p),'exec');changed=out!=src
    if changed and mode=='apply':
        p.with_suffix('.pre_checkout_v1.bak').write_text(src)
        tmp=p.with_suffix('.checkout_v1.tmp');tmp.write_text(out);os.replace(tmp,p)
    return {'ok':True,'changed':changed,'applied':changed and mode=='apply'}
