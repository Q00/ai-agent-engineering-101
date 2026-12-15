import hashlib,io,json
from unittest.mock import patch

class MemoryFile(io.StringIO):
 def fileno(self):return 917

def test(run,kit):
 g=run.__globals__;p=g['payout'];record=g['record'];R=g['RECOVERY'];calls=[]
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
  with MemoryFile() as f:
   d='0x'+hashlib.sha256(('refund:'+R['tx']).encode()).hexdigest();record(f,**R,state='sending',data=d)
   assert not p(k,f,{**R,'amount':1},1,d,True)['ok']
   assert not p(k,f,R,344162,d)['ok']
   assert p(k,f,R,344162,d,True)['ok']
   assert not p(k,f,R,344162,d,True)['ok']
   f.seek(0);assert [json.loads(x)['state'] for x in f]==['sending','not_sent_owner_confirmed','sending','sent']
  assert len(calls)==2
  with MemoryFile() as f:
   class Fault:
    def pay(self,*a,**kw):raise PermissionError()
   record(f,**R,state='sending',data=d)
   try:p(Fault(),f,R,344162,d,True)
   except PermissionError:pass
   else:raise AssertionError('expected wallet failure')
   assert not p(k,f,R,344162,d,True)['ok']
   assert not p(k,f,R,344162,d)['ok']
 assert len(calls)==2
 assert run({'op':'scan','after':-501},kit)['error']=='bad_cursor'
 assert run({'op':'unknown'},kit)['error']=='bad_op'
 assert g['work']({'op':'retry_owner_confirmed','order':'other'},type('K',(),{'shop_url':'https://example.invalid'})(),None)['error']=='recovery_order_mismatch'
 return True
