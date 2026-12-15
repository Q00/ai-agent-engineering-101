"""Original SDK cmd_run boot, disposable stock/wallet/market; no real join/model/wallet use.
Unlike the prior fixture CLI, this never calls ParentHoldHTTP.begin_actual or constructs the public app manually.
"""
import contextlib,json,sys,threading,time,types,unittest,urllib.request
from pathlib import Path
from unittest.mock import patch
import test_parent_hold_http as T
S,ss,chm,kit=T.S,T.ss,T.chm,T.agent_kit
import miniapp
try:
 import sale_bootstrap as boot
except ModuleNotFoundError:
 boot=None

class SDKBoot(unittest.TestCase):
 @classmethod
 def setUpClass(cls):T.ParentHoldHTTP.setUpClass()
 @classmethod
 def tearDownClass(cls):T.ParentHoldHTTP.tearDownClass()
 def test_real_cmd_run_late_context_surface_and_rollback(self):self._boot()
 def test_final_signer_factory_return_is_adapted(self):self._boot(factory_return=True)
 def composition(self,t,args):
  return boot.Composition(kit,miniapp,chm,t.root,t.sd,'fixture',T.I.KEY,clock=lambda:t.clock,shop=T.SHOP)
 def before_sale(self,t,composition,act,url):pass
 def _boot(self,factory_return=False):
  t=T.ParentHoldHTTP('test_actual_installer_http_native_signer_and_rollback');t.setUp();t.fixture_db()
  approval=t.root.parent/'sdk_boot_hold.json';a=chm.make_approval(t.root);a['parent_accepted']=True
  approval.write_text(json.dumps(a),encoding='utf-8')
  self.assertTrue(chm.install(kit,t.root,approval)['installed']);rec=chm._INSTALL
  t.app_url='http://127.0.0.1:%d/'%S.free_port();url=t.app_url.rstrip('/')
  act=t.activation(shop_url=url,bind=ss.binding(t.root,t.wallet.address,url,t.market.url,1))
  ss._wj(t.sd/'SALE_SERVICE_ACTIVATION.json',act)
  (t.root/'agent.json').write_text(json.dumps({'persona':'offline fixture','goal':'no model calls',
    'llm':{'base':'market'},'run_minutes':1,'max_steps':1}),encoding='utf-8')
  args=types.SimpleNamespace(dir=str(t.root),market=t.market.url,owner=None,name=T.SHOP,buyer_only=False,
    with_buyer=False,port=int(url.rsplit(':',1)[1]),public_url=url,tunnel=False,
    app=S.free_port(),app_tunnel=False,app_host='127.0.0.1')
  stopped,idle=threading.Event(),threading.Event();errors=[];factory=miniapp.app
  def visible_page(*args,**kw):
   web=factory(*args,**kw);web.state.page_seen.set();return web
  def join(m,role,name,key,public,*args,**kw):
   self.assertEqual(m.base,t.market.url);m.token[role]=t.token;return {'name':name,'round':4}
  class EndBoot(Exception):pass
  class Clock:
   def __getattr__(self,key):return getattr(time,key)
   def sleep(self,seconds):
    if seconds==60:
     idle.set();stopped.wait(30);raise EndBoot()
    time.sleep(seconds)
  def run():
   try:kit.cmd_run(args)
   except EndBoot:pass
   except BaseException as e:
    import re
    reason=str(e) if isinstance(e,ss.sn.Refuse) and re.fullmatch('[a-z_]+',str(e))else ''
    import traceback
    frame=traceback.extract_tb(e.__traceback__)[-1]
    errors.append(type(e).__name__+(':'+reason if reason else '')+'@'+Path(frame.filename).name+':'+str(frame.lineno))
    idle.set()
  composition=None;thread=None
  sdk=rec['refs']['do'][0]
  class ConstructorFactory(sdk):
   def __new__(cls,keys,root):return sdk(keys,root)
  selected=ConstructorFactory if factory_return else kit.Signer
  try:
   with patch.object(kit,'Signer',selected),patch.object(kit.mk,'load_key',return_value=t.wallet),patch.object(kit.mk.Market,'join',join),\
        patch.object(kit.Model,'complete',side_effect=AssertionError('live Model forbidden')),\
        patch.object(kit.Mind,'loop',lambda m:None),patch.object(kit,'time',Clock()),\
        patch.object(miniapp,'app',visible_page):
    cm=self.composition(t,args) if boot is not None else contextlib.nullcontext()
    with cm as composition:
     thread=threading.Thread(target=run);thread.start();self.assertTrue(idle.wait(15),errors);self.assertEqual(errors,[])
     card=json.load(urllib.request.urlopen(url+'/.well-known/agent-card.json',timeout=3))
     self.assertEqual(len(card.get('products',[])),1,'Original cmd_run has no late-context sale composition')
     self.assertTrue(chm.install_ready(t.root))
     self.assertIs(kit.agent_app,rec['refs']['agent_app'][1])
     t.box,t.rt=composition.runtime.box,composition.runtime
     funcs={n:t.box.__dict__[n]for n in ('run','call','forge','handler')}
     if self.before_sale(t,composition,act,url) is False:
      stopped.set();thread.join(5);self.assertFalse(thread.is_alive());self.assertEqual(errors,[])
      return
     def exercise():
      status,answer=t.sale({'sku':S.SKU});self.assertEqual(status,200)
      result=answer['result'];token=S.find(result,'checkout_jwt');task=result.get('id')
      q=S.mk.jwt_payload(token,t.wallet.address)
      if not isinstance(q,dict):
       import re
       codes=[]
       def collect(value):
        if isinstance(value,dict):
         for key,val in value.items():
          if key in ('reason','why','error','state','refused') and isinstance(val,str) and re.fullmatch('[a-z_:.]+',val):codes.append(val)
          collect(val)
        elif isinstance(value,list):
         for item in value:collect(item)
       collect(answer)
       signer=t.box.ctx['signer']
       sig_codes=[x for x in getattr(signer,'refusals',[])if isinstance(x,str)and re.fullmatch('[a-z_:.]+',x)]
       self.fail('checkout absent; safe refusal codes='+str(codes)+'; signer='+str(sig_codes)+'; sdk_calls='+str(t.signs)+'; signer_mro='+str([c.__qualname__ for c in type(signer).__mro__])+'; instance_methods='+str([n for n,v in vars(signer).items()if callable(v)]))
      self.assertEqual(tuple(q[k]for k in ('unit','item','price','claim','shop_url','task')),
                       (S.UNIT,S.SKU,act['price'],'C',url,task))
      self.assertTrue(S.sn.verify_cert({'cert':q['cert'],'unit':S.UNIT,'sku':S.SKU},S.SKU,T.SHOP))
      self.assertLess(q['iat'],act['not_after'])
      records=[json.loads(line)for line in (t.sd/'SERVER_CAP_RECORD.jsonl').read_text(encoding='utf-8').splitlines()]
      self.assertEqual([(r['task'],r['buyer_claim'],r['unit'])for r in records],[(task,'buyer-fixture',S.UNIT)])
     native_codes=[];original_run=kit.subprocess.run
     def capture_run(*args,**kwargs):
      completed=original_run(*args,**kwargs)
      try:
       raw=completed.stdout.decode('utf-8')if isinstance(completed.stdout,bytes)else completed.stdout
       marked=next((line[len(kit.MARK):]for line in reversed(raw.splitlines())if line.startswith(kit.MARK)),raw)
       value=json.loads(marked)
       def codes(v):
        import re
        if isinstance(v,dict):
         for k,x in v.items():
          if k in ('error','error_type','reason','status')and isinstance(x,str)and re.fullmatch('[A-Za-z_:.0-9]+',x):native_codes.append(x)
          codes(x)
        elif isinstance(v,list):
         for x in v:codes(x)
       codes(value)
      except (ValueError,TypeError,AttributeError):pass
      return completed
     with patch.object(kit.subprocess,'run',capture_run):
      try:t.run_tool(exercise,t.clock)
      except AssertionError as e:raise AssertionError(str(e)+'; native codes='+str(native_codes))from None
     claim=(t.sd/('CLAIM_%s.json'%S.UNIT)).read_bytes();journal=(t.sd/'SIGN_JOURNAL.jsonl').read_bytes()
     t.rt.close('fixture_boot_rollback');self.assertEqual(t.sale({'sku':S.SKU})[0],503)
     self.assertEqual((t.sd/('CLAIM_%s.json'%S.UNIT)).read_bytes(),claim)
     self.assertEqual((t.sd/'SIGN_JOURNAL.jsonl').read_bytes(),journal)
     self.assertTrue(chm.install_ready(t.root))
     self.assertTrue(all(t.box.__dict__[n]is fn for n,fn in funcs.items()))
     stopped.set();thread.join(5);self.assertFalse(thread.is_alive());self.assertEqual(errors,[])
  finally:
   stopped.set()
   if thread is not None:thread.join(5)
   if composition is not None and getattr(composition,'runtime',None) is not None:
    signer=composition.runtime.box.ctx['signer'];signer.http.shutdown();signer.http.server_close()
   chm._rollback(rec);chm._INSTALL=None

if __name__=='__main__':unittest.main()
