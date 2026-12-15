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

EGG={'sku':'Gab7c8b3d','name':'계란 20구','grade':'B','list_price':9500,'cost':7000,'expires_at':time.time()+50*3600}
BREAD={'sku':'G78043c87','name':'신라명과 단팥빵','grade':'B','list_price':7800,'cost':5000,'expires_at':time.time()+60*3600}
CN={'gab7c8b3d':{'sku':'Gab7c8b3d','name':'계란 20구 B등급','grade':'B'},'g78043c87':{'sku':'G78043c87','name':'신라명과 단팥빵 B등급','grade':'B'}}

def test(run,kit):
    p=_find()
    s=importlib.util.spec_from_file_location('mcore',p)
    c=importlib.util.module_from_spec(s);s.loader.exec_module(c)
    c._MT=os.path.getmtime(p);sys.modules['mcore']=c
    mem={}
    c.save_mem=lambda path,sku,grade,price:mem.__setitem__(path,{'sku':sku,'grade':grade,'price':int(price),'time':time.time()}) if path else None
    c.load_mem=lambda a:(lambda k:(k,mem.get(k)))(('k' if a.get('context_id') else None))
    inv=[dict(EGG),dict(BREAD)]
    c.fetch_inv=lambda k:[dict(u) for u in inv]
    c.catalog_map=lambda k:dict(CN)
    m=c._m()
    calls=[]
    def co(kit_,u,price,task,now):
        calls.append((u.get('sku'),price))
        return 'jwt.test',u.get('grade')
    m.checkout=co
    k=K()
    r1=run({'text':'계란 20구 B등급 있나요?','context_id':'t1'},k)
    assert '계란' in r1.get('reply',''),('R1',r1)
    assert calls==[],('R1C',calls)
    r2=run({'text':'단팥빵 소량으로 있어요?','context_id':'t1'},k)
    assert '계란' not in r2.get('reply',''),('SW1',r2)
    assert 'G78043c87' in r2.get('reply',''),('SW2',r2)
    assert calls==[],('SW3',calls,r2)
    r3=run({'text':'그 조건으로 결제서 보내주세요.','context_id':'t1'},k)
    assert r3.get('state')=='completed',('R3',r3)
    assert calls and calls[-1][0]=='G78043c87',('R3C',calls,r3)
    for t in ['결제서 보내지 마세요','결제서는 발급하지 마세요','체크아웃 만들지 마세요','결제서 필요 없습니다','가격만 알려주세요']:
        before=len(calls)
        r=run({'text':t,'context_id':'t1'},k)
        assert len(calls)==before,(t,calls,r)
        assert 'data' not in r or not r.get('data'),(t,r)
        assert r.get('state')=='input_required',(t,r)
    r4=run({'text':'계란 있어요?','context_id':'t1'},k)
    assert '계란' in r4.get('reply',''),('BACK',r4)
    c.fetch_inv=lambda k:[]
    c.catalog_map=lambda k:{}
    r6=run({'text':'계란 있어요?','context_id':'zz10'},k)
    assert '판매 가능한 실재 재고가 없습니다' in r6.get('reply',''),('R6',r6)
    assert calls and len(calls)==1,('FINAL',calls)
