from pathlib import Path
P=Path('data/merchant_switch.py')
OLD="    if not jwt:\n        return {'reply':'선택한 재고가 잠시 보류 중이라 결제서를 발급하지 않았습니다. 잠시 후 다시 말씀해 주세요.','state':'input_required'}\n"
NEW='''    if not jwt:
        # HOLD_ALT_V1: other units are information only until the buyer confirms.
        msg='선택한 재고가 잠시 보류 중이라 결제서를 발급하지 않았습니다.'
        try:
            free=core.filter_held([z for z in inv if z.get('unit') and z.get('unit')!=u.get('unit')],task)
            alt=core.find_unit(free,cn,s,grade,now,budget,longest=_lq7)
            if alt:
                _,au,ap,ag=alt
                ex=au.get('expires_at')
                detail=f"같은 상품의 다른 유닛: {ag}등급, {ap:,}크레딧, 소비기한 {core._kst(ex)}."
                core.save_mem(mp,s,ag,ap,unit=au.get('unit'),expires_at=ex)
                return {'reply':msg+' '+detail+' 이 조건으로 구매하실지 다시 확인해 주세요.','state':'input_required'}
        except Exception:
            pass
        return {'reply':msg+' 잠시 후 다시 말씀해 주세요.','state':'input_required'}
'''
def patch(s):
    if '# HOLD_ALT_V1' in s:return s
    if s.count(OLD)!=1:raise ValueError('unexpected checkout fallback')
    r=s.replace(OLD,NEW,1);compile(r,str(P),'exec');return r

def run(args,kit):
    if kit.testing:return {'ok':True,'isolated':True}
    mode=args.get('mode','dry_run')
    if mode not in ('dry_run','apply'):raise ValueError('invalid mode')
    old=P.read_text(encoding='utf8');new=patch(old)
    if mode=='apply' and old!=new:
        P.with_suffix('.py.hold_alt.bak').write_text(old,encoding='utf8')
        tmp=P.with_suffix('.py.hold_alt.tmp');tmp.write_text(new,encoding='utf8');tmp.replace(P)
    return {'ok':True,'changed':old!=new,'applied':mode=='apply' and old!=new}
