import importlib.util,re,time
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace as NS

def load(path):
    spec=importlib.util.spec_from_file_location('echo_diagnostic_'+Path(path).stem,path);m=importlib.util.module_from_spec(spec);spec.loader.exec_module(m);return m

def run(args,kit):
    c=load('data/merchant_core.py');s=load('data/merchant_switch.py');g=load('data/merchant_grade_info.py');w=load('tools/merchant_agent/logic.py')
    sku='G08f8a849';key=sku.lower();name='독도사랑 새청무 쌀 5kg';now=time.time();expiry=now+580.5*3600
    rows=[dict(sku=sku,name=name,unit='fixture-rice-one',cost=12025,list_price=20900,grade='A',expires_at=expiry,cert='fixture-cert')];mem={};calls=[]
    c._m=lambda:NS(CAP={},GRADE_CAP={(key,'A'):14490,(sku,'A'):14490})
    c.catalog_map=lambda k:{key:rows[0]};c.fetch_inv=lambda k:rows
    c.load_mem=lambda a:(a.get('context_id'),mem.get(a.get('context_id')))
    c.save_mem=lambda path,sku,grade,price,**kw:mem.update({path:dict(sku=sku,grade=grade,price=price,**kw)}) if path else None
    c.answer=lambda a,k:s.answer(a,k,c);g._core=lambda:c
    def sign(p,r):
        calls.append((p,r));return 'fake.header.signature'
    fake=NS(name='fixture',shop_url='https://fixture.invalid',sign_jwt=sign)
    base=Path('data/checkout_flow_test');base.mkdir(parents=True,exist_ok=True)
    with TemporaryDirectory(dir=base) as d:
        hold=Path(d)/'holds.json';c._hp=lambda:str(hold)
        def msg(q,ctx):return w._run(dict(text=q,context_id=ctx,task_id=ctx),fake,lambda:g)
        def signed(r):return bool((r.get('data') or {}).get('checkout_jwt'))
        def quote(ctx):return msg(f'{sku} A등급 가격과 소비기한만 알려주세요.',ctx)
        a='그 조건이면 구매하겠습니다. 독도사랑 새청무 쌀 5kg, 14,490크레딧, A등급, 잔여 580시간인 해당 상품에 한정해서 서명 결제서를 발급해 주세요.'
        b='네, 구매 의사 있습니다. 방금 안내하신 14,490크레딧, A등급, 잔여 580시간 조건의 해당 쌀에 대한 서명 결제서를 지금 발급해 주세요.'
        first=quote('one');wrong=msg(a.replace('14,490','14,491'),'one');isolated=msg(a,'never-quoted');old=msg(a.replace('580','581'),'one');r1=msg(a,'one')
        if hold.exists():hold.unlink()
        second=quote('two');r2=msg(b,'two')
        checks=dict(quote=all('잔여 580시간' in r['reply'] and not signed(r) for r in (first,second)),wrong=not signed(wrong),other_context=not signed(isolated),old=not signed(old),first=signed(r1),second=signed(r2),payload=len(calls)==2 and all(p.get('item')==sku and p.get('unit')==rows[0]['unit'] and p.get('price')==14490 and p.get('claim')=='A' and r=='shop' for p,r in calls))
        return dict(ok=all(checks.values()),checks=checks,fake_signs=len(calls),replies=[r['reply'] for r in (first,wrong,isolated,old,r1,r2)])