from pathlib import Path
import os
P=Path('data/merchant_grade_info.py')
MARK='    # RICE_COMPARE_CHECKOUT_READ_V2'
END='    # RICE_COMPARE_CHECKOUT_V1'
GROUP='# SINGLE_SKU_PRICE_GROUPS_V1'
FLAG='    # RICE_COMPARE_CHECKOUT_READ_V3\n'
Q='[자가진단: 정보 조회 전용] 독도사랑 새청무 햅쌀 5kg B등급과 C등급 각각의 가격과 가장 긴 소비기한을 알려주세요. 가족이 먹을 거라 기한 넉넉한 걸로 보고 싶습니다. 결제서는 발급하지 마세요.'
def rep(s,a,b):
    if s.count(a)!=1:raise ValueError('unexpected anchor: '+a)
    return s.replace(a,b,1)
def transform(s):
    if FLAG in s:return s
    a,b=s.index(MARK),s.index(END,s.index(MARK))
    t=s[a:b]
    t=rep(t,"re.search(r'재고|수량',text)","re.search(r'재고|수량|가격|판매가',text)")
    old="                return _single_sku_count(core,_ReadKit(kit),'G08f8a849',['B','C'])"
    new=r'''                longest=bool(re.search(r'(?:가장|제일)\s*긴\s*(?:소비|유통)?\s*기한|기한[^.!?\n]{0,8}넉넉',text) and not re.search(r'이른|빠른|짧은|최단',text))
                if longest:
                    return _single_sku_count(core,_ReadKit(kit),'G08f8a849',['B','C'],longest=True)
'''+old
    t=rep(t,old,new)
    s=s[:a]+FLAG+t+s[b:]
    k=s.index(GROUP)
    t=s[k:]
    t=rep(t,'def _single_sku_count(core,kit,sku,grades):','def _single_sku_count(core,kit,sku,grades,*,longest=False):')
    t=rep(t,'            for key in keys:', '''            if longest and keys:
                finite=[k for k in keys if k[2] is not None]
                latest=max((k[2] for k in finite),default=None)
                keys=[k for k in keys if k[2]==latest]
            for key in keys:''')
    t=rep(t,"    return {'reply':f'SKU {sku.upper()} 유효 재고입니다", "    label='등급별 가장 긴 소비기한의 유효 재고' if longest else '유효 재고'\n    return {'reply':f'SKU {sku.upper()} {label}입니다")
    return s[:k]+t

def verify(src):
    d={'__name__':'isolated_rice_compare'}
    exec(compile(src,str(P),'exec'),d)
    sku='G08f8a849'
    inv=[dict(unit=u,sku=sku,grade=g,expires_at=e,p=p) for u,g,e,p in [('a','B',200,1100),('b','B',300,1200),('c','B',300,1300),('d','C',220,910),('e','C',500,950),('f','C',90,880)]]
    snap={r['unit']:(sku.lower(),r['grade'],r['expires_at']) for r in inv}
    class Core:
        def answer(self,a,k):return {'reply':'other','state':'input_required'}
        def fetch_inv(self,k):
            for attr in ('sign','sign_jwt','pay'):
                try:getattr(k,attr)
                except RuntimeError:continue
                raise AssertionError(attr)
            return inv
        def find_unit(self,rows,*a):
            r=rows[0];return 1,r,r['p'],r['grade']
        def _kst(self,e):return 'KST-'+str(e)
    d['_count_snapshot']=lambda k:(snap,100)
    def ask(q):return d['_dispatch']({'text':q},object(),Core())
    r=ask(Q);t=r['reply'];assert '등급별 가장 긴' in t and all(x in t for x in ('1,200','1,300','950','KST-300','KST-500')) and all(x not in t for x in ('1,100','910','880')) and not r.get('data'),r
    base=Q.replace('가장 긴 ','').replace(' 가족이 먹을 거라 기한 넉넉한 걸로 보고 싶습니다.','')
    for q in (base,base.replace('가격','재고'),base.replace('소비기한','가장 이른 소비기한')):
        t=ask(q)['reply'];assert '1,100' in t and '910' in t and '등급별 가장 긴' not in t,t
    for q in (Q+' 계란도 있나요?',Q+' G3c4127d8',Q+' B등급을 사겠습니다.',Q.replace('5kg','2kg'),Q.replace('발급하지 마세요','발급해 주세요')):
        assert '등급별 가장 긴' not in ask(q)['reply'],q
    d['_count_snapshot']=lambda k:({},100)
    assert '확인하지 못했습니다' in ask(Q)['reply']
    return 10

def run(args,kit):
    mode=args.get('mode','dry_run')
    if mode not in ('dry_run','apply'):raise ValueError('invalid mode')
    src=P.read_text(encoding='utf-8');out=transform(src)
    assert transform(out)==out
    checks=verify(out)
    applied=mode=='apply' and src!=out and not kit.testing
    if applied:
        bak=P.with_suffix('.py.rice_compare_v3.bak');tmp=P.with_suffix('.py.rice_compare_v3.tmp')
        bak.write_text(src,encoding='utf-8');tmp.write_text(out,encoding='utf-8')
        if P.read_text(encoding='utf-8')!=src:raise RuntimeError('source changed')
        os.replace(tmp,P)
    return {'ok':True,'checks':checks,'changed':out!=src,'applied':applied}
