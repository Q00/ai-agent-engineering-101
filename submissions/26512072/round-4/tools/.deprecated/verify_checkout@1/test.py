def test(run,kit):
 import base64
 s=base64.urlsafe_b64encode(bytes(65)).decode().rstrip('=')
 assert run({'jwt':'a.b.'+s},kit)['valid']
