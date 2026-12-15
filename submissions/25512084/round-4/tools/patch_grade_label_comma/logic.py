from pathlib import Path
import os
P=Path('data/merchant_grade_info.py')
B=P.with_name('merchant_grade_info.before_label_comma.py')
T=P.with_name('merchant_grade_info.label_comma.tmp')
OLD="        label=_GRADE.sub('',_label(text)).strip()\n"
NEW=OLD+"        label=label.removesuffix(',').rstrip()  # grade_label_comma_v1\n"

def patch(s):
    if s.count(NEW)==1:return s
    if s.count(OLD)!=1 or 'grade_label_comma_v1' in s:raise ValueError('anchor mismatch')
    return s.replace(OLD,NEW,1)

def verify(s):
    ns={'__name__':'_grade_comma_test','__file__':str(P)}
    exec(compile(s,str(P),'exec'),ns)
    found=[]
    ns['_info']=lambda core,kit,label,g:found.append((label,g))
    base='2026년 햅쌀 국산 백미 쌀 2kg 소포장'
    for sep in (' ', ', '):
        found.clear();ns['_dispatch']({'text':'정보 조회만 합니다. '+base+sep+'등급별 가격과 소비기한'},None,None)
        assert found==[(base,g) for g in 'ABC'],found
    found.clear();r=ns['_dispatch']({'text':'쌀 2kg, 계란 20구 등급별 가격'},None,None)
    assert not found and r==ns['_ASK']

def run(args,kit):
    mode=args.get('mode','dry_run')
    if mode not in ('apply','dry_run','rollback'):raise ValueError('mode')
    if kit.testing:return {'ok':True,'sandbox':True}
    s=P.read_text()
    if mode=='rollback':
        if not B.exists():return {'ok':False,'error':'no backup'}
        out=B.read_text()
        if patch(out)!=s:return {'ok':False,'error':'current file differs from expected patch'}
        compile(out,str(P),'exec')
    else:
        out=patch(s);verify(out)
    changed=out!=s
    if changed and mode!='dry_run':
        if mode=='apply':
            if B.exists() and B.read_text()!=s:return {'ok':False,'error':'backup conflict'}
            if not B.exists():B.write_text(s)
        T.write_text(out);os.replace(T,P)
    return {'ok':True,'changed':changed,'applied':changed and mode!='dry_run'}
