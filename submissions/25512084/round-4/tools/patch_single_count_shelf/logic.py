import ast, os
from pathlib import Path
P=Path('data/merchant_grade_info.py')
B=Path('data/merchant_grade_info.shelf_v1.bak')
T=Path('data/merchant_grade_info.shelf_v1.tmp')
OLD="                shelf='소비기한 미표기' if e is None else '소비기한 '+core._kst(e)\n"
NEW=OLD+"                if e is not None:  # SINGLE_COUNT_SHELF_V1\n                    minutes=int((e-now)//60)\n                    hours,m=divmod(minutes,60)\n                    days,h=divmod(hours,24)\n                    remaining=(f'{days}일 ' if days else '')+f'{h}시간 {m}분'\n                    shelf+=f' (약 {remaining} 남음)'\n"
def change(src):
    if src.count(NEW)==1:return src
    if src.count(OLD)!=1 or 'SINGLE_COUNT_SHELF_V1' in src:raise ValueError('anchor changed')
    return src.replace(OLD,NEW,1)
def check(src):
    compile(src,str(P),'exec')
    f=[n for n in ast.parse(src).body if isinstance(n,ast.FunctionDef) and n.name=='_single_sku_count'][-1]
    now=100000
    snap={'u':('g3c4127d8','C',now+90060),'v':('g3c4127d8','B',None),'w':('g3c4127d8','A',now)}
    rows=[{'unit':k} for k in snap]
    class Core:
        def fetch_inv(self,k):return rows
        def find_unit(self,rr,*a):
            row=rr[0];uid=row['unit'];return (0,row,3100,snap[uid][1])
        def _kst(self,e):return '2026-12-09 09:21 KST'
    g={'_parse_count_units':lambda raw:snap,'_count_snapshot':lambda k:(snap,now)}
    exec(compile(ast.Module(body=[f],type_ignores=[]),'isolated','exec'),g)
    fn=g['_single_sku_count']; r=fn(Core(),None,'G3c4127d8',['A','B','C'])
    assert set(r)=={'reply','state'} and '결제서는 발급하지 않았습니다' in r['reply']
    for s in ['A등급 | 유효 재고 0개','B등급 | 3,100크레딧 | 소비기한 미표기 | 1개','C등급 | 3,100크레딧 | 소비기한 2026-12-09 09:21 KST (약 1일 1시간 1분 남음) | 1개']:assert s in r['reply']
    g['_count_snapshot']=lambda k:({},now)
    assert '확인하지 못했습니다' in fn(Core(),None,'G3c4127d8',['C'])['reply']
    return True
def run(args,kit):
    mode=args.get('mode','dry_run')
    if mode not in ('dry_run','apply'):return {'ok':False,'error':'invalid mode'}
    src=P.read_text();out=change(src);check(out)
    if mode=='apply' and out!=src:
        if getattr(kit,'testing',False):raise ValueError('no writes in tests')
        if P.read_text()!=src:raise ValueError('source changed')
        if not B.exists():B.write_text(src)
        T.write_text(out);os.replace(T,P)
    return {'ok':True,'changed':out!=src,'applied':mode=='apply' and out!=src,'isolated_checks':True}