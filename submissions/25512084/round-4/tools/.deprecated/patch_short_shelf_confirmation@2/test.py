import re
from pathlib import Path
from types import SimpleNamespace as NS
def test(run,kit):
    p=Path('data/merchant_switch.py');src=p.read_text();patch=run.__globals__['patch'];new=patch(src);assert new!=src and patch(new)==new
    ns={};exec(compile(new,str(p),'exec'),ns)
    calls=[];mem={};base={'sku':'G02f9f99c','name':'한상궁 총각김치 2kg'}
    a=dict(base,unit='C',expires_at=2000000000);b=dict(base,unit='B',expires_at=2000100000);inv=[a,b]
    def find(rows,cn,s,g,now,budget=None,longest=False):
        cs=[(3600 if x is a else 100*3600,x,3300 if x is a else 8400,x['unit']) for x in rows if g is None or x['unit']==g];return (max if longest else min)(cs,key=lambda x:x[0]) if cs else None
    def save(_,s,g,p,**kw):mem.update(sku=s,grade=g,price=p,**kw)
    def sign(*args):calls.append(args[1]['unit']);return 'fake',{}
    m=NS(BUY=re.compile('살게|결제서'),COND=re.compile('아니'),checkout=sign)
    c=NS(_m=lambda:m,normalize=lambda x:x,fetch_inv=lambda k:inv,catalog_map=lambda k:{},load_mem=lambda x:(None,dict(mem)),pick6=lambda *x:(find(inv,{},'',None,0,longest=True),'ok'),find_unit=find,price_offer=lambda u,p,*a:p,save_mem=save,_kst=lambda e:'KST',_pick_grade=lambda q:None,stock_brief=lambda *x:[])
    def ask(s):return ns['answer']({'text':s},kit,c)
    q='한상궁 총각김치 2kg 재고 있나요? 공지에 3,300원, 기한이 짧다고 봤는데 등급과 소비기한 확인 부탁드립니다. 확인되면 오늘 살게요.'
    r=ask(q);assert '3,300' in r['reply'] and '등급 C' in r['reply'] and 'data' not in r and not calls,r
    r=ask('그 가격과 등급 그대로 살게요. 결제서 주세요.');assert r.get('data',{}).get('checkout_jwt')=='fake' and calls==['C'],r
    inv.remove(a);mem.clear();r=ask(q);assert '일치하는' in r['reply'] and 'data' not in r and calls==['C'],r
    r=ask('한상궁 총각김치 2kg 소비기한 넉넉한 것으로 살게요.');assert r.get('data',{}).get('checkout_jwt')=='fake' and calls==['C','B'],r
    assert run({'mode':'dry_run'},kit)['ok'] and p.read_text()==src