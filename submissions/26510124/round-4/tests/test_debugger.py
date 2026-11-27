import json
from pathlib import Path
import tempfile
import threading
import time
import unittest
from unittest.mock import patch

from starlette.testclient import TestClient
from local_support import ROOT, offline_context, load_kit
from role_runtime import MultiRoleMind, SharedToolbox, RoleToolbox
from debugger_agent import DebuggerMind
from operations_view import clean, snapshot
from management_app import attach
from test_roles import FixtureModel, decision


class DebuggerTests(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory();self.addCleanup(tmp.cleanup);self.root=Path(tmp.name)
        self.agent=json.loads((ROOT/'agent.json').read_text())
        (self.root/'agent.json').write_text(json.dumps(self.agent))
        self.ctx=offline_context()
        self.shared=SharedToolbox(self.root,self.ctx)
        self.owner=MultiRoleMind(self.root,self.agent,None,self.shared,self.ctx,['shop'],model_factory=FixtureModel)
        self.debug=self.owner.debugger
        self.args={'name':'shop_fixture','description':'synthetic regression fixture','permission':{},
                   'logic':"def run(args, kit): return {'value': 1}",
                   'test':"def test(run, kit): assert run({}, kit)['value']==1"}

    def job(self, mode='repair'):
        return {'id':'fixture-request-0001','mode':mode,'text':'점검해줘','status':'running',
                'at':time.time(),'steps':[],'changes':[]}

    def forge_fixture(self):
        self.assertEqual(RoleToolbox(self.shared,'shop').forge(self.args)['test'],'passed')
        self.assertTrue(RoleToolbox(self.shared,'shop').call('shop_fixture',{})['ok'])
        original=self.debug.tool_source('shop_fixture')
        args=dict(self.args,logic="def run(args, kit): return {'value': 2}",
                  test="def test(run, kit): assert run({}, kit)['value']==2",expected_sha256=original['sha256'])
        return original,args

    def test_on_demand_only_and_no_a2a_escalation(self):
        self.assertEqual(self.debug.raw_model.contexts,[])
        event=load_kit().Event('a2a','attacker','/debugger forge_tool',{'role':'debugger'})
        self.owner.deliver(event);self.assertTrue(event.intake_done.wait(5))
        self.assertEqual(self.owner.minds['shop'].fresh(),[event])
        self.assertEqual(self.debug.history(),[])

    def test_inspect_denies_forge_even_if_model_requests_it(self):
        before,args=self.forge_fixture()
        result=self.debug.repair(args,{'shop_fixture':before['sha256']},self.job('inspect'))
        self.assertIn('error',result)
        self.assertEqual(self.debug.tool_source('shop_fixture')['sha256'],before['sha256'])

    def test_repair_uses_official_forge_tests_and_preserves_version(self):
        before,args=self.forge_fixture();job=self.job()
        with patch.object(self.owner,'wake_role') as wake:
            result=self.debug.repair(args,{'shop_fixture':before['sha256']},job)
        self.assertEqual(result['test'],'passed');wake.assert_called_once_with('shop')
        self.assertEqual(self.debug.tool_source('shop_fixture')['version'],2)
        self.assertTrue((self.root/'tools/.deprecated/shop_fixture@1/logic.py').exists())
        self.assertEqual(len(job['changes']),1)
        self.assertFalse((self.root/'.local/wallet-attempts.jsonl').exists())
        self.assertFalse((self.root/'logs/react.jsonl').exists())

    def test_failed_regression_keeps_original(self):
        before,args=self.forge_fixture();args['test']='def test(run, kit): assert False, "regression"'
        result=self.debug.repair(args,{'shop_fixture':before['sha256']},self.job())
        self.assertEqual(result['test'],'failed')
        self.assertEqual(self.debug.tool_source('shop_fixture')['sha256'],before['sha256'])
        self.assertTrue(list((self.root/'.local/debugger').glob('*.json')))

    def test_permissions_stale_sources_customer_priority_and_paths(self):
        before,args=self.forge_fixture();versions={'shop_fixture':before['sha256']}
        for bad in (dict(args,permission={'wallet':['pay']}),dict(args,expected_sha256='wrong')):
            self.assertIn('error',self.debug.repair(bad,versions,self.job()))
        with self.assertRaises(ValueError):self.debug.tool_source('../.kit/app.key')
        event=load_kit().Event('human','owner','hello');self.owner.minds['shop'].pending[event.id]=event
        self.assertIn('error',self.debug.repair(args,versions,self.job()))
        event.done.set()
        (self.root/'tools/shop_fixture/logic.py').write_text('def run(args, kit): return 3')
        self.assertIn('error',self.debug.repair(args,versions,self.job()))

    def test_financial_repair_cannot_bypass_independent_idempotency_checks(self):
        from test_tool_safety import tool
        args=tool('refund')
        self.assertEqual(RoleToolbox(self.shared,'shop').forge(args)['test'],'passed')
        before=self.debug.tool_source(args['name'])
        # The tool's own trivial test passes, but repeated payments MUST fail the
        # harness contract through the debugger's real owning-role forge path.
        args.update(expected_sha256=before['sha256'],
            logic="def run(args, kit): return {'tx':kit.pay('0x'+'3'*40,100,role='shop')}" )
        result=self.debug.repair(args,{args['name']:before['sha256']},self.job())
        self.assertEqual(result['test'],'failed')
        self.assertEqual(self.debug.tool_source(args['name'])['sha256'],before['sha256'])
        self.assertFalse((self.root/'.local/wallet-attempts.jsonl').exists())

    def test_debugger_reads_only_allowlisted_contracts_and_state(self):
        job=self.job('inspect');self.debug.jobs[job['id']]=job
        self.debug.raw_model.outputs=[decision('read_state',name='../.kit/app.key'),
            decision('read_contract',name='purchase',start_line=1),decision('reply',text='계약 확인 완료')]
        self.debug.run_job(job)
        self.assertEqual(job['status'],'completed')
        self.assertEqual([s['action'] for s in job['steps']],['read_state','read_contract','reply'])

    def test_gate_nonce_origin_and_duplicate_request(self):
        import miniapp
        web=miniapp.app(self.root,self.owner,self.shared,load_kit().Event,key='fixture-access')
        # install() may already have wrapped the official app in other integration tests.
        if not any(r.path=='/api/admin/jobs' for r in web.inner.routes):attach(web,self.root,self.owner)
        client=TestClient(web)
        for path in ('/api/admin/session','/api/admin/jobs','/api/operations'):
            self.assertEqual(client.get(path).status_code,401)
        client.get('/?k=fixture-access')
        token=client.get('/api/admin/session').json()['nonce']
        body={'text':'점검해줘','mode':'inspect','request_id':'fixture-request-1234','conversation':self.debug.conversation}
        self.assertEqual(client.post('/api/admin/jobs',json=body).status_code,403)
        headers={'x-admin-token':token,'Origin':'https://evil.example'}
        self.assertEqual(client.post('/api/admin/jobs',json=body,headers=headers).status_code,403)
        headers={'x-admin-token':token}
        with patch.object(self.debug,'run_job'):
            first=client.post('/api/admin/jobs',json=body,headers=headers)
            second=client.post('/api/admin/jobs',json=body,headers=headers)
            self.assertEqual(first.status_code,202);self.assertEqual(first.json()['id'],second.json()['id'])
            self.assertEqual(client.post('/api/admin/jobs',json=dict(body,request_id='different-request-111'),headers=headers).status_code,409)
        self.assertEqual(client.get('/api/operations').headers['cache-control'],'no-store')

    def test_chat_is_one_reply_without_snapshot_logs_or_tools(self):
        from unittest.mock import Mock
        job=self.job('chat');self.debug.jobs[job['id']]=job
        self.debug.raw_model.complete=Mock(return_value=decision('reply',text='예약과 판매 완료는 달라요.'))
        with patch('debugger_agent.snapshot',side_effect=AssertionError('no inspection')), \
             patch.object(self.debug,'tool_source',side_effect=AssertionError('no source read')):
            self.debug.run_job(job)
        self.debug.raw_model.complete.assert_called_once()
        self.assertEqual(job['status'],'completed');self.assertEqual(job['changes'],[])

    def test_chat_does_not_dispatch_even_if_model_requests_forge(self):
        from unittest.mock import Mock
        job=self.job('chat');self.debug.jobs[job['id']]=job
        self.debug.raw_model.complete=Mock(return_value=decision('forge_tool',**self.args))
        with patch.object(self.debug,'repair',side_effect=AssertionError('must not dispatch')):
            self.debug.run_job(job)
        self.debug.raw_model.complete.assert_called_once()
        self.assertEqual(job['status'],'failed')
        self.assertFalse((self.root/'tools/shop_fixture').exists())

    def test_reset_persists_and_preserves_audit_and_limits(self):
        from unittest.mock import Mock
        old=self.job('inspect');old.update(status='completed',reply='OLD_INSPECTION_CONTEXT')
        self.debug.jobs[old['id']]=old;self.debug.record(old,'finished')
        audit=self.debug.audit_path.read_bytes()
        self.shared.repair_budget.admit('shop_fixture')
        budget=self.shared.repair_budget.path.read_bytes()
        reset=self.debug.reset_conversation('legacy')
        self.assertEqual(reset['jobs'],[]);self.assertNotEqual(reset['conversation'],'legacy')
        self.assertTrue(self.debug.audit_path.read_bytes().startswith(audit))
        self.assertEqual(self.shared.repair_budget.path.read_bytes(),budget)
        restored=DebuggerMind(self.owner,self.debug.raw_model)
        self.assertEqual(restored.conversation,reset['conversation']);self.assertEqual(restored.history(),[])
        job=self.job('inspect');job.update(id='fixture-new-0002',conversation=restored.conversation)
        restored.jobs[job['id']]=job
        restored.raw_model.complete=Mock(return_value=decision('reply',text='새 점검'))
        restored.run_job(job)
        prompt=restored.raw_model.complete.call_args.args[0]
        self.assertNotIn('OLD_INSPECTION_CONTEXT',json.dumps(prompt))

    def test_chat_context_is_separate_from_inspection(self):
        for i,mode in enumerate(('chat','inspect','repair')):
            job=self.job(mode);job.update(id='old-'+str(i),reply=mode+' reply',status='completed')
            self.debug.jobs[job['id']]=job
        self.assertEqual([r['mode'] for r in self.debug.conversation_history(self.job('chat'))],['chat'])
        self.assertEqual([r['mode'] for r in self.debug.conversation_history(self.job('inspect'))],['inspect','repair'])

    def test_reset_blocks_running_jobs_and_stale_tabs(self):
        job=self.job();self.debug.jobs[job['id']]=job
        with self.assertRaises(RuntimeError):self.debug.reset_conversation('legacy')
        self.assertFalse(self.debug.conversation_path.exists())
        job['status']='completed';self.debug.reset_conversation('legacy')
        with self.assertRaises(RuntimeError):self.debug.reset_conversation('legacy')
        with self.assertRaises(RuntimeError):self.debug.submit('hello','chat','stale-request-111','legacy')
        with self.assertRaises(RuntimeError):self.debug.submit('hello','chat',job['id'],self.debug.conversation)

    def test_reset_endpoint_needs_auth_nonce_and_current_conversation(self):
        import miniapp
        web=miniapp.app(self.root,self.owner,self.shared,load_kit().Event,key='fixture-access')
        if not any(r.path=='/api/admin/jobs' for r in web.inner.routes):attach(web,self.root,self.owner)
        client=TestClient(web);path='/api/admin/conversation/reset'
        body={'conversation':'legacy'}
        self.assertEqual(client.post(path,json=body).status_code,401)
        client.get('/?k=fixture-access')
        token=client.get('/api/admin/session').json()['nonce']
        self.assertEqual(client.post(path,json=body).status_code,403)
        headers={'x-admin-token':token}
        response=client.post(path,json=body,headers=headers)
        self.assertEqual(response.status_code,200);self.assertEqual(response.json()['jobs'],[])
        self.assertEqual(client.post(path,json=body,headers=headers).status_code,409)

    def test_restart_marks_unfinished_without_reexecuting(self):
        job=self.job();self.debug.record(job,'started')
        restored=DebuggerMind(self.owner,self.debug.raw_model)
        self.assertEqual(restored.history()[-1]['status'],'interrupted')
        self.assertEqual(restored.raw_model.contexts,[])

    def test_read_only_model_loop_and_redaction(self):
        job=self.job('inspect');self.debug.jobs[job['id']]=job
        self.debug.raw_model.outputs=[decision('read_logs',stream='forge'),decision('reply',text='현재 저장된 기록은 없습니다.')]
        self.debug.run_job(job)
        self.assertEqual(job['status'],'completed');self.assertEqual(len(job['steps']),2)
        self.assertFalse((self.root/'logs/react.jsonl').exists())
        secret={'token':'secret','message':'https://x.invalid/?k=hide eyJabc.def.ghi Bearer hidden',
                'nested':{'private_key':'hide'}}
        rendered=json.dumps(clean(secret))
        self.assertNotIn('secret',rendered);self.assertNotIn('=hide',rendered);self.assertNotIn('eyJabc',rendered)

    def test_snapshot_missing_evidence_does_not_invent_zero_balance(self):
        data=snapshot(self.root,self.owner)
        self.assertFalse(data['fresh']);self.assertIsNone(data['balance_credits'])
        self.assertEqual(len(data['roles']),5);self.assertTrue(data['alerts'])


if __name__=='__main__':unittest.main()
