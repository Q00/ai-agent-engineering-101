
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
