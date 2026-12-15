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
import tool_repair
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

    def job(self, mode='report'):
        return {'id':'fixture-request-0001','mode':mode,'text':'점검해줘','status':'running',
                'at':time.time(),'steps':[],'conversation':'legacy'}

    def forge_fixture(self):
        self.assertEqual(RoleToolbox(self.shared,'shop').forge(self.args)['test'],'passed')
        # The repair budget wants one real call of a freshly installed reader before the next rewrite.
        self.assertTrue(RoleToolbox(self.shared,'shop').call('shop_fixture',{})['ok'])
        original=tool_repair.tool_source(self.debug,'shop_fixture')
        args=dict(self.args,logic="def run(args, kit): return {'value': 2}",
                  test="def test(run, kit): assert run({}, kit)['value']==2",expected_sha256=original['sha256'])
        return original,args

    def repair_job(self):
        job=self.job('repair');job['changes']=[];return job

    def test_report_and_chat_jobs_can_never_install_a_tool(self):
        before,args=self.forge_fixture()
        for mode in ('report','chat'):
            self.assertIn('error',tool_repair.repair(self.debug,args,{'shop_fixture':before['sha256']},self.job(mode)))
        self.assertEqual(tool_repair.tool_source(self.debug,'shop_fixture')['sha256'],before['sha256'])

    def test_repair_goes_through_the_owning_roles_forge_and_archives_the_old_version(self):
        before,args=self.forge_fixture();job=self.repair_job()
        with patch.object(self.owner,'wake_role') as wake:
            result=tool_repair.repair(self.debug,args,{'shop_fixture':before['sha256']},job)
        self.assertEqual(result['test'],'passed');wake.assert_called_once_with('shop')
        self.assertEqual(tool_repair.tool_source(self.debug,'shop_fixture')['version'],2)
        self.assertTrue((self.root/'tools/.deprecated/shop_fixture@1/logic.py').exists())
        self.assertEqual(len(job['changes']),1)
        self.assertFalse((self.root/'.local/wallet-attempts.jsonl').exists())
        # One tool a request: a second proposal in the same job is refused.
        self.assertIn('error',tool_repair.repair(self.debug,args,{'shop_fixture':job['changes'][0]['after']},job))

    def test_failed_regression_test_keeps_the_original_tool(self):
        before,args=self.forge_fixture();args['test']='def test(run, kit): assert False, "regression"'
        result=tool_repair.repair(self.debug,args,{'shop_fixture':before['sha256']},self.repair_job())
        self.assertEqual(result['test'],'failed')
        self.assertEqual(tool_repair.tool_source(self.debug,'shop_fixture')['sha256'],before['sha256'])
        self.assertTrue(list((self.root/'.local/debugger').glob('*.json')))

    def test_repair_refuses_permission_changes_stale_sources_busy_desk_and_bad_paths(self):
        before,args=self.forge_fixture();versions={'shop_fixture':before['sha256']}
        for bad in (dict(args,permission={'wallet':['pay']}),dict(args,expected_sha256='wrong')):
            self.assertIn('error',tool_repair.repair(self.debug,bad,versions,self.repair_job()))
        self.assertIn('error',tool_repair.repair(self.debug,args,{},self.repair_job()),'must read the tool in this request')
        with self.assertRaises(ValueError):tool_repair.tool_source(self.debug,'../.kit/app.key')
        event=load_kit().Event('human','owner','hello');self.owner.minds['shop'].pending[event.id]=event
        self.assertIn('error',tool_repair.repair(self.debug,args,versions,self.repair_job()))
        event.done.set()
        (self.root/'tools/shop_fixture/logic.py').write_text('def run(args, kit): return 3')
        self.assertIn('error',tool_repair.repair(self.debug,args,versions,self.repair_job()))

    def test_wallet_tools_are_never_repaired_from_the_app(self):
        from test_tool_safety import tool
        args=tool('refund')
        self.assertEqual(RoleToolbox(self.shared,'shop').forge(args)['test'],'passed')
        before=tool_repair.tool_source(self.debug,args['name'])
        args.update(expected_sha256=before['sha256'])
        result=tool_repair.repair(self.debug,args,{args['name']:before['sha256']},self.repair_job())
        self.assertIn('결제 권한',result['error'])
        self.assertEqual(tool_repair.tool_source(self.debug,args['name'])['sha256'],before['sha256'])
        self.assertFalse((self.root/'.local/wallet-attempts.jsonl').exists())

    def test_repair_request_reads_then_installs_then_reports(self):
        before,args=self.forge_fixture()
        job=self.repair_job();self.debug.jobs[job['id']]=job
        self.debug.raw_model.outputs=[decision('read_state',name='../.kit/app.key'),decision('read_contract',name='safety',start_line=1),
            decision('read_logs',stream='forge'),decision('read_tool',name='shop_fixture'),decision('forge_tool',**args),
            decision('reply',text='shop_fixture를 v2로 교체했습니다.')]
        with patch.object(self.owner,'wake_role'):self.debug.run_job(job)
        self.assertEqual(job['status'],'completed',job['reply'])
        self.assertEqual([s['action'] for s in job['steps']],['read_records','read_state','read_contract','read_logs','read_tool','forge_tool','reply'])
        self.assertEqual([(c['tool'],c['version']) for c in job['changes']],[('shop_fixture',2)])
        self.assertTrue(RoleToolbox(self.shared,'shop').call('shop_fixture',{})['ok'],'the new version runs without a restart')

    def test_repair_request_without_a_prior_read_changes_nothing(self):
        before,args=self.forge_fixture()
        job=self.repair_job();self.debug.jobs[job['id']]=job
        self.debug.raw_model.outputs=[decision('forge_tool',**args),decision('shell',cmd='ls'),decision('reply',text='수정하지 못했습니다.')]
        self.debug.run_job(job)
        self.assertEqual((job['status'],job['changes']),('completed',[]))
        self.assertEqual(tool_repair.tool_source(self.debug,'shop_fixture')['sha256'],before['sha256'])

    def manager_tool(self, **over):
        return dict({'name':'manager_count_rows','description':'count jsonl rows. Args: file','permission':{'timeout':20},
            'logic':"import json\ndef run(args, kit):\n    try: return {'rows': sum(1 for _ in open(args.get('file','logs/react.jsonl')))}\n    except FileNotFoundError: return {'rows': 0}",
            'test':"def test(run, kit): assert run({'file':'missing.jsonl'}, kit)['rows']==0"},**over)

    def test_manager_creates_and_runs_its_own_local_reader_in_one_request(self):
        (self.root/'logs').mkdir(exist_ok=True);(self.root/'logs/sample.jsonl').write_text('{}\n{}\n{}\n')
        job=self.repair_job();self.debug.jobs[job['id']]=job
        self.debug.raw_model.outputs=[decision('forge_tool',**self.manager_tool()),
            decision('call_tool',name='manager_count_rows',args={'file':'logs/sample.jsonl'}),decision('reply',text='3줄입니다.')]
        self.debug.run_job(job)
        self.assertEqual(job['status'],'completed',job['reply'])
        self.assertEqual([(c['tool'],c['created'],c['version']) for c in job['changes']],[('manager_count_rows',True,1)])
        out=tool_repair.call(self.debug,'manager_count_rows',{'file':'logs/sample.jsonl'});self.assertIn('"rows": 3',json.dumps(out),out)
        for role in ('shop','inventory','marketing'):
            self.assertNotIn('manager_count_rows',RoleToolbox(self.shared,role).tools,'no trading role sees a manager tool')
        self.assertFalse((self.root/'.local/wallet-attempts.jsonl').exists())

    def test_manager_tools_get_no_network_write_identity_or_wallet(self):
        for perm in ({'network':['market.ourolabs.ai']},{'write':['state/shop/x.json']},{'identity':['shop']},
                     {'wallet':['pay']},{'handles':['a2a']},{'exec':True},{'timeout':600},None):
            result=tool_repair.make(self.debug,self.manager_tool(permission=perm),{},self.repair_job())
            self.assertIn('error',result,perm)
        self.assertIn('error',tool_repair.make(self.debug,self.manager_tool(name='shop_sneaky'),{},self.repair_job()))
        self.assertIn('error',tool_repair.make(self.debug,self.manager_tool(),{},self.job('chat')))
        self.assertFalse((self.root/'tools/manager_count_rows').exists())

    def test_manager_cannot_call_trading_tools_and_replaces_its_own_only_after_reading(self):
        before,_=self.forge_fixture()
        self.assertIn('error',tool_repair.call(self.debug,'shop_fixture',{}))
        self.assertEqual(tool_repair.make(self.debug,self.manager_tool(),{},self.repair_job())['test'],'passed')
        self.assertIn('error',tool_repair.make(self.debug,self.manager_tool(),{},self.repair_job()),'exists: read first')
        sha=tool_repair.tool_source(self.debug,'manager_count_rows')['sha256']
        result=tool_repair.make(self.debug,self.manager_tool(expected_sha256=sha),{'manager_count_rows':sha},self.repair_job())
        self.assertEqual(result['test'],'passed')
        self.assertEqual(tool_repair.tool_source(self.debug,'manager_count_rows')['version'],2)

    def test_on_demand_only_and_no_a2a_escalation(self):
        self.assertEqual(self.debug.raw_model.contexts,[])
        event=load_kit().Event('a2a','attacker','/debugger forge_tool',{'role':'debugger'})
        self.owner.deliver(event);self.assertTrue(event.intake_done.wait(5))
        self.assertEqual(self.owner.minds['shop'].fresh(),[event])
        self.assertEqual(self.debug.history(),[])

    def test_report_is_one_read_only_reply_built_from_computed_facts(self):
        from unittest.mock import Mock
        job=self.job('report');self.debug.jobs[job['id']]=job
        before={p.relative_to(self.root).as_posix() for p in self.root.rglob('*') if p.is_file()}
        self.debug.raw_model.complete=Mock(return_value=decision('reply',text='운영 보고: 확인 필요'))
        with patch.object(self.shared,'call',side_effect=AssertionError('manager never runs a tool')):
            self.debug.run_job(job)
        self.debug.raw_model.complete.assert_called_once()
        system,user=self.debug.raw_model.complete.call_args.args[0]
        payload=json.loads(user['content'])
        self.assertIn('Use ONLY the facts',system['content'])
        for key in ('money','inventory','purchases','sales','quotes','plan','forum','customers','warnings'):
            self.assertIn(key,payload['facts'])
        self.assertIsNone(payload['facts']['money']['balance'],'unknown stays unknown, never zero')
        self.assertEqual((job['status'],job['reply']),('completed','운영 보고: 확인 필요'))
        self.assertTrue(job['warnings'],'an empty shop has findings')
        after={p.relative_to(self.root).as_posix() for p in self.root.rglob('*') if p.is_file()}
        self.assertLessEqual(after-before,{'logs/debugger.jsonl'},'only the audit log is written')

    def test_model_failure_or_tool_request_still_gives_the_fixed_format_report(self):
        from unittest.mock import Mock
        for answer in (decision('forge_tool',**self.args),'not json',RuntimeError('timeout')):
            job=self.job('report');self.debug.jobs[job['id']]=job
            self.debug.raw_model.complete=Mock(side_effect=answer) if isinstance(answer,Exception) else Mock(return_value=answer)
            self.debug.run_job(job)
            self.assertEqual(job['status'],'completed')
            self.assertTrue(job['reply'].startswith('운영 보고 · '),job['reply'][:40])
            self.assertIn('확인할 점',job['reply'])
        self.assertFalse((self.root/'tools/shop_fixture').exists(),'a requested forge is never dispatched')

    def test_chat_gets_current_facts_and_the_earlier_report(self):
        from unittest.mock import Mock
        old=self.job('report');old.update(id='old-report-00001',status='completed',reply='EARLIER_REPORT_TEXT')
        self.debug.jobs[old['id']]=old
        job=self.job('chat');job.update(id='chat-request-0002',text='매입이 왜 안 돼?');self.debug.jobs[job['id']]=job
        self.debug.raw_model.complete=Mock(return_value=decision('reply',text='계획이 비어 있습니다.'))
        self.debug.run_job(job)
        payload=json.loads(self.debug.raw_model.complete.call_args.args[0][1]['content'])
        self.assertEqual(payload['owner_message'],'매입이 왜 안 돼?')
        self.assertIn('warnings',payload['facts'])
        self.assertEqual([r['reply'] for r in payload['previous_conversation']],['EARLIER_REPORT_TEXT'])
        self.assertEqual(job['status'],'completed')
        with self.assertRaises(ValueError):self.debug.submit('x','inspect','fixture-request-9998',self.debug.conversation)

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
        body={'text':'점검해줘','mode':'report','request_id':'fixture-request-1234','conversation':self.debug.conversation}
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

    def test_reset_persists_and_preserves_audit_and_limits(self):
        from unittest.mock import Mock
        old=self.job('report');old.update(status='completed',reply='OLD_INSPECTION_CONTEXT')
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
        job=self.job('chat');job.update(id='fixture-new-0002',conversation=restored.conversation)
        restored.jobs[job['id']]=job
        restored.raw_model.complete=Mock(return_value=decision('reply',text='새 점검'))
        restored.run_job(job)
        prompt=restored.raw_model.complete.call_args.args[0]
        self.assertNotIn('OLD_INSPECTION_CONTEXT',json.dumps(prompt))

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

    def test_facts_and_fixed_report_from_recorded_files(self):
        from manager_report import facts, render
        now=100000
        (self.root/'state/shop').mkdir(parents=True);(self.root/'.local').mkdir(exist_ok=True);(self.root/'logs').mkdir(exist_ok=True)
        unit=lambda at:{'result':{'units':[{'name':'쌀 5kg','grade':'B','supplied_at':at}]},'quote_response':{'total':10000},'status':'confirmed','sku':'rice'}
        (self.root/'state/shop/purchases.json').write_text(json.dumps({'a':unit(now-3600),'b':unit(now-30*3600),
            'c':{'status':'paid_unconfirmed','sku':'eggs'}}))
        # Purchase times are market-clock; the saved observation gives the offset (none here).
        (self.root/'state/shop/evidence_raw.json').write_text(json.dumps({'restock_received_at':now,'raw':{'restock':{'now':now}}}))
        (self.root/'.local/quote-rotation.jsonl').write_text(''.join(json.dumps(r)+'\n' for r in (
            {'at':now-600,'status':'retired_unpaid','reason':'over_max_total'},
            {'at':now-900,'status':'retired_unpaid','reason':'over_max_total'},
            {'at':now-5*3600,'status':'retired_unpaid','reason':'quality_grade'})))
        (self.root/'.local/marketing.json').write_text(json.dumps({'posts':[{'at':now-1500,'status':'posted','thread':None},
            {'at':now-100,'status':'rate_limited','thread':7},{'at':now-200,'status':'rate_limited','thread':7},
            {'at':now-300,'status':'rate_limited','thread':7}],'calls':[]}))
        (self.root/'logs/react.jsonl').write_text(''.join(json.dumps(r)+'\n' for r in (
            {'role':'shop','action':'reply','ts':now-60,'args':{'text':'현재 재고가 없습니다.'}},
            {'role':'shop','action':'shop_checkout','ts':now-50},{'role':'shop','action':'reply','ts':now-9*3600,'args':{'text':'old'}})))
        view={'observed_at':now-30,'fresh':True,'balance_credits':4990000,
              'inventory':[{'name':'쌀 5kg','grade':'B','cost':10000,'available':True,'supplied_at':now-26*3600,
                            'expires_at':now+400*3600,'pricing':{'opening_price':11680,'price_floor':11300}}],
              'sales':[{'name':'휴지','price':18765,'net_profit':2800,'at':now-7200},{'name':'old','net_profit':5,'at':now-40*3600}],
              'validation_batch':{'enabled':True,'status':'acquiring','max_held_skus':10,'max_units_per_sku':2},
              'plan':{'valid':True,'at':now-1800,'next_at':now+1800,'targets':[{'name':'쌀','max_total_credits':10539,'pricing':{'expected_sale_price':12036}}]},
              'marketing':{'posts':[]},'inquiries':[{'at':now-100,'text':'세제 있나요?'}],'replies':[],
              'roles':[{'role':'shop','connected':True,'health':{'state':'ok'}}]}
        with patch('manager_report.snapshot',side_effect=AssertionError('view supplied')), \
             patch('strategy.runtime.read_evidence',return_value={'launch':{'capital_credits':5000000}}):
            data=facts(self.root,self.owner,now=now,started=now-120,view=view)
        self.assertEqual(data['money']['net_change_including_stock_at_cost'],0)
        self.assertEqual((data['purchases']['total'],data['purchases']['last_3h'],data['purchases']['last_24h']),(2,1,1))
        self.assertEqual((data['sales']['last_3h'],data['sales']['profit_last_24h']),(1,2800))
        self.assertEqual(data['quotes']['rejected_last_3h'],{'over_max_total':2})
        self.assertEqual((data['customers']['replies_last_3h'],data['customers']['checkouts_issued_last_3h'],
                          data['customers']['no_stock_replies_last_3h']),(1,1,1))
        topics=[(w['level'],w['topic']) for w in data['warnings']]
        for expected in (('critical','purchase'),('warning','forum'),('warning','stock'),('info','service')):
            self.assertIn(expected,topics)
        text=render(data)
        self.assertTrue(text.startswith('운영 보고 · '));self.assertIn('문제 있음',text.splitlines()[0])
        self.assertIn('확정되지 않은 매입 결제 1건',text);self.assertIn('26.0시간째 미판매',text)
        self.assertIn('지갑 4,990,000',text)
        # Unknown stays unknown.
        data=facts(self.root,self.owner,now=now,view=dict(view,balance_credits=None,observed_at=None,fresh=False))
        self.assertIsNone(data['money']['net_change_including_stock_at_cost'])
        self.assertIn('지갑 확인 불가',render(data));self.assertIn('마지막 저장 기록',render(data))

    def test_redaction(self):
        secret={'token':'secret','message':'https://x.invalid/?k=hide eyJabc.def.ghi Bearer hidden',
                'nested':{'private_key':'hide'}}
        rendered=json.dumps(clean(secret))
        self.assertNotIn('secret',rendered);self.assertNotIn('=hide',rendered);self.assertNotIn('eyJabc',rendered)

    def test_payment_alerts_are_plain_language_and_wait_for_reconciled_accounting(self):
        from operations_view import reservation_alerts
        rows=[{'unit_id':'u'+str(i),'state':'stalled_checkout_unverified','age_seconds':3600*(i+1)} for i in range(13)]
        context={'reservation_lifecycle':{'alerts':rows}}
        waiting=reservation_alerts(context,{'observed_at':1},2000)
        self.assertEqual(len(waiting),1);self.assertIn('회계 대조를 갱신하는 중',waiting[0])
        self.assertEqual(reservation_alerts(context,None,2000),waiting)
        shown=reservation_alerts(context,{'purchase_reconciliation':{'checked_at':1}},2000)
        self.assertEqual(shown,['결제 여부를 확인하지 못함: 13건, 가장 오래된 건 13.0시간 전. 매니저 탭에서 점검해 보세요.'])
        self.assertNotIn('unit_id',shown[0])
        self.assertEqual(reservation_alerts({'reservation_lifecycle':{'alerts':[]}},None,2000),[])

    def test_snapshot_missing_evidence_does_not_invent_zero_balance(self):
        data=snapshot(self.root,self.owner)
        self.assertFalse(data['fresh']);self.assertIsNone(data['balance_credits'])
        self.assertEqual(len(data['roles']),7);self.assertTrue(data['alerts'])


if __name__=='__main__':unittest.main()
