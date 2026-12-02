def test(run,kit):
 import json
 with open('shop_front_v31_snapshot.py',encoding='utf-8') as f:s=f.read()
 ns={};exec(compile(s,'original','exec'),ns)
 # The wrapper itself must remain valid and snapshot must be the intended version.
 assert "payload['iat']=int(now)" in s
 assert "shop_front_v20_backup.py" in s
