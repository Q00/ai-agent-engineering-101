def test(run,kit):
    import json,base64
    def enc(s):return base64.urlsafe_b64encode(s).decode().rstrip('=')
    x='.'.join([enc(b'{"alg":"EIP191","typ":"JWT"}'),enc(b'{"item":"G159be1f8","price":1850}'),enc(bytes(65))])
    r=run({'jwt':x},kit)
    assert r['header_ok'] and r['signature_length']==65 and r['fields']['price']==1850 and x not in json.dumps(r)
    assert run({'jwt':'not-a-token'},kit)['format_error']