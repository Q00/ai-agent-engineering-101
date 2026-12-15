import re
from types import SimpleNamespace
from pathlib import Path
def test(run,kit):
    patch=run.__globals__['patch'];p=Path('data/merchant_switch.py');src=p.read_text();new=patch(src);assert patch(new)==new
    ns={};exec(compile(new,str(p),'exec'),ns)
    calls=[];mem={};u={'sku':'G82c2dc86','name':'노르웨이산 자반고등어','unit':'test','expires_at':2000000000};left=[7*3600]
    def save(mp,s,g,price,**kw):mem.update(sku=s,grade=g,price=price,**kw)
    def checkout(*a):calls.append(1);return 'test-jwt',{}
    def unit(*a,**kw):return (left[0],u,2500,'C')
    m=SimpleNamespace(BUY=re.compile('결제서|사겠습니다'),COND=re.compile('아니'),checkout=checkout)
    c=SimpleNamespace(_m=lambda:m,normalize=lambda a:a,fetch_inv=lambda k:[u],catalog_map=lambda k:{},load_mem=lambda a:(None,dict(mem)),pick6=lambda *a:(unit(),'ok'),find_unit=unit,price_offer=lambda u,p,*a:p,save_mem=save,_kst=lambda e:'KST',_pick_grade=lambda q:'C',stock_brief=lambda *a:[])
    ask='고등어 C등급 소비기한과 먹기 괜찮은 상태인지 확인해 주세요. 괜찮으면 결제서 부탁드립니다.'
    r=ns['answer']({'text':ask},kit,c);assert r['state']=='input_required' and 'data' not in r and '2,500' in r['reply'] and not calls,r
    r=ns['answer']({'text':'그 가격과 기한으로 사겠습니다. 결제서 주세요.'},kit,c);assert r['data']['checkout_jwt']=='test-jwt' and len(calls)==1,r
    left[0]=25*3600
    r=ns['answer']({'text':ask},kit,c);assert r['data']['checkout_jwt']=='test-jwt' and len(calls)==2,r
    assert run({'mode':'dry_run'},kit)['ok'] and p.read_text()==src