def test(run,kit):
 v=run.__globals__['validate'];h='0x'+'a'*64;sender='0x'+'1'*40;shop='0x'+'2'*40
 e={'kind':'settle','round':4,'data':{'shop':'https://ours','tx_hash':h}};tx={'hash':h,'from':sender,'to':shop,'value':hex(900)};r={'transactionHash':h,'status':'0x1'}
 assert v(e,{'https://ours'},tx,r,shop,10,90)==(sender,900)
 for n,urls in [(91,{'https://ours'}),(1,{'https://other'})]:
  try:v(e,urls,tx,r,shop,10,n);assert False
  except ValueError:pass
