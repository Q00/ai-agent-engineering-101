import importlib.util,os,sys,time

def _find():
    d=os.getcwd()
    for _ in range(7):
        for cand in (os.path.join(d,'data','merchant_core.py'),os.path.join(d,'merchant_core.py')):
            if os.path.exists(cand):return cand
        d=os.path.dirname(d)
    raise AssertionError('core not found')

class K:
    testing=True;name='dariaklt';shop_url='https://x/';market='https://market.ourolabs.ai'
    def token(self,role):return 't'
    def sign_jwt(self,pay,role='shop'):return 'jwt.test'

def test(run,kit):
    p=_find()
    s=importlib.util.spec_from_file_location('mcore',p)
    c=importlib.util.module_from_spec(s);s.loader.exec_module(c)
    c._MT=os.path.getmtime(p);sys.modules['mcore']=c
    saved={}
    c.save_mem=lambda path,sku,grade,price:saved.update({'v':{'sku':sku,'grade':grade,'price':int(price)}})
    c.load_mem=lambda a:('k',saved.get('v'))
    c.fetch_inv=lambda k:[{'sku':'Gab7c8b3d','name':'계란 20구','grade':'B','list_price':9500,'cost':7000,'expires_at':time.time()+50*3600}]
    c.catalog_map=lambda k:{'gab7c8b3d':{'sku':'Gab7c8b3d','name':'계란 20구 B등급','grade':'B'}}
    k=K()
    try:
        c.answer({'text':'계란 20구 B등급 있나요?','context_id':'d1'},k)
    except Exception as e:
        raise AssertionError('CORE ERR: '+repr(e)[:300])
    r1=run({'text':'계란 20구 B등급 있나요?','context_id':'t1'},k)
    assert '계란' in r1.get('reply',''),('R1',r1)
    assert '9,500' in r1['reply'],('R1B',r1)
    r2=run({'text':'그 조건으로 결제서 보내주세요.','context_id':'t1'},k)
    assert r2.get('state')=='completed',('R2',r2)
    assert r2.get('data',{}).get('checkout_jwt')=='jwt.test',('R2B',r2)
    r3=run({'text':'안녕하세요','context_id':'zz9'},k)
    assert '재고' in r3.get('reply',''),('R3',r3)
    c.fetch_inv=lambda k:[]
    c.catalog_map=lambda k:{}
    r4=run({'text':'계란 있어요?','context_id':'zz10'},k)
    assert '판매 가능한 실재 재고가 없습니다' in r4.get('reply',''),('R4',r4)
