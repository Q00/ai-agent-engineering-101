from pathlib import Path
import re
P=Path('data/merchant_core.py')

def patch(src):
    for sku,g,m in [('sku','ug','_m()'),('s','g','m')]:
        old=f'if ({sku},{g}) in {m}.GRADE_CAP:p=min(p,{m}.GRADE_CAP[({sku},{g})])'
        alt=old.replace('if ','elif ',1).replace(f'({sku},{g})',f'({sku},{g}.lower())')
        src=re.sub(r'^([ \t]*)'+re.escape(old)+r'$(?!\n[ \t]*'+re.escape(alt)+r'$)',lambda x:x.group(0)+'\n'+x.group(1)+alt,src,flags=re.M)
    return src

def run(args,kit):
    src=args['fixture'] if kit.testing else P.read_text(encoding='utf-8')
    new=patch(src)
    compile(new,str(P),'exec')
    if kit.testing:return {'source':new}
    applied=new!=src and not args.get('dry_run')
    if applied:
        P.with_suffix('.py.cap_backup').write_text(src,encoding='utf-8')
        tmp=P.with_suffix('.py.cap_tmp');tmp.write_text(new,encoding='utf-8');tmp.replace(P)
    return {'ok':True,'changed':new!=src,'applied':applied}
