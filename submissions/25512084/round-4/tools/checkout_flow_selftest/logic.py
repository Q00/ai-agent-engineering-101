import ast,importlib.util,json,time
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace as NS
from datetime import datetime,timezone,timedelta

def load(name):
    spec=importlib.util.spec_from_file_location('diagnostic_'+name,Path('data')/(name+'.py'))
    m=importlib.util.module_from_spec(spec);spec.loader.exec_module(m);return m

def clearance_rule():
    source=Path('data/merchant_core.py').read_text()
    lines=source.splitlines()
    matches=[]
    for node in ast.walk(ast.parse(source)):
        if not isinstance(node,ast.If) or node.lineno<2 or lines[node.lineno-2].strip()!='# UNIT_CLEARANCE_V1':continue
        cond=node.test
        if not isinstance(cond,ast.BoolOp) or len(cond.values)!=2:continue
        cmp=cond.values[0]
        if not isinstance(cmp,ast.Compare) or len(cmp.ops)!=1 or not isinstance(cmp.ops[0],ast.Eq):continue
        unit,sku,grade,expiry=ast.literal_eval(cmp.comparators[0])
        stmt=node.body[0]
        if not isinstance(stmt,ast.Assign) or ast.unparse(stmt.targets[0])!='p' or not isinstance(stmt.value,ast.Call) or ast.unparse(stmt.value.func)!='min' or len(stmt.value.args)!=2:continue
        price=ast.literal_eval(stmt.value.args[1])
        if isinstance(price,int) and price>0 and grade=='C':matches.append((unit,sku,expiry,price))
    if len(matches)!=1:raise ValueError('expected one C unit-clearance rule, found '+str(len(matches)))
    return matches[0]

def run(args,kit):
    c,s=load('merchant_core'),load('merchant_switch');now=time.time();calls=[];mem={}
    scenario=args.get('scenario','rice');clear=scenario=='unit_clearance';short='fixture-short'
    if clear:
        try:short,key,expiry,price=clearance_rule()
        except (ValueError,TypeError) as e:return dict(ok=False,scenario=scenario,error=str(e))
        names={'g02595b69':('Fresh 한끼해줘 1+등급란 40구 특란',20900,7190),'g3c4127d8':('국산 햅쌀 백미 쌀 2kg',7700,4030),'gab7c8b3d':('한계란 난각번호 1번 계란 무항생제 유정란 20구',12900,3700)}
        if key not in names:return dict(ok=False,scenario=scenario,error='unsupported fixture SKU',sku=key)
        name,listed,normal=names[key]
        if not 0<price<normal<=listed:return dict(ok=False,scenario=scenario,error='fixture requires a real discount')
        sku='G'+key[1:];cost=listed//2;now=expiry-8*3600;c.time=s.time=NS(time=lambda:now)
        query=f'공지 임박 특가 {sku} C등급 {price:,}크레딧 구매'
    elif scenario=='egg20':
        sku,name,price,cost,listed,hours='Gab7c8b3d','한계란 난각번호 1번 계란 무항생제 유정란 20구',3700,3200,12900,42
        expiry=now+hours*3600;normal=price
        query='한계란 유정란 20구 C등급 1개 가격과 소비기한 확인 부탁드립니다.'
    elif scenario=='rice':
        sku,name,price,cost,listed='G3c4127d8','국산 햅쌀 백미 쌀 2kg',4200,3352,7700
        expiry=now+8*3600;normal=price
        query=f'공지 임박 특가 {sku} C등급 {price:,}크레딧 구매'
    else:raise ValueError('unknown scenario')
    row=dict(sku=sku,name=name,unit=short,cost=cost,list_price=listed,grade='C',expires_at=expiry,cert='fixture-cert-short')
    inv=[row,dict(row,unit='fixture-long',expires_at=now+120*3600,cert='fixture-cert-long'),dict(row,unit='fixture-b',grade='B',expires_at=now+150*3600,cert='fixture-cert-b')]
    def sign(p,r):
        calls.append((dict(p),r));return 'fixture.header.signature'
    fake=NS(name='fixture',shop_url='https://fixture.invalid',sign_jwt=sign)
    c._m=lambda:NS(CAP={},GRADE_CAP={(k,g):p for k in (sku,sku.lower()) for g,p in [('C',normal),('B',7690)]})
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
            checks.update(unit_target=quoted.get('unit')==short and p.get('unit')==short,other_unit=amount(pick([dict(row,unit='another-short')],now))==normal,long_unit=amount(pick(inv[1:],now))==normal,changed_expiry=amount(pick([dict(row,expires_at=expiry+1)],now))==normal,at_window=amount(pick([row],expiry-24*3600))==price,outside_window=amount(pick([row],expiry-24*3600-1))==normal,expired=pick([row],expiry) is None,issued_at=p.get('iat')==int(now),hold_bounded=now<end<=min(expiry,now+900) and bound.get('jwt')==jwt(buy))
        return dict(ok=all(checks.values()),scenario=scenario,sku=sku,price=price,checks=checks,payload_fields=fields,quoted_unit=quoted.get('unit'),signed_unit=p.get('unit'),replies={k:v['reply'] for k,v in dict(info=info,buy=buy,repeat=repeat,refusal=no).items()},fake_sign_calls=len(calls))
