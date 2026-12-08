def test(run,kit):
    import importlib.util,base64,json,sys
    from pathlib import Path
    sys.path.insert(0,str(Path(__file__).resolve().parent))
    from logic import find
    def enc(x): return base64.urlsafe_b64encode(x).decode().rstrip('=')
    a=enc(b'{"alg":"EIP191","typ":"JWT"}'); b=enc(json.dumps({'item':'rice','unit':'u','claim':'B','price':11190,'iat':100,'task':'private'}).encode())
    t=a+'.'+b+'.'+enc(b'x'*65)
    x=run({'jwt':t},kit)
    assert x['header_ok'] and x['signature_length']==65 and 'private' not in str(x)
    assert run({'jwt':'broken'},kit)['format_error']
    rows={'opaque':{'jwt':t}}
    args={'sku':'rice','grade':'B','price':11190,'since':99,'until':101}
    assert len(find(rows,args,'0x0'))==1 and not find(rows,dict(args,since=101),'0x0')
    if importlib.util.find_spec('eth_account'):
        from eth_account import Account
        from eth_account.messages import encode_defunct
        ac=Account.create(); s=ac.sign_message(encode_defunct(text=a+'.'+b)).signature
        rows['opaque']['jwt']=a+'.'+b+'.'+enc(s)
        assert find(rows,args,ac.address)[0]['matches_shop_wallet']
        assert not find(rows,args,'0x0')[0]['matches_shop_wallet']