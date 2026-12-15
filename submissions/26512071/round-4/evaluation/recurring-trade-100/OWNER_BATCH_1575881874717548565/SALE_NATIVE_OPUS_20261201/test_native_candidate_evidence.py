"""Real frozen producer/reader, real SDK Model.complete; HTTP-only fixtures, never live trade evidence."""
import copy,io,json,shutil,tempfile,types,unittest
from pathlib import Path
from unittest.mock import patch
import native_candidate_evidence as ev
import native_offer_approval as n
import agent_kit,maroo,httpx
NOW=2000000000
RAW=Path(__file__).resolve().parent/'fixture_certified_inventory_v2.json'
class Resp(io.BytesIO):
 def __enter__(self):return self
 def __exit__(self,*a):return False
class EvidenceTests(unittest.TestCase):
 def setUp(self):
  self.tmp=tempfile.TemporaryDirectory(dir='C:/Users/qkrgk/AppData/Local/hermes/cache/scratch');self.base=Path(self.tmp.name)
  self.root=self.base/'root';self.root.mkdir();shutil.copyfile(ev.ROOT/ev.ps.BOUNDS,self.root/ev.ps.BOUNDS)
  self.cfg=n.Config(self.base/'private/pointer.json',self.base/'private/captures',self.base/'private/key',root=self.root)
  self.wallet=maroo.Wallet.generate();self.now=NOW;self.inv=ev.load(RAW)['raw'];self.inv['round']=4
  self.ctx={'root':str(self.root.resolve()),'wallet':self.wallet.address,'shop_url':'https://fixture.invalid','name':'kimchyoungman','market':'https://fixture-market.invalid'}
  rows=[{'seq':i,'hash':str(i),'prev':str(i-1)if i>1 else None,'kind':'settle','round':4,'ts':NOW-10,
     'data':{'sku':n.SKU,'amount':15000,'grade':'C','warranty_hours':0,'shop':'fixture-peer','buyer':'fixture-buyer'}}for i in range(1,4)]
  self.ledger={'state':'ok','complete':True,'error':None,'gaps':[],'link_breaks':[],'conflicts':[],'cursor':3,'rows':rows,'head_hash':'3','pages':1}
  self.stage,self.result=ev.prepare(self.cfg,self.ctx,copy.deepcopy(self.inv),self.ledger,NOW)
  self.assertEqual(self.result['native_price'],15000)
  self.calls=0;self.choice='SELECT_P';self.overrides={};self.error=None;self.advance=0;self.action='reply';self.outer={};self.due_change=0;self.require_native_economics=False
  context={'addresses':{'shop':self.wallet.address},'shop_url':self.ctx['shop_url'],'name':self.ctx['name'],
           'market':self.ctx['market'],'tokens':{'shop':'fixture-token'}}
  model=agent_kit.Model.__new__(agent_kit.Model);model.base='https://fixture-desk.invalid/llm/v1';model.model='market';model.key='';model.ctx=context
  self.svc=types.SimpleNamespace(root=self.root,ctx=context,kit=agent_kit,model=model,clock=lambda:self.now)
 def tearDown(self):self.tmp.cleanup()
 def reseal(self):
  p=self.stage/'authenticated_inventory_private.json';inv=ev.load(p);inv['raw_sha256']=n.sha256(n.canon(inv['raw']));ev.ps.atomic_write(str(p),inv)
  aliases,journals=ev.own_aliases(self.ctx);ev.write_pointer(self.cfg,self.stage,self.ctx,{'own_aliases':aliases,'journals':journals})
 def inventory_http(self,request):
  self.assertEqual((request.method,request.url.path),('GET','/api/inventory'))
  self.assertEqual(request.headers.get('authorization'),'Bearer fixture-token')
  return httpx.Response(200,json=copy.deepcopy(self.inv))
 def model_http(self,req,timeout=None):
  self.calls+=1;messages=json.loads(req.data)['messages'];self.assertEqual(messages[0]['content'],agent_kit.WORLD+'\n\n'+agent_kit.FORMAT)
  facts=json.loads(messages[1]['content'].split(n.FACTS_MARK,1)[1]);self.now+=self.advance
  if self.require_native_economics:
   economics=facts.get('current_economics',{})
   self.assertEqual(economics.get('evaluated_price_credits'),facts['native_price'])
   self.assertEqual(economics.get('shop_fee'),maroo.fees(facts['native_price'])['shop'])
   self.assertNotIn('net',facts['cost_parts_exact'])
   self.assertNotIn('shop_fee',facts['cost_parts_exact'])
   self.assertEqual([r['seq']for r in facts['eligible_settlements']],facts['eligible_sequences'])
   self.assertTrue(facts['ledger_coverage']['complete'])
  self.inv['storage_due_with_next_lot']+=self.due_change
  if self.error:raise self.error
  data={'nonce':facts['nonce'],'input_digest':facts['input_digest'],'decision':self.choice,'price_credits':15000 if self.choice=='SELECT_P'else None,
        'unit':n.UNIT,'sku':n.SKU,'grade':'C'};data.update(self.overrides)
  args={'to':facts['nonce'],'state':'completed','data':data};args.update(self.outer)
  text=json.dumps({'action':self.action,'args':args})
  return Resp(json.dumps({'choices':[{'message':{'content':text}}]}).encode())
 def run_model(self):
  original=httpx.Client
  def client(*a,**kw):kw['transport']=httpx.MockTransport(self.inventory_http);return original(*a,**kw)
  with patch.object(httpx,'Client',client),patch.object(agent_kit.urllib.request,'urlopen',self.model_http),\
       patch.object(agent_kit.Signer,'do',side_effect=AssertionError('wallet forbidden'))as sign,\
       patch.object(agent_kit.Toolbox,'forge',side_effect=AssertionError('forge forbidden'))as forge,\
       patch.object(agent_kit.mk.Market,'join',side_effect=AssertionError('join forbidden'))as join,\
       patch.object(maroo,'pay',side_effect=AssertionError('payment forbidden'))as pay:
   answer=n.run(self.svc,self.cfg)
   self.assertEqual([sign.call_count,forge.call_count,join.call_count,pay.call_count],[0,0,0,0]);return answer
 def refused(self):
  self.assertEqual(self.run_model()[0],409);self.assertEqual(self.calls,0)
 def test_real_producer_reader_model_and_replay(self):
  code,value=self.run_model();self.assertEqual((code,value.get('outcome')),(200,'selected_native_p'),value)
  sealed=n.verify_sealed(self.cfg.out_dir/'sealed'/(value['nonce']+'.json'),self.cfg)
  self.assertEqual((sealed['native_price'],sealed['selected_price']),(15000,15000));self.assertFalse(sealed['publication'])
  self.assertEqual(self.run_model()[1]['error'],'candidate_already_attempted');self.assertEqual(self.calls,1)
 def test_hold(self):
  self.choice='HOLD';code,value=self.run_model();self.assertEqual((code,value.get('outcome')),(200,'hold'),value)
 def test_model_economics_reference_native_price_not_ceiling(self):
  self.require_native_economics=True;code,value=self.run_model()
  self.assertEqual((code,value.get('outcome')),(200,'selected_native_p'),value)
 def test_wrong_model_price(self):
  self.overrides={'price_credits':15001};self.assertEqual(self.run_model()[0],422)
 def test_wrong_model_nonce(self):
  self.overrides={'nonce':'foreign'};self.assertEqual(self.run_model()[0],422)
 def test_wrong_model_digest(self):
  self.overrides={'input_digest':'foreign'};self.assertEqual(self.run_model()[0],422)
 def test_wrong_model_unit(self):
  self.overrides={'unit':'foreign'};self.assertEqual(self.run_model()[0],422)
 def test_wrong_model_grade(self):
  self.overrides={'grade':'A'};self.assertEqual(self.run_model()[0],422)
 def test_wrong_outer_to(self):
  self.outer={'to':'foreign'};self.assertEqual(self.run_model()[0],422)
 def test_not_completed(self):
  self.outer={'state':'working'};self.assertEqual(self.run_model()[0],422)
 def test_model_cannot_forge(self):
  self.action='forge';self.assertEqual(self.run_model()[0],422)
 def test_model_error_sealed_without_secret_message(self):
  self.error=TimeoutError('SECRET-MARKER');code,value=self.run_model();self.assertEqual(code,502,value)
  text=(self.cfg.out_dir/'sealed'/(value['nonce']+'.json')).read_text();self.assertNotIn('SECRET-MARKER',text)
  self.assertEqual(self.run_model()[1]['error'],'candidate_already_attempted');self.assertEqual(self.calls,1)
 def test_response_after_deadline_is_not_selected(self):
  self.advance=601;code,value=self.run_model();self.assertEqual((code,value.get('outcome')),(422,'rejected'),value)
  self.assertEqual(value['reason'],'selection_expired_after_model')
 def test_foreign_current_actor_wallet(self):
  self.svc.ctx['addresses']['shop']=maroo.Wallet.generate().address;self.refused()
 def test_foreign_context_in_signed_pointer(self):
  import hmac,hashlib
  ptr=ev.load(self.cfg.pointer_path);ptr['body']['context']['root']='foreign'
  ptr['hmac']=hmac.new(self.cfg.key_path.read_bytes(),n.canon(ptr['body']),hashlib.sha256).hexdigest();ev.ps.atomic_write(str(self.cfg.pointer_path),ptr);self.refused()
 def test_forged_A_certificate_rejected_even_resealed(self):
  p=self.stage/'authenticated_inventory_private.json';v=ev.load(p)
  next(u for u in v['raw']['units']if u['unit']==n.UNIT)['cert']['cert']['grade']='A'
  ev.ps.atomic_write(str(p),v);self.reseal();self.refused()
 def test_expired_goods_rejected_even_resealed(self):
  p=self.stage/'authenticated_inventory_private.json';v=ev.load(p)
  next(u for u in v['raw']['units']if u['unit']==n.UNIT)['expires_at']=1
  ev.ps.atomic_write(str(p),v);self.reseal();self.refused()
 def test_bounds_cost_one_rejected_even_resealed(self):
  p=self.stage/ev.ps.BOUNDS;v=ev.load(p);v['skus'][n.SKU]['all_in_cost_credits']=1;v['skus'][n.SKU]['cost_upper_bound_credits']=1
  ev.ps.atomic_write(str(p),v);self.reseal();self.refused()
 def test_fake_native_output_rejected_even_resealed(self):
  p=self.stage/ev.ps.PROPOSAL;v=ev.load(p);v['raw_native_output']['prices'][n.SKU]['price']=15001
  ev.ps.atomic_write(str(p),v);self.reseal();self.refused()
 def test_source_digest_tamper_rejected(self):
  (self.stage/'price_reader.py').write_text('raise RuntimeError()');self.refused()
 def test_changed_current_grade_rejected(self):
  next(u for u in self.inv['units']if u['unit']==n.UNIT)['grade']='B';self.refused()
 def test_stale_original_native_generation_rejected(self):
  self.now+=3601;self.refused()
 def test_missing_current_cost_is_refused_not_raised(self):
  self.inv.pop('storage_due_with_next_lot');self.refused()
 def test_current_cost_changed_after_model_is_rejected(self):
  self.due_change=1;code,value=self.run_model();self.assertEqual((code,value.get('outcome')),(422,'rejected'),value)
 def test_resealed_impossible_eligible_sequence_rejected(self):
  p=self.stage/'RESULT.json';v=ev.load(p);v['eligible_sequences']=[999999]
  ev.ps.atomic_write(str(p),v);self.reseal();self.refused()
 def test_resealed_false_basis_label_rejected(self):
  p=self.stage/ev.ps.PROPOSAL;v=ev.load(p);v['prices'][n.SKU]['basis_label']='not_the_original_native_basis'
  ev.ps.atomic_write(str(p),v);self.reseal();self.refused()
 def test_resealed_failed_inventory_capture_rejected(self):
  p=self.stage/'authenticated_inventory_private.json';v=ev.load(p);v['ok']=False
  ev.ps.atomic_write(str(p),v);self.reseal();self.refused()
 def test_negative_other_goods_cost_cannot_prepare(self):
  bad=copy.deepcopy(self.inv);bad['units'].append({'unit':'fixture-negative-goods','kind':'goods','cost':-1000000000})
  with self.assertRaises(Exception):ev.prepare(self.cfg,self.ctx,bad,self.ledger,NOW)
 def test_actual_hold_install_allows_only_private_staging(self):
  import hold_maintenance as hm
  self.assertNotEqual(self.root.resolve(),ev.ROOT.resolve())
  approval=hm.make_approval(self.root);approval['parent_accepted']=True
  path=self.base/'fixture_hold_approval.json';ev.ps.atomic_write(str(path),approval)
  self.assertIsNone(hm._INSTALL)
  try:
   result=hm.install(agent_kit,self.root,path);self.assertTrue(result.get('installed'),result)
   self.assertTrue(hm.install_ready(self.root))
   with self.assertRaises(hm.MaintenanceClosed):ev.ps.served_inventory(self.inv)
   stage,prepared=ev.prepare(self.cfg,self.ctx,copy.deepcopy(self.inv),self.ledger,NOW)
   verified=ev.verify(self.cfg,NOW,self.ctx,copy.deepcopy(self.inv))
   self.assertEqual(prepared['native_price'],verified['native_price'])
   self.assertTrue(hm.install_ready(self.root));self.assertEqual(self.calls,0)
   with self.assertRaises(hm.MaintenanceClosed):ev.ps.served_inventory(self.inv)
  finally:
   if hm._INSTALL is not None:hm._rollback(hm._INSTALL);hm._INSTALL=None
 def test_worker_accepts_original_fractional_capture_time(self):
  stage,prepared=ev.prepare(self.cfg,self.ctx,copy.deepcopy(self.inv),self.ledger,NOW+0.25)
  self.assertEqual(prepared['generated_at'],NOW)
  self.assertEqual(ev.load(stage/'authenticated_inventory_private.json')['fetched_at'],NOW+0.25)
 def test_worker_receives_no_actor_credentials(self):
  import os,subprocess
  original=subprocess.run
  with patch.dict(os.environ,{'ANTHROPIC_API_KEY':'fixture-sentinel','OWNED_ACTOR_TOKEN':'fixture-sentinel','NATIVE_TEST_SECRET':'fixture-sentinel'}):
   with patch.object(subprocess,'run',wraps=original)as run:
    ev.stage_worker('replay',self.stage,{'aliases':self.result['own_aliases']})
  env=run.call_args.kwargs['env']
  for key in ('ANTHROPIC_API_KEY','OWNED_ACTOR_TOKEN','NATIVE_TEST_SECRET'):
   self.assertFalse(key in env,'actor_credential_in_worker_environment')
 def test_fresh_transport_import_has_fixed_helper_path(self):
  import subprocess,os
  code="import sys;sys.path[:0]="+repr([str(ev.HERE.parent),str(ev.ROOT),str(ev.ROOT.parents[2]/'scripts/round4')])+";import decision_transport_launch as d,agent_kit;v=d.DecisionService(agent_kit,None,{}).native_offer_prepare();assert v[1].get('error')=='actor_context_required',v"
  env={k:v for k,v in os.environ.items()if not k.upper().startswith(('PYTHON','__PYVENV'))}
  env.update(TMP=str(self.base),TEMP=str(self.base),TMPDIR=str(self.base))
  p=subprocess.run([__import__('sys').executable,'-I','-X','utf8','-c',code],cwd=ev.ROOT,env=env,capture_output=True,timeout=30)
  self.assertEqual(p.returncode,0,p.stderr.decode('utf-8',errors='replace'))
 def test_matching_authoritative_inventory_context_is_allowed(self):
  inv=copy.deepcopy(self.inv)
  inv.update(root=self.ctx['root'],wallet=self.ctx['wallet'],shop_url=self.ctx['shop_url'])
  self.assertEqual(ev.unit_ok(inv,self.ctx,NOW)['unit'],n.UNIT)
 def test_foreign_authoritative_inventory_context_is_rejected(self):
  for key in ('root','wallet','shop_url'):
   inv=copy.deepcopy(self.inv);inv[key]='foreign'
   with self.assertRaises(ValueError):ev.unit_ok(inv,self.ctx,NOW)
 def test_default_root_and_once_only_state_are_durable(self):
  self.assertEqual(n.default_config().root,ev.ROOT)
  self.assertEqual(n.default_config().out_dir.parent,ev.ROOT/'.kit/native_offer_approval_private')
 def test_fixed_client_prepare_route_select_and_replay(self):
  import decision_transport_launch as dt,native_offer_approval_client as cli,urllib.parse
  from starlette.testclient import TestClient
  svc=dt.DecisionService(agent_kit,self.svc.model,self.svc.ctx,clock=lambda:self.now);svc.root=self.root
  async def inner(scope,receive,send):raise AssertionError('inner app not allowed')
  tc=TestClient(dt.OwnedDecisionLayer(inner,svc,'appkey',18840),base_url='http://127.0.0.1:18840',client=('127.0.0.1',5555))
  appkey=self.base/'app.key';appkey.write_text('appkey')
  original=httpx.Client
  def client(*a,**kw):kw['transport']=httpx.MockTransport(self.inventory_http);return original(*a,**kw)
  def fwd(req,timeout=None):
   if isinstance(req,str):
    after=int(urllib.parse.parse_qs(urllib.parse.urlparse(req).query)['after'][0]);return Resp(json.dumps(self.ledger['rows']if after==0 else []).encode())
   if 'fixture-desk.invalid' in req.full_url:return self.model_http(req,timeout)
   r=tc.request(req.get_method(),req.full_url,content=req.data,headers=dict(req.header_items()))
   if r.status_code!=200:raise cli.urllib.error.HTTPError(req.full_url,r.status_code,'fixture',{},io.BytesIO(r.content))
   response=Resp(r.content);response.status=r.status_code;return response
  with patch.object(n,'default_config',lambda:self.cfg),patch.object(cli,'APP_KEY',appkey),patch.object(httpx,'Client',client),patch.object(agent_kit.urllib.request,'urlopen',fwd):
   with patch('sys.stdout',io.StringIO()):self.assertEqual(cli.main(prepare=True),0)
   self.assertEqual(self.calls,0)
   with patch('sys.stdout',io.StringIO()):self.assertEqual(cli.main(),0)
   self.assertEqual(self.calls,1)
   with patch('sys.stdout',io.StringIO()):self.assertEqual(cli.main(),1)
   self.assertEqual(self.calls,1)
   headers={'host':'127.0.0.1:18840','x-owner-decision':'1','cookie':'miniapp_access=appkey'}
   for endpoint in ('native-offer','native-offer-prepare'):
    self.assertEqual(tc.post('/api/owned-decision/'+endpoint,headers=headers,content=b'{"price":1}').status_code,400)
    self.assertEqual(tc.post('/api/owned-decision/'+endpoint+'?price=1',headers=headers,content=b'').status_code,400)
    self.assertEqual(tc.post('/api/owned-decision/'+endpoint,headers={**headers,'cookie':''},content=b'').status_code,403)
   self.assertEqual(self.calls,1)
if __name__=='__main__':unittest.main()
