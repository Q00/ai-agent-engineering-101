import ast, os
from pathlib import Path
P=Path('data/merchant_grade_info.py')
TAG='# SINGLE_SKU_PRICE_GROUPS_V1'
ADD='''
# SINGLE_SKU_PRICE_GROUPS_V1
def _single_sku_count(core,kit,sku,grades):
    from collections import Counter
    s=sku.lower()
    try:
        inv=core.fetch_inv(kit)
        observed=_parse_count_units({'units':inv})
        snapshot,now=_count_snapshot(kit)
        if observed!=snapshot:raise ValueError('inventory changed')
        groups=Counter()
        for row in inv:
            uid=row['unit']
            x,g,e=snapshot[uid]
            if x!=s or g not in grades or (e is not None and e<=now):continue
            hit=core.find_unit([row],{},s,g,now)
            if not hit:raise ValueError('price unavailable')
            left,u,p,grade=hit
            if u.get('unit')!=uid or grade!=g or type(p) is not int or p<=0:raise ValueError('invalid price')
            groups[g,p,e]+=1
        lines=[]
        for grade in grades:
            keys=sorted((k for k in groups if k[0]==grade),key=lambda k:(float('inf') if k[2] is None else k[2],k[1]))
            if not keys:lines.append(f'{grade}등급 | 유효 재고 0개')
            for key in keys:
                _,p,e=key
                shelf='소비기한 미표기' if e is None else '소비기한 '+core._kst(e)
                lines.append(f'{grade}등급 | {p:,}크레딧 | {shelf} | {groups[key]}개')
        if len(lines)>30:raise ValueError('too many groups')
    except Exception:
        return {'reply':'현재 가격·기한별 재고 수량을 확인하지 못했습니다. 결제서는 발급하지 않았습니다. 잠시 뒤 다시 문의해 주세요.','state':'input_required'}
    return {'reply':f'SKU {sku.upper()} 유효 재고입니다(결제서 발급으로 보류된 재고 포함 가능). 결제서는 발급하지 않았습니다.\\n'+'\\n'.join(lines),'state':'input_required'}
'''
def verify():
    import types
    env={};exec(ADD,env)
    sku='g3c4127d8';now=100
    inv=[dict(unit=u,sku=sku,grade=g,expires_at=e,list_price=p) for u,g,e,p in [('a','C',200,3100),('b','C',300,3600),('c','C',300,3600),('old','C',99,1000),('d','B',None,4490)]]
    snap={r['unit']:(r['sku'],r['grade'],r['expires_at']) for r in inv}
    env['_parse_count_units']=lambda raw:{r['unit']:(r['sku'],r['grade'],r['expires_at']) for r in raw['units']}
    env['_count_snapshot']=lambda k:(snap,now)
    core=types.SimpleNamespace(fetch_inv=lambda k:inv,find_unit=lambda rows,cat,s,g,n:(50,rows[0],rows[0]['list_price'],g),_kst=lambda e:f'{e} KST')
    f=env['_single_sku_count'];r=f(core,None,sku,['A','B','C']);lines=r['reply'].splitlines()
    assert 'data' not in r and r['state']=='input_required'
    assert lines[1:]==['A등급 | 유효 재고 0개','B등급 | 4,490크레딧 | 소비기한 미표기 | 1개','C등급 | 3,100크레딧 | 소비기한 200 KST | 1개','C등급 | 3,600크레딧 | 소비기한 300 KST | 2개']
    env['_count_snapshot']=lambda k:({},now)
    assert '확인하지 못했습니다' in f(core,None,sku,['C'])['reply']
    env['_count_snapshot']=lambda k:(snap,now)
    core.find_unit=lambda *a:None
    assert '확인하지 못했습니다' in f(core,None,sku,['C'])['reply']
def candidate(source):
    if TAG in source:
        if not source.rstrip().endswith(ADD.strip()):raise ValueError('unexpected existing patch')
        return source
    tree=ast.parse(source)
    funcs={n.name:n for n in tree.body if isinstance(n,ast.FunctionDef)}
    dispatch=funcs['_dispatch']
    if not {'_single_sku_count','_parse_count_units','_count_snapshot','_sku_count_request'}<=funcs.keys() or not any(isinstance(n,ast.Call) and isinstance(n.func,ast.Name) and n.func.id=='_single_sku_count' for n in ast.walk(dispatch)):
        raise ValueError('unsupported source')
    out=source.rstrip()+'\n'+ADD
    compile(out,str(P),'exec');return out
def run(args,kit):
    mode=args.get('mode','dry_run')
    if mode not in ('dry_run','apply'):raise ValueError('invalid mode')
    verify()
    src=P.read_text(encoding='utf8');out=candidate(src)
    core=ast.parse(P.with_name('merchant_core.py').read_text(encoding='utf8'))
    defs={n.name:n for n in core.body if isinstance(n,ast.FunctionDef)}
    if [a.arg for a in defs['find_unit'].args.args][:5]!=['inv','cn','sku','grade','now'] or not {'fetch_inv','_kst'}<=defs.keys():raise ValueError('unsupported core pricing signature')
    applied=mode=='apply' and out!=src
    if applied:
        bak=Path(str(P)+'.stockgroups.bak');tmp=Path(str(P)+'.stockgroups.tmp')
        if P.read_text(encoding='utf8')!=src:raise ValueError('concurrent edit')
        with bak.open('x',encoding='utf8') as f:f.write(src)
        tmp.write_text(out,encoding='utf8');os.replace(tmp,P)
    return {'ok':True,'applied':applied,'candidate_changed':out!=src,'fixtures':['split prices and expiry','zero grade','no expiry','expired excluded','snapshot drift','pricing unavailable']}
