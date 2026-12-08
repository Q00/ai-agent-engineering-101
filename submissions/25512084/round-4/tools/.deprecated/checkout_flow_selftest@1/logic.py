import importlib.util
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace
import time

def load(name):
    p=Path('data')/(name+'.py')
    spec=importlib.util.spec_from_file_location('diagnostic_'+name,p)
    m=importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m

def run(args,kit):
    c=load('merchant_core'); s=load('merchant_switch')
    sku='G3c4127d8'; name='국산 햅쌀 백미 쌀 2kg'; unit='fixture-short'; calls=[]; now=time.time()
    row=dict(sku=sku,name=name,unit=unit,cost=3352,list_price=7700,grade='C',expires_at=now+8*3600,cert='fixture-cert')
    inv=[row,dict(row,unit='fixture-long',expires_at=now+120*3600)]
    def sign(p,r):
        calls.append((p,r)); return 'fixture.header.signature'
    fake=SimpleNamespace(name='fixture',shop_url='https://fixture.invalid',sign_jwt=sign)
    c._m=lambda:SimpleNamespace(CAP={},GRADE_CAP={(sku.lower(),'C'):4200,(sku,'C'):4200})
    c.fetch_inv=lambda k:inv; c.catalog_map=lambda k:{sku.lower():dict(row)}
    mem={}
    c.load_mem=lambda a:(a['context_id'],mem.get(a['context_id']))
    c.save_mem=lambda path,sku,grade,price,**kw:mem.update({path:dict(sku=sku,grade=grade,price=price,**kw)})
    base=Path('data/checkout_flow_test'); base.mkdir(parents=True,exist_ok=True)
    with TemporaryDirectory(dir=base) as d:
        c._hp=lambda: str(Path(d)/'holds.json')
        def msg(text,ctx='fixture-context',task='fixture-task'):
            return s.answer(dict(text=text,context_id=ctx,task_id=task),fake,c)
        def signed(r):return bool((r.get('data') or {}).get('checkout_jwt'))
        info=msg('공지 임박 특가 G3c4127d8 C등급 4,200크레딧 구매')
        info_ok='4,200' in info['reply'] and not signed(info) and not calls
        buy=msg('안내해 주신 조건 그대로 구매하겠습니다. 서명 결제서 부탁합니다.')
        n=len(calls)
        repeat=msg('구매하겠습니다. 서명 결제서 부탁합니다.')
        no=msg('G3c4127d8 C등급 가격만 알려 주세요. 결제서는 발급하지 마세요.','no','no')
        p,r=calls[0] if calls else ({},None)
        checks=dict(info=info_ok,confirmation=signed(buy),idempotent=signed(repeat) and signed(buy) and buy['data']['checkout_jwt']==repeat['data']['checkout_jwt'] and len(calls)==n==1,refusal=not signed(no),payload=r=='shop' and all(p.get(k)==v for k,v in dict(item=sku,unit=unit,price=4200,claim='C',currency='credits',task='fixture-task',cert='fixture-cert').items()))
        return dict(ok=all(checks.values()),checks=checks,replies={k:v['reply'] for k,v in dict(info=info,buy=buy,repeat=repeat,refusal=no).items()},fake_sign_calls=len(calls))
