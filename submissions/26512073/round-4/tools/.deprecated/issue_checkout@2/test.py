from logic import issue

def test(run,kit):
    class K:
        name='test'; shop_url='https://test.invalid'
        def sign_jwt(self,p,r):
            assert p['unit']=='u' and r=='shop'; return 'stored-ref'
    k=K(); fresh={'unit':'u','kind':'food','sku':'s','cost':1000,'grade':'A','expires_at':100000}
    # profitable sale, all 1% seller fee and 210 network cost included
    z=issue({'price':1300,'extra_cost':10,'min_hours':1},k,fresh,0)
    assert z['checkout_ref']=='stored-ref' and z['net_profit']==67
    # fresh stock may not be sold at a loss
    try: issue({'price':1000,'extra_cost':0,'min_hours':1,'near_expiry_verified':True},k,fresh,0)
    except ValueError: raise AssertionError('this is not a loss: should be evaluated')
    # exact 50% recovery boundary: total cost 1000, net 500
    b=dict(fresh,cost=1000)
    z=issue({'price':717,'extra_cost':0,'min_hours':1,'near_expiry_verified':True},k,b,0)
    assert z['net_profit']==-500
    # below boundary rejected
    try: issue({'price':716,'extra_cost':0,'min_hours':1,'near_expiry_verified':True},k,b,0)
    except ValueError: pass
    else: raise AssertionError('loss boundary')
    # without verified near-expiry evidence, loss rejected
    try: issue({'price':717,'extra_cost':0,'min_hours':1},k,b,0)
    except ValueError: pass
    else: raise AssertionError('unverified loss')
    # expired and customer shelf-life failures rejected
    for u,h in [(dict(fresh,expires_at=1),0),(fresh,100000)]:
        try: issue({'price':1300,'extra_cost':10,'min_hours':h,'near_expiry_verified':True},k,u,0)
        except ValueError: pass
        else: raise AssertionError('expiry safety')
