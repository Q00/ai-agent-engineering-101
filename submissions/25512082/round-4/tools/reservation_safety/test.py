def original_test(run,kit):
 import hashlib
 h=hashlib.sha256(b'jwt').hexdigest()
 p={'op':'payment','tx':'0x1','sender':'0xabc','hash':h}
 r=run({'events':[{'op':'offer','jwt':'jwt','unit':'u'}, {'op':'release'},p,{'op':'refund','tx':'0x1','to':'0xabc','receipt_final':True,'gas_wei':7},{'op':'refund','tx':'0x1','to':'0xabc','receipt_final':True,'gas_wei':7}]},kit)
 assert not r['release_enabled'] and not r['automatic_refund_enabled'] and not r['events_result']['released']
 assert h in r['events_result']['offers'] and r['events_result']['refunds']==['0x1'] and r['events_result']['blocked']
 r=run({'events':[p,{'op':'settle','tx':'0x1'},{'op':'refund','tx':'0x1','to':'0xabc','receipt_final':True,'gas_wei':7}]},kit)
 assert r['events_result']['refunds']==[] and r['events_result']['blocked']
 r=run({'events':[p,{'op':'refund','tx':'0x1','to':'0xdef','receipt_final':True,'gas_wei':7}]},kit)
 assert r['events_result']['refunds']==[]

from contextlib import nullcontext
from copy import deepcopy


def test(run, kit):
    api=run.__globals__
    S=api['STATE']
    unit='u-test'
    start=10_000
    row={'unit':unit,'sku':'sku','grade':'B','cost':100,'expires_at':20_000,'cert':'fixture'}
    listing={'unit':unit,'sku':'sku','grade':'B','price':800,'quantity':1,'purchase_method':'checkout'}
    disk={}
    card={unit:listing.copy()}
    failure=[False]
    def read(path, default=None):
        return deepcopy(disk.get(path,default))
    def save(path,value):
        disk[path]=deepcopy(value)
    def set_card(uid,quantity,listing=None,grade=None,message=None):
        if failure[0]:
            raise OSError('synthetic failure')
        if listing:
            card[uid].update(listing)
        card[uid]['quantity']=quantity
        if grade:
            card[uid]['grade']=grade
    def rejected(fn):
        try:
            fn()
        except ValueError:
            return
        raise AssertionError('operation should have been rejected')
    original={k:api[k] for k in ('read_json','atomic_json','set_card','reservation_lock')}
    def denied_lock(*args):
        raise PermissionError('read-only status cannot open a lock')
    api.update(read_json=read,atomic_json=save,set_card=set_card,reservation_lock=denied_lock)
    try:
        state=api['journal']()
        assert run({},kit)=={'units':{},'alerts':{}}
        hold=api['create_hold'](state,unit,listing,row,start,'normal','buyer')
        assert card[unit]['quantity']==0
        rejected(lambda:api['create_hold'](state,unit,listing,row,start,'normal','other'))
        assert api['journal']()['units'][unit]['reference']==hold['reference']
        rejected(lambda:api['begin_issuance'](state,unit,hold,hold['reference'],800,'normal',
                                              {'buyer':'buyer','budget':800,'ready':True},start+1800))
        assert api['journal']()['units'][unit]['phase']=='held'
        api['maintenance'](state,{unit:row},{},{},start+1799)
        assert unit in state['units']
        api['maintenance'](state,None,{},{},start+1800)
        assert unit in state['units'] and card[unit]['quantity']==0
        failure[0]=True
        api['maintenance'](state,{unit:row},{},{},start+1800)
        assert unit not in state['units'] and card[unit]['quantity']==0
        assert 'card:'+unit in state['alerts']
        failure[0]=False
        state=api['journal']()
        api['maintenance'](state,{unit:row},{},{},start+1801)
        assert card[unit]['quantity']==1 and not state['dirty']
        hold=api['create_hold'](state,unit,listing,row,start+1900,'normal','buyer')
        api['begin_issuance'](state,unit,hold,hold['reference'],800,'normal',
                              {'buyer':'buyer','budget':800,'ready':True},start+1900+1799)
        api['maintenance'](state,{unit:row},{},{},start+3700)
        assert state['units'][unit]['phase']=='issuing' and card[unit]['quantity']==0
        api['finish_issuance'](state,unit,'fixture-token','0x1',start+3700)
        state=api['journal']()
        api['maintenance'](state,{unit:row},{},{unit:'조회 불확실'},start+5499)
        assert state['units'][unit]['phase']=='delivery_unknown' and 'late:'+unit not in state['alerts']
        api['maintenance'](state,{unit:row},{},{unit:'조회 불확실'},start+5500)
        assert '조회 불확실' in state['alerts']['late:'+unit]
        state['units'][unit]['phase']='sent'
        api['maintenance'](state,{unit:row},{},{unit:'확정 입금 1크레딧'},start+3735)
        assert state['units'][unit]['phase']=='sent'
        api['maintenance'](state,{}, {unit:{'kind':'expire','seq':88,'data':{}}}, {},20_001)
        assert state['units'][unit]['phase']=='expire' and card[unit]['quantity']==0
        disk.clear()
        state=api['journal']()
        late={'phase':'sent','digest':'d','price':800,'payee':'0x1'}
        fees={'market_fee_bps':100,'network_fee_credits':420,'credit_wei':1}
        tx={'raw_input':'d','to':{'hash':'0x1'},'value':'582','hash':'t'}
        assert api['classify_payment'](late,None,lambda _:False,fees)=='조회 불확실'
        assert api['classify_payment'](late,[tx],lambda _:False,fees)=='영수증/최종성 검증 대기'
        assert api['classify_payment'](late,[tx,tx],lambda _:True,fees)=='중복 입금 의심'
        assert api['classify_payment'](late,[tx],lambda _:True,fees)=='확정 입금 582크레딧 · t'
        assert api['classify_payment'](dict(late,price=500,prices_by_digest={'d':800}),[tx],lambda _:True,fees)=='확정 입금 582크레딧 · t'
        state['blocked']={unit:'historic payment'}
        rejected(lambda:api['create_hold'](state,unit,listing,row,start,'normal','buyer'))
        assert api['simulate']([{'op':'release'}])['blocked']
        expected={unit:('sku','B',800,0)}
        published={'unit':unit,'sku':'sku','grade':'B','price':800,'quantity':0}
        assert api['verify_public'](expected,[published])==[]
        assert api['verify_public'](expected,[dict(published,quantity=1)])==[unit]
        assert api['verify_public'](expected,[])==[unit]
    finally:
        api.update(original)

new_test=test
def test(run,kit):
 original_test(run,kit)
 new_test(run,kit)
