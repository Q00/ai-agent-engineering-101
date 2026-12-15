from pathlib import Path
import os
TAG='# CHECKOUT_RECOVERY_GUIDANCE_V1'
R=r'서명\s*검증|결제\s*(?:오류|실패|가\s*안\s*됐)|재발급|다시\s*발급|새로\s*발급'
def patch(s):
    if TAG in s:return s
    changes=[('    try:\n        jwt,claim=_signed_switch(kit,u,p,task,now,core)',f'    {TAG}\n    recovery=bool(re.search({R!r},q))\n    try:\n        jwt,claim=_signed_switch(kit,u,p,task,now,core,recovery=recovery)'),('    if not jwt:\n        # HOLD_ALT_V1:',"    if not jwt:\n        if recovery:\n            return {'reply':'기존 결제서를 확인하지 못해 새로 발급하지 않았습니다. 처음 결제서를 받은 task에서 원문 재전송을 요청해 주세요. 이미 송금했거나 송금 여부가 불확실하면 다시 송금하지 마세요.','state':'input_required'}\n        # HOLD_ALT_V1:"),("    return {'reply':det+' 서명 결제서를 함께 드립니다.","    if recovery:\n        return {'reply':det+' 기존 서명 결제서 원문을 다시 첨부했습니다. 이미 송금했거나 송금 여부가 불확실하면 다시 송금하지 마세요. 검증 오류가 계속되면 정산 실패 항목이나 공개 거래 해시가 있는 경우 알려 주세요.','data':{'checkout_jwt':jwt,'item':u['sku'],'price':p,'claim':claim},'state':'completed'}\n    return {'reply':det+' 서명 결제서를 함께 드립니다."),('def _signed_switch(kit,u,p,task,now,core):','def _signed_switch(kit,u,p,task,now,core,recovery=False):'),("        payload=dict(id='checkout-'+uuid.uuid4().hex,shop=kit.name,shop_url=kit.shop_url,item=sku,price=p,task=task,currency='credits',iat=int(now),unit=unit,claim=claim)","        if recovery:return None,None\n        payload=dict(id='checkout-'+uuid.uuid4().hex,shop=kit.name,shop_url=kit.shop_url,item=sku,price=p,task=task,currency='credits',iat=int(now),unit=unit,claim=claim)")]
    for a,b in changes:
        if s.count(a)!=1:raise ValueError('checkout anchor changed: '+a[:65])
        s=s.replace(a,b)
    return s

def run(args,kit):
    mode=args.get('mode','dry_run')
    if mode not in ('dry_run','apply'):raise ValueError('mode')
    p=Path('data/merchant_switch.py');s=p.read_text();n=patch(s);compile(n,str(p),'exec')
    assert patch(n)==n
    if mode=='apply' and n!=s:
        Path('data/merchant_switch.before_recovery_guidance.py').write_text(s)
        t=Path('data/merchant_switch.recovery.tmp');t.write_text(n);os.replace(t,p)
    return {'ok':True,'changed':n!=s,'applied':mode=='apply' and n!=s}