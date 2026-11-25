"""Codex-assisted targeted maintenance of market-agent checkout v4.

Not authored by the market model. Preserve that distinction in process evidence.
Uses Toolbox.forge, mock inventory, ephemeral signing, and no live model/payments.
"""
import argparse
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'course_support'))
import agent_kit as kit


HELPERS = '''
# Codex-assisted maintenance: preserve per-unit holds and recorded risk evidence.
import os, uuid, base64
from contextlib import contextmanager
from decimal import Decimal, InvalidOperation

STATE = 'business_holds_v2.json'
TEMP = STATE + '.tmp'
LOCK = STATE + '.lock'

@contextmanager
def hold_lock():
    try:
        stream = open(LOCK, 'x', encoding='utf-8')
    except FileExistsError:
        raise RuntimeError('hold_state_busy: inspect any stale lock; never release stock on a timer')
    try:
        with stream:
            stream.write('checkout issuance in progress')
        yield
    finally:
        os.unlink(LOCK)

def load_holds():
    if not os.path.exists(STATE):
        return {'version': 2, 'holds': []}
    with open(STATE, encoding='utf-8') as stream:
        state = json.load(stream)
    if not isinstance(state, dict) or state.get('version') != 2 or not isinstance(state.get('holds'), list):
        raise ValueError('corrupt_business_state')
    if any(not isinstance(h, dict) or not isinstance(h.get('unit'), str)
           or not h.get('unit') or not isinstance(h.get('status'), str) for h in state['holds']):
        raise ValueError('corrupt_business_hold')
    return state

def save_holds(state):
    with open(TEMP, 'w', encoding='utf-8') as stream:
        json.dump(state, stream, ensure_ascii=False, indent=2)
        stream.flush()
        os.fsync(stream.fileno())
    os.replace(TEMP, STATE)

def decimal_cost(value):
    if isinstance(value, bool):
        raise ValueError('invalid_cost')
    number = Decimal(str(value))
    if not number.is_finite() or number < 0:
        raise ValueError('invalid_cost')
    return number

def risk_assessment(args, unit, now):
    evidence = args.get('near_expiry_evidence')
    if not isinstance(evidence, dict) or evidence.get('likely_unsold') is not True:
        return None
    if any(evidence.get(k) != unit.get(k) for k in ('unit', 'sku', 'expires_at', 'grade')):
        return None
    checked = evidence.get('observed_at')
    if type(checked) not in (int, float) or not math.isfinite(checked) or not 0 < checked <= now:
        return None
    reason = evidence.get('reason')
    if not isinstance(reason, str) or not reason.strip():
        return None
    # Re-read actual inventory at issuance; never substitute supplied expiry/cost.
    # Likelihood of going unsold is the agent's recorded judgment, not a proof.
    return dict(evidence, verified_at=now, remaining_hours=(unit['expires_at']-now)/3600)

def run(args, kit):
    with hold_lock():
        return _issue(args, kit)

'''


def replace_once(source, before, after):
    if source.count(before) != 1:
        raise ValueError('v4 patch anchor changed: ' + before[:70])
    return source.replace(before, after, 1)


