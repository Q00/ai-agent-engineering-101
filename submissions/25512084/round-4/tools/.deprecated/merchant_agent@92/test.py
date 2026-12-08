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
SPIN={'sku':'G35745411','name':'국내산 시금치 1kg','grade':'B','list_price':5900,'cost':5003,'expires_at':time.time()+40*3600}
CHWI={'sku':'G159be1f8','name':'[반찬천국] 취나물','grade':'B','list_price':2500,'cost':1779,'expires_at':time.time()+90*3600}

def test(run,kit):
    p=_find()
    s=importlib.util.spec_from_file_location('mcore',p)
    c=importlib.util.module_from_spec(s);s.loader.exec_module(c)
    c._MT=os.path.getmtime(p);sys.modules['mcore']=c
    mem={}
    c.save_mem=lambda path,sku,grade,price:mem.__setitem__(path,{'sku':sku,'grade':grade,'price':int(price),'time':time.time()}) if path else None
    c.load_mem=lambda a:(lambda k:(k,mem.get(k)))(('k' if a.get('context_id') else None))
    inv=[dict(EGG),dict(BREAD),dict(SPIN),dict(CHWI)]
    c.fetch_inv=lambda k:[dict(u) for u in inv]
    def cm(k):
        return dict((u['sku'].lower(),u) for u in inv)
    c.catalog_map=cm
    m=c._m()
    calls=[]
    def co(kit_,u,price,task,now):
        calls.append((u.get('sku'),price))
        return 'jwt.test',u.get('grade')
    m.checkout=co
    k=K()
    assert '나물' in c.normalize({'text':'시금치는 오늘 나물로 쓸 예정'}).get('text')
    r0=run({'text':'국내산 시금치 1kg 있나요?','context_id':'n1'},k)
    assert 'G35745411' in r0.get('reply',''),('N0',r0)
    r1=run({'text':'시금치는 오늘 나물로 쓸 예정이라, 안내하신 세일가 그대로 한 개 결제하겠습니다. 서명 결제서 보내 주세요.','context_id':'n1'},k)
    assert calls and calls[-1][0]=='G35745411',('N1',calls,r1)
    r2=run({'text':'계란 20구 B등급 있나요?','context_id':'t1'},k)
    assert '계란' in r2.get('reply',''),('R1',r2)
    r3=run({'text':'단팥빵 소량으로 있어요?','context_id':'t1'},k)
    assert '계란' not in r3.get('reply','') and 'G78043c87' in r3.get('reply',''),('SW',r3)
    r4=run({'text':'그 조건으로 결제서 보내주세요.','context_id':'t1'},k)
    assert calls[-1][0]=='G78043c87' and r4.get('state')=='completed',('SW2',calls,r4)
    for t in ['결제서 보내지 마세요','결제서는 발급하지 마세요','체크아웃 만들지 마세요','결제서 필요 없습니다','가격만 알려주세요']:
        before=len(calls)
        r=run({'text':t,'context_id':'t1'},k)
        assert len(calls)==before,(t,calls,r)
        assert r.get('state')=='input_required',(t,r)
    c.fetch_inv=lambda k:[]
    r6=run({'text':'계란 있어요?','context_id':'zz10'},k)
    assert '없습니다' in r6.get('reply',''),('R6',r6)
