from pathlib import Path
P=Path('data/merchant_switch.py')
OLD='    if not got:\n        res,why=core.pick6(q,inv,cn,now,grade,budget)\n        if res:got=res\n'
NEW='    # EXACT_SKU_V1\n    if sk:\n        got=core.find_unit(inv,cn,sk.group(0).lower(),grade,now,budget)\n    elif not got:\n        res,why=core.pick6(q,inv,cn,now,grade,budget)\n        if res:got=res\n'

def run(args,kit):
    src=args['fixture'] if kit.testing else P.read_text(encoding='utf-8')
    if NEW in src: new=src
    elif src.count(OLD)==1:new=src.replace(OLD,NEW,1)
    else:return {'ok':False,'error':'unexpected selector source'}
    compile(new,str(P),'exec')
    if kit.testing:return {'ok':True,'source':new}
    applied=src!=new and args.get('mode')=='apply'
    if applied:
        P.with_suffix('.py.bak_exact_sku').write_text(src,encoding='utf-8')
        tmp=P.with_suffix('.py.exact_sku_tmp');tmp.write_text(new,encoding='utf-8');tmp.replace(P)
    return {'ok':True,'changed':src!=new,'applied':applied}
