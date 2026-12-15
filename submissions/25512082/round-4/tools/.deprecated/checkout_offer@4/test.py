from contextlib import nullcontext


def test(run, kit):
    call=run.__globals__['locked_call']
    row={'unit':'u','sku':'sku','grade':'B','cost':100,'expires_at':20_000,'cert':'fixture'}
    seen=[]
    entry={'reference':'ref','until':12_000}
    api={'reservation_lock':nullcontext,'journal':lambda:{'units':{'u':entry},'dirty':{}},
         'available_listing':lambda *a,**k:{'quantity':1},
         'create_hold':lambda *a,**k:entry,
         'begin_issuance':lambda *a:seen.append('blocked'),
         'finish_issuance':lambda *a:seen.append('signed')}
    base={'unit':'u','sku':'sku','grade':'B','price':800,'min_profit':100,'buyer':'buyer'}
    class TestKit:
        name,shop_url='test','https://example.invalid'
        def address(self,*args):return '0x0'
        def sign_jwt(self,payload,role):
            assert seen==['blocked'] and payload['unit']=='u'
            return 'signed-test-only'
    assert call(dict(base,mode='hold',agreed=True),TestKit(),[row],api,10_000)['hold_ref']=='ref'
    assert call(dict(base,mode='issue',budget=800,ready=True,hold_ref='ref'),
                TestKit(),[row],api,10_100)['checkout_jwt']=='signed-test-only'
    assert seen==['blocked','signed']
    for timestamp in (16_400,16_401):
        try:
            call(dict(base,mode='hold',agreed=True),TestKit(),[row],api,timestamp)
        except ValueError:
            pass
        else:
            raise AssertionError('invoice cutoff should block issuance')
