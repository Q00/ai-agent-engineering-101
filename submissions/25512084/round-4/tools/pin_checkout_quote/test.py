def test(run,kit):
    module=run.__globals__
    out=run({'mode':'dry_run'},kit);assert out['ok'],out
    from pathlib import Path
    from types import SimpleNamespace as NS
    import time,re
    s,c=module['transform'](Path('data/merchant_switch.py').read_text(),Path('data/merchant_core.py').read_text());assert module['transform'](s,c)==(s,c)
    ns={};exec(s,ns)
    now=time.time();a=dict(sku='G08f8a849',unit='early',expires_at=now+5000,name='새청무 쌀 5kg');b=dict(a,unit='late',expires_at=now+9000);inv=[a,b];mem={};calls=[]
    def find(seq,cn,sku,g,n,budget=None,longest=False):
        if not seq:return None
        u=(max if longest else min)(seq,key=lambda x:x['expires_at']);return (u['expires_at']-n,u,10000,'C')
    def save(path,s,g,p,**kw):mem.update(sku=s,grade=g,price=p,**kw)
    def checkout(k,u,p,t,n):calls.append(u['unit']);return ('signed',{})
    m=NS(BUY=re.compile('구매|결제'),COND=re.compile('이면'),checkout=checkout)
    core=NS(_m=lambda:m,normalize=lambda a:a,fetch_inv=lambda k:inv,catalog_map=lambda k:{},load_mem=lambda a:('x',dict(mem)),find_unit=find,pick6=lambda q,i,c,n,g,b:(find(i,c,'',g,n),'ok'),price_offer=lambda u,p,q,x:p,save_mem=save,_kst=lambda x:str(x),_pick_grade=lambda q:'C')
    def ask(text):return ns['answer']({'text':text},None,core)
    r=ask('새청무 5kg C등급 소비기한 알려주세요. 결제서는 필요 없습니다.');assert 'data' not in r and mem['unit']=='late' and not calls
    r=ask('새청무 5kg C등급 구매');assert r['data']['checkout_jwt']=='signed' and calls==['late']
    inv[:]=[a];r=ask('새청무 5kg C등급 구매');assert '달라졌습니다' in r['reply'] and 'data' not in r and calls==['late']
    r=ask('새청무 5kg C등급 구매');assert r['state']=='completed' and calls==['late','early']
    m.checkout=lambda *args:(None,None);r=ask('새청무 5kg C등급 구매');assert r['state']=='input_required' and 'data' not in r