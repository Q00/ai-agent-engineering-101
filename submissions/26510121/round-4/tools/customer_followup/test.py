import sys,types

def test(run,kit):
    root=types.ModuleType('shop'); nb=types.ModuleType('shop.negotiation_bridge'); calls=[]
    def p(x): calls.append(('purchase',x)); return {'ok':True}
    def s(x): calls.append(('stock',x)); return {'ok':True}
    def r(x): calls.append(('return',x)); return {'ok':True}
    nb.local_purchase_request=p; nb.local_requested_stock=s; nb.local_return=r
    root.negotiation_bridge=nb; sys.modules['shop']=root; sys.modules['shop.negotiation_bridge']=nb
    class K: testing=True
    assert run({'kind':'return','request':{'order':'o1'}},K())['state']=='rejected'
    assert run({'kind':'return','request':{'order':'o1'},'verified_order_evidence':{'verified':True}},K())['state']=='completed'
    assert calls[-1][1]['claim'] is False
    assert run({'kind':'purchase_request','request':{'sku':'x'},'verified_out_of_stock':{'verified':True}},K())['state']=='completed'
    assert run({'kind':'requested_stock','request':{'sku':'x'},'verified_out_of_stock':{'verified':True}},K())['state']=='completed'
    assert run({'kind':'purchase_request','request':{'sku':'x'}},K())['state']=='rejected'

    # Check the actual runner write contract without changing customer records.
    from pathlib import Path
    import tempfile
    root = Path('.runtime/negotiation')
    root.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=root) as folder:
        with open(Path(folder) / 'probe', 'xb') as probe:
            probe.write(b'ok')
