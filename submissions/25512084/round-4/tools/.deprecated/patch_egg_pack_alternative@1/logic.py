from pathlib import Path
import re
P=Path('data/merchant_switch.py')
MARK='# SMALL_EGG_PACK_V1'
HOOK='    mp,mem=core.load_mem(args)\n'
HELP=r'''
# SMALL_EGG_PACK_V1
def _small_egg_pack(q, inv, cn, now, grade, budget, core):
    if re.search(r'환불|반품|취소',q):return None
    size40=bool(re.search(r'40\s*구',q))
    exclude=bool(re.search(r'40\s*구\s*(?:제품\s*)?(?:말고|제외|빼고|아닌)',q))
    small=bool(re.search(r'(?:더\s*)?작은\s*포장|소\s*포장|적은\s*수량|작은\s*팩',q))
    egg=bool(re.search(r'계란|달걀|특란|유정란|등급란',q))
    if not (exclude or (small and (egg or size40))):return None
    explicit_id=re.search(r'(?i)g[0-9a-f]{8}',q)
    if explicit_id and explicit_id[0].lower()!='g02595b69':return None
    nums={int(n) for n in re.findall(r'(?<!\d)(\d+)\s*구',q) if int(n)!=40}
    choices=[]
    for u in inv:
        s=str(u.get('sku') or '').lower()
        name=str(u.get('name') or cn.get(s,{}).get('name') or '')
        m=re.search(r'(?<!\d)(\d+)\s*구',name)
        if not (m and re.search(r'계란|달걀|특란|유정란|등급란',name)):continue
        n=int(m[1]); exp=u.get('expires_at')
        if not (0<n<40 and (not nums or n in nums) and exp):continue
        got=core.find_unit([u],cn,s,grade,now,budget)
        if got and got[0]>0:choices.append((n,got,name))
    if not choices:
        msg='40구보다 작은 포장의 계란 중 말씀하신 조건에 맞는 재고는 현재 확인되지 않습니다.'
    else:
        _, (left,u,p,g), name=min(choices,key=lambda v:(v[0],-v[1][0],v[1][2]))
        msg=f'{name} | SKU {u["sku"]} | 가격 {p:,}크레딧 | 등급 {g} | 소비기한 {core._kst(u["expires_at"])} (잔여 {int(left//3600)}시간). 구매를 원하시면 이 상품명과 등급을 말씀해 주세요.'
    for kind in ('세탁세제','주방세제'):
        if re.sub(r'\s+','',kind) in re.sub(r'\s+','',q):
            names=[re.sub(r'\s+','',''+str(u.get('name') or cn.get(str(u.get('sku','')).lower(),{}).get('name') or '')) for u in inv]
            if not any((kind=='세탁세제' and ('세탁' in n or '빨래' in n) and '세제' in n) or (kind=='주방세제' and ('주방' in n or '식기' in n) and '세제' in n) for n in names):
                msg+=' '+kind+'는 현재 확인된 재고가 없습니다.'
    return {'reply':msg+' 결제서는 발급하지 않았습니다.','state':'input_required'}
'''
CALL='    _pack=_small_egg_pack(q,inv,cn,now,grade,budget,core)\n    if _pack is not None:return _pack\n'
def patch(s):
    if MARK in s:return s
    if s.count(HOOK)!=1 or s.count('def answer(args,kit,core):')!=1:raise ValueError('unexpected source')
    out=s.replace('def answer(args,kit,core):',HELP+'\n\ndef answer(args,kit,core):',1).replace(HOOK,CALL+HOOK,1)
    compile(out,str(P),'exec');return out

def run(args,kit):
    mode=args.get('mode','dry_run')
    if mode not in ('dry_run','apply'):return {'ok':False}
    s=P.read_text();out=patch(s);changed=s!=out
    if mode=='apply' and changed and not kit.testing:
        Path('data/merchant_switch.packbak').write_text(s)
        tmp=Path('data/merchant_switch.packtmp');tmp.write_text(out);tmp.replace(P)
    return {'ok':True,'changed':changed,'applied':changed and mode=='apply' and not kit.testing}
