def test(run,kit):
 assert not run({'file':'../secret.txt'},kit)['ok']
 assert not run({'file':'tools/key.json'},kit)['ok']
 assert not run({'file':'tools/shop_checkout_status/logic.py','limit':6001},kit)['ok']
