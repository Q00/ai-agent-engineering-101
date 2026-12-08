from pathlib import Path
import os
MARK='# SHORT_SHELF_CONFIRM_V1'
ANCHOR='    confirm=bool(not refuse and BUY.search(q) and not COND.search(q))'
GUARD=r'''    # SHORT_SHELF_CONFIRM_V1
    _pending_short=bool(exp and 0<left<=24*3600 and re.search(r'괜찮(?:으면|다면|을지)|문제\s*없(?:으면|다면)|조건이\s*맞으면',q) and re.search(r'소비\s*기한|유통\s*기한|남은\s*기한|먹기|상태',q))
'''
BODY="    if _pending_short and not refuse:\n        return {'reply':'소비기한 임박 상품입니다. '+det+' 안내한 등급과 소비기한으로 구매하시겠다면 확인해 주세요. 아직 결제서는 발급하지 않았습니다.','state':'input_required'}\n"
TARGET='    if changed:\n'
def patch(src):
    if MARK in src:return src
    if src.count(ANCHOR)!=1 or src.count(TARGET)!=1:raise ValueError('unexpected switch source')
    return src.replace(ANCHOR,GUARD+ANCHOR.replace('not refuse','not _pending_short and not refuse'),1).replace(TARGET,BODY+TARGET,1)
def run(args,kit):
    mode=args.get('mode','dry_run')
    if mode not in ('dry_run','apply'):return {'ok':False,'error':'invalid mode'}
    p=Path('data/merchant_switch.py');old=p.read_text();new=patch(old);compile(new,str(p),'exec')
    if new!=old and mode=='apply':
        p.with_name(p.name+'.bak_short_shelf').write_text(old)
        tmp=p.with_name(p.name+'.tmp_short_shelf');tmp.write_text(new);os.replace(tmp,p)
    return {'ok':True,'changed':new!=old,'applied':new!=old and mode=='apply'}