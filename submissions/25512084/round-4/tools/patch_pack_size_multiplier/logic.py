from pathlib import Path
import os
OLD='    for num,unit in _SIZES.findall(s.lower()):'
NEW="    s=re.sub(r'(?<=\\d)(kg|ml|g|l)\\s*[x×]\\s*(?=\\d)', r'\\1 ', s.lower())\n"+OLD

def patch(src):
    if NEW in src:return src
    if src.count(OLD)!=1:raise ValueError('size parser anchor mismatch')
    return src.replace(OLD,NEW,1)

def run(args,kit):
    mode=args.get('mode','dry_run')
    if mode not in ('dry_run','apply'):raise ValueError('invalid mode')
    p=Path('data/merchant_switch.py'); src=p.read_text(encoding='utf8'); out=patch(src)
    compile(out,str(p),'exec')
    changed=out!=src
    if changed and mode=='apply':
        p.with_name('merchant_switch.pre_pack_multiplier.py').write_text(src,encoding='utf8')
        tmp=p.with_name('merchant_switch.pack_multiplier.tmp'); tmp.write_text(out,encoding='utf8'); os.replace(tmp,p)
    return {'ok':True,'changed':changed,'applied':changed and mode=='apply'}
