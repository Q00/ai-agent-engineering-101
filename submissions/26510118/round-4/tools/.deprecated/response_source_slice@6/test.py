def test(run,k):
 for p,h in {'logic':'00c3649ecc9797eddb04ec913029edc4ddd7260590fed7652bbe6ffe080416da','test':'86381166202fe97c1bc7bef163c2b2c09b6904a2c53bd05db887510b00aa1cd1'}.items():
  x=run({'archive':True,'part':p},k);assert x['ok'] and x['sha256']==h and x['text']
  y=run({'part':p},k);assert y['ok'] and y['sha256']!=h
 assert set(run({'op':'fingerprint'},k)['sha256'])=={'logic','test'}
 return True