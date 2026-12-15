def test(run,k):
 a=run({'part':'logic','archive':12},k);b=run({'part':'logic','archive':True},k);c=run({'op':'fingerprint'},k)
 assert a['sha256']=='8138b56fd009b61980b243844da0d857a61e05113ed79c93d2ccf612904b4a33' and b['sha256']!=a['sha256']!=c['sha256']['logic']
 assert run({'op':'archive_v13'},k)==dict(ok=True,sha256=c['sha256'],written=False)
 assert run({'tool':'shop_supply','part':'logic'},k)['text']
 return True