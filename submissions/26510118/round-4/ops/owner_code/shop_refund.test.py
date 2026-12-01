import hashlib,io,json
from unittest.mock import patch

class MemoryFile(io.StringIO):
 def fileno(self):return 917

def test(run,kit):
 g=run.__globals__;p=g['payout'];calls=[]
 class Wallet:
  def pay(self,to,wei,data,role):
   assert role=='shop' and wei>0 and to.lower()!=to
   assert to==g['checksum'](to) and len(data)==66
   calls.append((to,wei,data));return '0x'+'7'*64
 k=Wallet();dst='0x52908400098527886e0f7030069857d2e4169ee7'
 assert g['checksum'](dst)=='0x52908400098527886E0F7030069857D2E4169EE7'
 z=dict(tx='0x'+'8'*64,to=dst,amount=100);data='0x'+'9'*64
 with patch.object(g['os'],'fsync',lambda fd:None):
  with MemoryFile() as f:
   assert p(k,f,z,100,data)['ok']
   assert p(k,f,z,100,data)['error']=='already_recorded_check_receipt'
   assert calls[0][0]=='0x52908400098527886E0F7030069857D2E4169EE7'
   f.seek(0);assert [json.loads(x)['state'] for x in f]==['sending','sent']
 assert len(calls)==1
 K=type('K',(),{'shop_url':'https://new-shop.trycloudflare.com/.well-known/agent-card.json'})()
 u=g['our_urls'](K)
 assert 'https://new-shop.trycloudflare.com' in u and 'https://new-shop.trycloudflare.com/.well-known/agent-card.json' in u
 assert all(s in u and s+'/.well-known/agent-card.json' in u for s in g['SEED'])
 assert g['JOIN'].findall('09:00:00 [market] shop joined as Kiro Select at https://a-b.trycloudflare.com, round 4')==['https://a-b.trycloudflare.com']
 assert g['full']({'amount':346500,'shop_fee':3675})==346500 and g['full']({'amount':96669,'shop_fee':1176})==96669
 assert run({'op':'scan','after':-501},kit)['error']=='bad_cursor'
 assert run({'op':'unknown'},kit)['error']=='bad_op'
 assert run({'op':'retry_owner_confirmed','order':'o-a55d4a1d30f0'},kit)['error']=='bad_op'
 return True
