def test(run,kit):
 import base64
 s=base64.urlsafe_b64encode(bytes(65)).decode().rstrip('=')
 assert run({'jwt':'a.b.'+s},kit)['digest']=='c5d2460186f7233c927e7db2dcc703c0e500b653ca82273b7bfad8045d85a470'
