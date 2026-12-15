def test(run,kit):
 import httpx
 class R:
  def raise_for_status(self):pass
  def json(self):return [{'seq':1,'kind':'join','data':{'merchant':{'wallet':'0xabc','url':'https://old'}}}]
 class C:
  def __init__(self,*a,**k):pass
  def __enter__(self):return self
  def __exit__(self,*a):pass
  def get(self,*a,**k):return R()
 g=run.__globals__;old=g['httpx'].Client;g['httpx'].Client=C
 class K:
  market='https://market.ourolabs.ai'
  def address(self,r):return '0xabc'
 try:
  x=run({},K());assert x['wallet_text_matches']==1 and x['join_samples'][0]['kind']=='join'
 finally:g['httpx'].Client=old