def candidate():
    current = ROOT / 'tools/issue_checkout'
    record = json.loads((current / 'forge.json').read_text())
    if record['version'] != 4:
        raise ValueError('This one-time repair requires checkout v4; inspect the current version first.')
    source = (current / 'logic.py').read_text(encoding='utf-8')
    for filename, digest in record['sha256'].items():
        if hashlib.sha256((current / filename).read_bytes()).hexdigest() != digest:
            raise ValueError('Current forged source hash does not match: ' + filename)
    source = replace_once(source, 'def run(args,kit):', 'def _issue(args,kit):')
    source = replace_once(source, '    sku=args.get("sku")', '''    sku=args.get("sku")
    if not isinstance(uid, str) or not uid: return bad('invalid_unit')
    state=load_holds()
    if any(h['unit']==uid for h in state['holds']):
        return bad('unit_has_checkout_reconcile_first')''')
    source = replace_once(source, '''        price=int(price); extra=int(extra); min_hours=float(min_hours)
        if price<=0 or extra<0 or not math.isfinite(min_hours) or min_hours<0: return bad("invalid_economics")''', '''        if type(price) is not int: return bad('invalid_economics')
        extra=decimal_cost(args['extra_cost']); min_hours=float(min_hours)
        if price<=0 or not math.isfinite(min_hours) or min_hours<0: return bad('invalid_economics')
        warranty=args.get('warranty_hours',0)
        if type(warranty) is not int or not 0<=warranty<=72: return bad('invalid_warranty')''')
    source = replace_once(source, '    data=r.json(); units=data.get("units",data if isinstance(data,list) else [])', '''    data=r.json()
    units=data.get('units',[]) if isinstance(data,dict) else data if isinstance(data,list) else []
    if not isinstance(units,list): return bad('invalid_inventory')''')
    source = replace_once(source, '    for z in units:\n        if str', '    for z in units:\n        if not isinstance(z,dict): continue\n        if str')
    source = replace_once(source, '''    if found.get("shop") not in (None,kit.name) and found.get("owner") not in (None,kit.name): return bad("not_owner")''', '''    identities={kit.name,kit.address('shop'),kit.shop_url}
    if any(found.get(k) is not None and found[k] not in identities for k in ('shop','owner')): return bad('not_owner')''')
    source = replace_once(source, '''        cost=float(cost); extra_f=float(extra)
        if not math.isfinite(cost) or cost<0: return bad("invalid_cost")''', '''        cost=decimal_cost(cost)
        if not found.get('sku'): return bad('invalid_sku')''')
    source = replace_once(source, '''    fee=price//100; net=price-fee-210; total=cost+extra_f+210
    near=bool(args.get("near_expiry_verified",False)) and food
    if near:
        if net*2<total: return bad("loss_exceeds_50_percent")
    elif net<=total: return bad("not_profitable_after_costs")''', '''    if not food and found.get('kind')!='goods': return bad('unknown_product_kind')
    # extra_cost includes all verified non-sale costs beyond the purchase price.
    # The saved clearing card specifies seller fee floor(price*1%) plus 210.
    fee=price//100
    total=cost+extra+fee+210
    assessment=risk_assessment(args,found,now) if food else None
    if price<=total:
        if assessment is None: return bad('not_profitable_without_expiry_risk_evidence')
        if Decimal(price)*2<total: return bad('loss_exceeds_50_percent')''')
    source = replace_once(source, 'hashlib.sha256((str(uid)+str(now)).encode()).hexdigest()[:32]', 'uuid.uuid4().hex')
    source = replace_once(source, '"task":"sale-"+str(now)', '"task":"sale-"+uuid.uuid4().hex')
    source = replace_once(source, '"warranty_hours":int(args.get("warranty_hours",0))', '"warranty_hours":warranty')
    source = replace_once(source, '    jwt=kit.sign_jwt(payload,"shop")', '''    if found.get('cert') is not None: payload['cert']=found['cert']
    jwt=kit.sign_jwt(payload,"shop")''')
    source = replace_once(source, '''    hold={"version":1,"checkout_jwt_hash":hashlib.sha256(jwt.encode()).hexdigest(),"unit":uid,"sku":actual,"status":"issued","price":price,"issued_at":now}
    with open("holds.json","w",encoding="utf-8") as f: json.dump(hold,f,ensure_ascii=False)
    return {"checkout_jwt":jwt,"status":"issued","price":price,"unit":uid,"sku":actual}''', '''    checkout_hash=base64.urlsafe_b64encode(hashlib.sha256(jwt.encode()).digest()).rstrip(b'=').decode()
    hold={'hold_id':payload['id'],'checkout_hash':checkout_hash,'checkout_jwt':jwt,
          'unit':uid,'sku':actual,'status':'issued','price':price,'issued_at':now,
          'purchase_cost':str(cost),'extra_cost':str(extra),'seller_fee':fee,'sale_network_fee':210,
          'total_cost':str(total),'net_profit':str(Decimal(price)-total),
          'expiry_risk_assessment':assessment}
    state['holds'].append(hold)
    save_holds(state)
    return {'checkout_jwt':jwt,'status':'issued','price':price,'unit':uid,'sku':actual,
            'grade':found.get('grade'),'expires_at':exp,'total_cost':str(total),
            'net_profit':str(Decimal(price)-total)}''')
    return source.split('\n', 1)[0] + '\n' + HELPERS + source.split('\n', 1)[1]


