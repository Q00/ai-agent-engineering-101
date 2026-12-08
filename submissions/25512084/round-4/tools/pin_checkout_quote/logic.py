from pathlib import Path
import os
TAG='# QUOTE_PIN_V1'
PIN='''    # QUOTE_PIN_V1
    exp=u.get('expires_at')
    confirm=bool(not refuse and BUY.search(q) and not COND.search(q))
    previous=mem if mem and mem.get('sku')==s and mem.get('grade')==ug and mem.get('unit') else None
    if confirm and previous and not re.search(r'넉넉|더\\s*긴|길게|오래|여유',q):
        certain=[z for z in inv if z.get('unit')==previous['unit'] and z.get('expires_at')==previous.get('expires_at')]
        pinned=core.find_unit(certain,cn,s,ug,now,budget)
        if pinned:
            left,u,p,ug=pinned
            p=core.price_offer(u,p,q,(left<=48*3600 or (ug=='C' and left<=96*3600)))
            exp=u.get('expires_at')
    changed=bool(confirm and previous and (exp!=previous.get('expires_at') or p!=previous.get('price')))
    core.save_mem(mp,s,ug,p,unit=u.get('unit'),expires_at=exp)
'''
REF='    if refuse:\n        return {\'reply\':\'알겠습니다. 결제서는 발급하지 않았습니다. \'+det'
ALT="    if changed:\n        return {'reply':'앞서 안내한 가격 또는 소비기한과 조건이 달라졌습니다. 결제서는 아직 발급하지 않았습니다. '+det+' 이 조건으로 구매하실지 확인해 주세요.','state':'input_required'}\n"
FAIL="    if not jwt:\n        return {'reply':'선택한 재고가 잠시 보류 중이라 결제서를 발급하지 않았습니다. 잠시 후 다시 말씀해 주세요.','state':'input_required'}\n"
def transform(s,c):
    if TAG in s:
        if 'expires_at=exp)' not in s or 'expires_at=None' not in c: raise ValueError('partial patch')
        return s,c
    def one(x,a,b):
        if x.count(a)!=1:raise ValueError('source shape changed: '+a)
        return x.replace(a,b,1)
    s=one(s,'    core.save_mem(mp,s,ug,p)\n',PIN)
    s=one(s,REF,ALT+REF)
    marker='    jwt,claim=m.checkout(kit,u,p,task,now)\n'
    s=one(s,marker,marker+FAIL)
    c=one(c,'def save_mem(path,sku,grade,price):','def save_mem(path,sku,grade,price,unit=None,expires_at=None):')
    c=one(c,"'price':int(price),'time':time.time()},f)","'price':int(price),'time':time.time(),'unit':unit,'expires_at':expires_at},f)")
    return s,c

def run(args,kit):
    mode=args.get('mode','dry_run')
    if mode not in ('apply','dry_run'):return {'ok':False,'error':'invalid mode'}
    paths=[Path('data/merchant_switch.py'),Path('data/merchant_core.py')]
    try:
        old=[p.read_text(encoding='utf8') for p in paths];new=transform(*old)
        for p,s in zip(paths,new):compile(s,str(p),'exec')
        changed=tuple(old)!=new
        if changed and mode=='apply' and not kit.testing:
            for p,o,s in zip(paths,old,new):
                Path(str(p)+'.quote.bak').write_text(o,encoding='utf8');Path(str(p)+'.quote.tmp').write_text(s,encoding='utf8')
            for p in reversed(paths):os.replace(str(p)+'.quote.tmp',p)
        return {'ok':True,'changed':changed,'applied':changed and mode=='apply' and not kit.testing}
    except (OSError,ValueError,SyntaxError) as e:return {'ok':False,'error':str(e)}