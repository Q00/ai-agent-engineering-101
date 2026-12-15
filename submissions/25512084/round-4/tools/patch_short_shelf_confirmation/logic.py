from pathlib import Path
import os
OLD="    if got and _promo_price and re.search(r'공지|게시글|올리신|특가',q) and re.search(r'임박|짧',q):\n        _promo=int(_promo_price.group(1).replace(',',''))"
NEW="    if got and re.search(r'공지|게시글|올리신|특가',q) and re.search(r'임박|짧',q):\n        _promo=int(_promo_price.group(1).replace(',','')) if _promo_price else None"
OF='if _choice and _choice[2]==_promo and 0<_choice[0]<=24*3600:'
NF='if _choice and (_promo is None or _choice[2]==_promo) and 0<_choice[0]<=24*3600:'
def patch(s):
    if '# PROMO_SHORT_V2' not in s: raise ValueError('missing prerequisite')
    if NEW in s and NF in s: return s
    if s.count(OLD)!=1 or s.count(OF)!=1: raise ValueError('unexpected source')
    return s.replace(OLD,NEW,1).replace(OF,NF,1).replace('공지의 가격과 임박 조건이 모두 일치하는 판매 가능 재고는 확인되지 않았습니다.','요청하신 임박 조건에 맞는 판매 가능 재고는 확인되지 않았습니다.',1)
def run(args,kit):
    mode=args.get('mode','dry_run')
    if mode not in ('dry_run','apply'): return {'ok':False,'error':'invalid mode'}
    p=Path('data/merchant_switch.py')
    old=p.read_text(); new=patch(old); compile(new,str(p),'exec')
    changed=old!=new
    if changed and mode=='apply':
        p.with_name(p.name+'.bak_short_shelf_v3').write_text(old)
        tmp=p.with_name(p.name+'.tmp_short_shelf');tmp.write_text(new);os.replace(tmp,p)
    return {'ok':True,'changed':changed,'applied':changed and mode=='apply'}