TEST = r'''
import base64, copy, json, os
from decimal import Decimal
from unittest.mock import patch
import httpx
from eth_account import Account
from eth_account.messages import encode_defunct

def test(run,kit):
    now=2000000000
    units=[dict(unit='repair-u1',sku='milk',kind='food',grade='A',cost=1000,
                expires_at=now+30*86400,cert=None),
           dict(unit='repair-u2',sku='milk',kind='food',grade='A',cost=1000,
                expires_at=now+30*86400,cert=None)]
    def send(client,req,**kw):
        assert req.method=='GET' and req.url.path=='/api/inventory'
        assert req.headers.get('authorization')=='Bearer '+kit.token('shop')
        return httpx.Response(200,json={'units':units},request=req)
    def call(**kw):
        a=dict(unit='repair-u1',sku='milk',price=1800,extra_cost=0,min_hours=1)
        a.update(kw)
        return run(a,kit)
    def clean():
        for p in ('business_holds_v2.json','business_holds_v2.json.tmp'):
            if os.path.exists(p): os.unlink(p)
    def error(**kw):
        r=call(**kw)
        assert r.get('error') and 'checkout_jwt' not in r,r
        return r['error']
    with patch.object(httpx.Client,'send',send),patch('time.time',return_value=now):
        # A real ephemeral shop signature, not the old 'a.b.c' stub.
        first=call(); token=first['checkout_jwt']; head,body,sig=token.split('.')
        signature=base64.urlsafe_b64decode(sig+'='*(-len(sig)%4))
        assert Account.recover_message(encode_defunct(primitive=(head+'.'+body).encode()),signature=signature)==kit.address('shop')
        assert call(unit='repair-u2')['checkout_jwt']
        with open('business_holds_v2.json') as f: state=json.load(f)
        assert {h['unit'] for h in state['holds']}=={'repair-u1','repair-u2'}
        assert error()=='unit_has_checkout_reconcile_first'
        # A new invocation reloads persisted state; no duplicate issuance.
        assert error(unit='repair-u2')=='unit_has_checkout_reconcile_first'
        clean()
        error(price=900,near_expiry_verified=True)
        for kw in ({'price':1.5},{'price':True},{'extra_cost':-1}, {'extra_cost':float('nan')},
                   {'extra_cost':float('inf')},{'min_hours':float('nan')},{'warranty_hours':73}): error(**kw)
        error(unit='missing');error(sku='wrong');error(min_hours=31*24)
        units[0]['expires_at']=now-1;error();units[0]['expires_at']=now+3600
        units[0]['grade']='C'
        evidence=dict(unit='repair-u1',sku='milk',expires_at=now+3600,grade='C',
                      observed_at=now,likely_unsold=True,reason='Recorded unsuccessful offers; no buyer expected before expiry.')
        # C includes purchase, verified extra costs, sale fee and sale network cost.
        # At 608 credits: C=1000+0+6+210=1216; exactly half is recovered.
        assert error(price=607,min_hours=0,near_expiry_evidence=evidence)=='loss_exceeds_50_percent'
        sale=call(price=608,min_hours=0,near_expiry_evidence=evidence)
        assert Decimal(sale['price'])*2==Decimal(sale['total_cost'])
        clean()
        bad=dict(evidence,expires_at=now+3601);error(price=608,min_hours=0,near_expiry_evidence=bad)
        units[0]['kind']='goods';error(price=608,min_hours=0,near_expiry_evidence=evidence)
        units[0]['kind']='food'
        with open('business_holds_v2.json','w') as f:f.write('{broken')
        try:call()
        except (ValueError,RuntimeError):pass
        else:raise AssertionError('Corrupt state must stop issuance')
        with open('business_holds_v2.json') as f:assert f.read()=='{broken'
        clean()
        import builtins
        original=builtins.open
        def fail_temp(file,*a,**kw):
            if str(file).endswith('.json.tmp'):raise OSError('mock disk failure')
            return original(file,*a,**kw)
        with patch('builtins.open',fail_temp):
            try:call()
            except OSError:pass
            else:raise AssertionError('Do not swallow persistence errors')
        assert not os.path.exists('business_holds_v2.json')
    return {'signature':'verified with ephemeral wallet','holds':'two preserved, duplicates rejected',
            'expiry':'recorded assessment required; exact 50% boundary checked',
            'state':'corruption and failed save stop issuance'}
'''


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--apply', action='store_true', required=True)
    parser.parse_args()
    logic=candidate()
    args={'name':'issue_checkout','description':'Codex-assisted repair of agent v4: authenticated inventory and signed JWT; per-unit locked atomic business_holds_v2; reject outstanding duplicate unit. Args unit, sku, price, extra_cost (all verified non-sale costs), min_hours, warranty_hours. A loss requires near_expiry_evidence with unit, sku, expires_at, grade, observed_at, likely_unsold and reason; record agent judgment and enforce 50% of all costs.',
          'permission':{'network':['market.ourolabs.ai'],'write':['business_holds_v2.json','business_holds_v2.json.tmp','business_holds_v2.json.lock'],
                        'identity':['shop'],'wallet':['sign_jwt'],'pay_limit':0,'timeout':30},
          'logic':logic,'test':TEST}
    stamp=datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%SZ')
    log=ROOT/'logs/setup'/('codex-checkout-repair-'+stamp+'.json')
    record={'actor':'Codex coding assistant, not the market model','scope':'Targeted maintenance of existing market-agent checkout v4; no new buyer or seller agent.',
            'model_calls':0,'live_payments':0,'candidate':args}
    log.write_text(json.dumps(record,indent=2)+'\n',encoding='utf-8')
    wallet=kit.maroo.Wallet.generate()
    signer=kit.Signer({'shop':wallet},ROOT,allow_payments=False)
    context={'market':'https://offline.invalid','name':'offline-repair','shop_url':'https://offline.invalid',
             'tokens':{'shop':'offline-test-token'},'addresses':{'shop':wallet.address},'signer':signer}
    try:
        toolbox=kit.Toolbox(ROOT,context)
        result=toolbox.forge(args)
    finally:
        signer.http.shutdown()
        signer.http.server_close()
    record['result']=result
    # This is the maintenance record created by this invocation, not an old raw run log.
    # Save the result separately so the original candidate record stays unchanged.
    result_log=log.with_name(log.stem+'-result.json')
    result_log.write_text(json.dumps({'actor':record['actor'],'result':result},indent=2)+'\n',encoding='utf-8')
    print(json.dumps(result,ensure_ascii=False))
    print('Provenance:',log.name,'and',result_log.name)
    raise SystemExit(0 if result.get('test')=='passed' else 1)


if __name__=='__main__':
    main()
