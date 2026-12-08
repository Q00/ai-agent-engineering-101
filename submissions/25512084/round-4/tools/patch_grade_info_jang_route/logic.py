import os,re,ast

def run(args,kit):
    path='data/merchant_grade_info.py'; mode=args.get('mode','dry_run')
    src=open(path,encoding='utf-8').read()
    marker='def run(args,kit):\n'
    if marker not in src:return {'ok':False,'reason':'run_not_found'}
    if '_GENERIC_JANG_ROUTE_V1' in src:return {'ok':True,'already':True,'applied':False}
    ins="""# GENERIC_JANG_ROUTE_V1\ndef _generic_jang_alias(args):\n    raw=str(args.get('text') or '')\n    if ('G65142db1' in raw or len(raw)>300 or not re.search(r'장류|된장|고추장|간장|청국장|우렁강된장',raw)):\n        return args\n    return dict(args, text='G65142db1 B등급 가격과 소비기한을 알려주세요. 결제서는 발급하지 마세요.')\n\n"""
    new=src.replace(marker,ins+marker,1)
    old="def run(args,kit):\n    recovery=_checkout_failure(args)\n    if recovery is not None:return recovery\n    args=_dadam_alias(args)"
    repl="def run(args,kit):\n    recovery=_checkout_failure(args)\n    if recovery is not None:return recovery\n    args=_generic_jang_alias(args)\n    args=_dadam_alias(args)"
    if old not in new:return {'ok':False,'reason':'run_pattern_not_found'}
    new=new.replace(old,repl,1)
    try:ast.parse(new)
    except Exception as e:return {'ok':False,'reason':'compile','error':str(e)}
    if mode!='apply':return {'ok':True,'applied':False,'dry_run':True}
    if not os.path.exists(path+'.bak'):open(path+'.bak','w',encoding='utf-8').write(src)
    open(path,'w',encoding='utf-8').write(new)
    return {'ok':True,'applied':True}
