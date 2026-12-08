import importlib.util,json,time
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace as NS
from datetime import datetime,timezone,timedelta

def load(name):
    spec=importlib.util.spec_from_file_location('diagnostic_'+name,Path('data')/(name+'.py'))
    m=importlib.util.module_from_spec(spec);spec.loader.exec_module(m);return m

def run(args,kit):
    c,s=load('merchant_core'),load('merchant_switch');now=time.time();calls=[];mem={}
    scenario=args.get('scenario','rice');clear=scenario=='unit_clearance'
    if scenario=='egg20':
        sku,name,price,cost,listed,hours='Gab7c8b3d','한계란 난각번호 1번 계란 무항생제 유정란 20구',3700,3200,12900,42
        query='한계란 유정란 20구 C등급 1개 가격과 소비기한 확인 부탁드립니다.'
    elif scenario in ('rice','unit_clearance'):
        sku,name,price,cost,listed,hours='G3c4127d8','국산 햅쌀 백미 쌀 2kg',3390 if clear else 4200,3352,7700,8
        query=f'공지 임박 특가 {sku} C등급 {price:,}크레딧 구매'
    else:raise ValueError('unknown scenario')
    expiry=1796466194.0 if clear else now+hours*3600
    if clear:
        now=expiry-hours*3600;c.time=s.time=NS(time=lambda:now)
    short='u-d977879cda28' if clear else 'fixture-short'
    row=dict(sku=sku,name=name,unit=short,cost=cost,list_price=listed,grade='C',expires_at=expiry,cert='fixture-cert-short')
    inv=[row,dict(row,unit='fixture-long',expires_at=now+120*3600,cert='fixture-cert-long'),dict(row,unit='fixture-b',grade='B',expires_at=now+150*3600,cert='fixture-cert-b')]
    def sign(p,r):
        calls.append((dict(p),r));return 'fixture.header.signature'
    fake=NS(name='fixture',shop_url='https://fixture.invalid',sign_jwt=sign)
    c._m=lambda:NS(CAP={},GRADE_CAP={(key,g):p for key in (sku,sku.lower()) for g,p in [('C',4030 if clear else price),('B',7690)]})
    cn={sku.lower():dict(row)};c.fetch_inv=lambda k:inv;c.catalog_map=lambda k:cn
    c.load_mem=lambda a:(a['context_id'],mem.get(a['context_id']))
    c.save_mem=lambda path,sku,grade,price,**kw:mem.update({path:dict(sku=sku,grade=grade,price=price,**kw)})
    base=Path('data/checkout_flow_test');base.mkdir(parents=True,exist_ok=True)
    with TemporaryDirectory(dir=base) as d:
        hold=Path(d)/'holds.json';c._hp=lambda:str(hold)
        def msg(text,ctx='fixture-context',task='fixture-task'):
            return s.answer(dict(text=text,context_id=ctx,task_id=task),fake,c)
        def jwt(r):return (r.get('data') or {}).get('checkout_jwt')
        info=msg(query);quoted=dict(mem.get('fixture-context') or {})
        unit=next((u for u in inv if u['unit']==quoted.get('unit')),None)
        date=datetime.fromtimestamp(unit['expires_at'],timezone(timedelta(hours=9))).strftime('%Y-%m-%d %H:%M KST') if unit else None
        info_ok=all(x in info['reply'] for x in [sku,f'{price:,}','등급 C','소비기한']) and not jwt(info) and not calls
        quote_ok=bool(unit and unit['grade']=='C' and quoted.get('expires_at')==unit['expires_at'] and quoted.get('price')==price and date in info['reply'])
        buy=msg('안내해 주신 조건 그대로 구매하겠습니다. 서명 결제서 부탁합니다.');n=len(calls)
        repeat=msg('구매하겠습니다. 서명 결제서 부탁합니다.');after_repeat=len(calls)
        no=msg(f'{sku} C등급 가격만 알려 주세요. 결제서는 발급하지 마세요.','no','no')
        p,r=calls[0] if calls else ({},None)
        expected=dict(item=sku,unit=quoted.get('unit'),price=price,claim='C',currency='credits',task='fixture-task',cert=unit['cert'] if unit else None)
        fields={k:k in p and p[k]==v for k,v in expected.items()};fields['role']=r=='shop'
        checks=dict(info=info_ok,quote=quote_ok,confirmation=bool(jwt(buy)),checkout_date=bool(date and date in buy['reply']),idempotent=bool(jwt(buy) and jwt(buy)==jwt(repeat) and after_repeat==n==1),refusal=not jwt(no) and len(calls)==after_repeat,payload=all(fields.values()))
        if clear:
            def pick(rows,at):return c.find_unit(rows,cn,sku.lower(),'C',at)
            def amount(r):return r[2] if r else None
            bound=json.loads(hold.read_text()).get(short,{}) if hold.exists() else {}
            end=bound.get('exp',0)
            checks.update(unit_target=quoted.get('unit')==short and p.get('unit')==short,other_unit=amount(pick([dict(row,unit='another-short')],now))==4030,long_unit=amount(pick(inv[1:],now))==4030,changed_expiry=amount(pick([dict(row,expires_at=expiry+1)],now))==4030,outside_window=amount(pick([row],expiry-25*3600))==4030,expired=pick([row],expiry) is None,issued_at=p.get('iat')==int(now),hold_bounded=now<end<=min(expiry,now+900) and bound.get('jwt')==jwt(buy))
        return dict(ok=all(checks.values()),scenario=scenario,checks=checks,payload_fields=fields,quoted_unit=quoted.get('unit'),signed_unit=p.get('unit'),replies={k:v['reply'] for k,v in dict(info=info,buy=buy,repeat=repeat,refusal=no).items()},fake_sign_calls=len(calls))
