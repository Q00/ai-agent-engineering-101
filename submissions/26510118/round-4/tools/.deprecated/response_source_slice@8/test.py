def test(run,k):
 for p,h in {'logic':'00c3649ecc9797eddb04ec913029edc4ddd7260590fed7652bbe6ffe080416da','test':'86381166202fe97c1bc7bef163c2b2c09b6904a2c53bd05db887510b00aa1cd1'}.items():
  assert run({'archive':True,'part':p},k)['sha256']==h
  assert run({'part':p},k)['sha256']!=h
  assert run({'tool':'shop_supply','part':p},k)['text']
 assert run({'op':'archive_v12'},k)['sha256']==run({'op':'fingerprint'},k)['sha256']
 return True