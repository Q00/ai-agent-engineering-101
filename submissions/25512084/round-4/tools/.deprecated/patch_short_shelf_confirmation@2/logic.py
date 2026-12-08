from pathlib import Path
import os
MARK='# PROMO_SHORT_V2'
GATE='    if not got:\n        brief=core.stock_brief'
INSERT=r'''    # PROMO_SHORT_V2
    _promo_price=re.search(r'([\d,]+)\s*(?:크레딧|원)',q)
    if got and _promo_price and re.search(r'공지|게시글|올리신|특가',q) and re.search(r'임박|짧',q):
        _promo=int(_promo_price.group(1).replace(',',''))
        _sku=str(got[1].get('sku','')).lower()
        _matches=[]
        for _unit in inv:
            _choice=core.find_unit([_unit],cn,_sku,grade,now,budget)
            if _choice and _choice[2]==_promo and 0<_choice[0]<=24*3600:
                _matches.append(_choice)
        if not _matches:
            return {'reply':'공지의 가격과 임박 조건이 모두 일치하는 판매 가능 재고는 확인되지 않았습니다. 다른 조건으로 결제서를 발급하지 않았습니다.','state':'input_required'}
        got=min(_matches,key=lambda x:x[0])
'''
def patch(src):
    if MARK in src:return src
    old='조건이\\s*맞으면'
    if src.count(GATE)!=1 or src.count(old)!=1 or '# SHORT_SHELF_CONFIRM_V1' not in src:raise ValueError('unexpected switch source')
    return src.replace(GATE,INSERT+GATE,1).replace(old,old+'|확인(?:되면|된다면|한\\s*뒤)',1)
def run(args,kit):
    mode=args.get('mode','dry_run')
    if mode not in ('dry_run','apply'):return {'ok':False,'error':'invalid mode'}
    p=Path('data/merchant_switch.py');old=p.read_text();new=patch(old);compile(new,str(p),'exec')
    if new!=old and mode=='apply':
        p.with_name(p.name+'.bak_short_shelf_v2').write_text(old)
        tmp=p.with_name(p.name+'.tmp_short_shelf');tmp.write_text(new);os.replace(tmp,p)
    return {'ok':True,'changed':new!=old,'applied':new!=old and mode=='apply'}