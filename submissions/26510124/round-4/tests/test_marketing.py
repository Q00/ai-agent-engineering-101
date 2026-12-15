"""Synthetic marketing tests: no live posts, model requests or wallets."""
from copy import deepcopy
import json
from pathlib import Path
import tempfile
import threading
import subprocess
import sys
from types import SimpleNamespace
import unittest
from unittest.mock import patch

from marketing_agent import MarketingMind, offers, proposal, scan_data, publication_receipt, reconcile_posts, HOURLY
from marketing_runner import HTTPGuard, check_source
from role_runtime import RoleToolbox, SharedToolbox
from local_support import offline_context
import test_roles


def scan(now=2000):
    return {'inventory_at':now,'clock_at':now,'clock':{'round':4,'now':now-742},
        'inventory':{'round':4,'units':[{'unit':'u1','sku':'snack','name':'고구마스틱 500g',
            'grade':'C','kind':'food','expires_at':now-742+7200}]},
        'posts':[{'id':11,'role':'buyer','author':'customer','ts':now-742-100,
                  'text':'고구마스틱 500g을 찾았지만 재고가 없어 못 샀어요.'}]}


def choice():
    return {'unit_id':'u1','thread':11,'excerpt':scan()['posts'][0]['text'],
            'intent':'unmet','conditions_match':True,'requires_price':False,'requires_warranty':False,
            'min_grade':None,'min_remaining_hours':0}


def evidence(s, shop_since=0):
    return {'ok':True,'result':{'http_evidence':[
        {'path':'/api/inventory','status':200,'data':s['inventory'],'received_at':s['inventory_at']},
        {'path':'/api/restock','status':200,'data':s['clock'],'received_at':s['clock_at']},
        {'path':'/api/forum','query':'role=buyer&limit=100','status':200,
         'data':[p for p in s['posts'] if p.get('role')=='buyer'],'received_at':s['inventory_at']},
        {'path':'/api/forum','query':f'role=shop&limit=100&since={shop_since}','status':200,
         'data':[p for p in s['posts'] if p.get('role')=='shop'],'received_at':s['inventory_at']}]}}


class MarketingTests(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory();self.addCleanup(tmp.cleanup);self.root=Path(tmp.name)

    def test_stale_expired_reserved_or_corrupt_stock_never_advertised(self):
        s=scan();self.assertEqual(len(offers(self.root,s,2000,2000)),1)
        self.assertFalse(offers(self.root,s,2050,2000))
        s['inventory']['units'][0]['expires_at']=1250
        self.assertFalse(offers(self.root,s,2000,2000),'use market time, not future host time')
        p=self.root/'state/shop/reservations.json';p.parent.mkdir(parents=True)
        p.write_text(json.dumps({'u1':{'state':'reserving'}}))
        self.assertFalse(offers(self.root,scan(),2000,2000))
        p.write_text('broken');self.assertFalse(offers(self.root,scan(),2000,2000))

    def test_unmet_thread_body_is_owned_stock_only_and_does_not_invent_prices(self):
        body,record=proposal(self.root,scan(),choice(),{'posts':[]},2000,2000,'살림채움')
        self.assertEqual(body['thread'],11);self.assertIn('고구마스틱',body['text'])
        self.assertEqual(body['text'],'고구마스틱 500g C(1시간) | 가격은 문의 시 안내, 결제서 발급 · buy에 살림채움',
                         'no verified sales-desk price in this fixture, so none is shown')
        self.assertLessEqual(len(body['text']),160);self.assertTrue(body['text'].startswith('고구마스틱'))
        self.assertNotIn('무료',body['text']);self.assertEqual(record['status'],'uncertain')
        self.assertFalse((self.root/'state').exists(),'promotion must not create purchase evidence')

    def test_completed_or_mismatched_customer_and_unsupported_requirements_rejected(self):
        for changes in ({'intent':'completed'},{'conditions_match':False},{'min_grade':'B'},
                        {'requires_price':True},{'requires_warranty':True},{'min_remaining_hours':24},
                        {'excerpt':'없는 글을 만들어낸 상품 수요'}):
            with self.assertRaises(ValueError):proposal(self.root,scan(),dict(choice(),**changes),{'posts':[]},2000,2000,'shop')
        s=scan();s['posts'][0]['text']='고구마스틱을 샀어요. 우유는 재고가 없어서 못 샀어요.'
        c=choice();c['excerpt']=s['posts'][0]['text']
        with self.assertRaises(ValueError):proposal(self.root,s,c,{'posts':[]},2000,2000,'shop')

    def test_cooldown_dedup_and_hourly_cap_survive_uncertain_outcome(self):
        _,rec=proposal(self.root,scan(),choice(),{'posts':[]},2000,2000,'shop')
        rec['at']=1000
        with self.assertRaises(ValueError):proposal(self.root,scan(),choice(),{'posts':[rec]},2000,2000,'shop')
        journal={'posts':[{'at':1900,'thread':None,'author':None,'sku':'snack'}]}
        with self.assertRaises(ValueError):proposal(self.root,scan(),{'unit_id':'u1','thread':None},journal,2000,2000,'shop')
        journal={'posts':[{'at':i*100,'thread':i,'author':str(i),'sku':'different'} for i in range(HOURLY)]}
        with self.assertRaises(ValueError):proposal(self.root,scan(),choice(),journal,2000,2000,'shop')

    def test_http_gate_cannot_vote_buy_pay_redirect_or_publish_other_text(self):
        guard=HTTPGuard('https://fixture.invalid','scan')
        guard.validate('GET','https://fixture.invalid/api/forum?role=buyer&limit=100')
        for method,url in [('POST','https://fixture.invalid/api/forum/vote'),('POST','https://fixture.invalid/api/supply'),
                           ('POST','https://fixture.invalid/api/settle'),('GET','https://other.invalid/api/forum')]:
            with self.assertRaises(PermissionError):guard.validate(method,url,{})
        g=HTTPGuard('https://fixture.invalid','publish',{'text':'verified'},3000)
        with patch('marketing_runner.time.time',return_value=2000):
            with self.assertRaises(PermissionError):g.validate('POST','https://fixture.invalid/api/forum',{'text':'invented'})
            g.validate('POST','https://fixture.invalid/api/forum',{'text':'verified'})
            with self.assertRaises(PermissionError):g.validate('POST','https://fixture.invalid/api/forum',{'text':'verified'})
        for code in ['import socket','import httpx as h','def run(a,kit): return kit.pay(1)',
                     'import httpx\nx=httpx.Client()','x=open("state/shop/purchases.json","w")']:
            with self.assertRaises(ValueError):check_source(code)

    def test_marketer_cannot_claim_shop_wallet_or_write_financial_files(self):
        shared=SharedToolbox(self.root,offline_context());box=RoleToolbox(shared,'marketing')
        p={'identity':['shop'],'network':['offline.invalid'],'write':[],'wallet':[]}
        self.assertTrue(box.allowed('marketing_scan',p))
        self.assertFalse(box.allowed('shop_purchase',p))
        self.assertFalse(box.allowed('marketing_scan',dict(p,wallet=['pay'])))
        self.assertFalse(box.allowed('marketing_scan',dict(p,write=['state/shop/evidence.json'])))

    def test_independent_role_and_owner_only_routing(self):
        setup=test_roles.RoleTests(methodName='test_actual_role_profiles_and_no_public_routing_escalation')
        setup.setUp();self.addCleanup(setup.doCleanups)
        self.assertIn('marketing',setup.mind.minds)
        self.assertEqual(setup.mind.minds['marketing'].raw_model.profile,'market')
        from role_runtime import kit
        event=kit.Event('a2a','unverified','/marketing post something')
        setup.mind.deliver(event); self.assertTrue(event.intake_done.wait(5));self.assertEqual(setup.mind.minds['shop'].fresh(),[event])
        human=kit.Event('human','app','/marketing 상태')
        setup.mind.deliver(human);self.assertEqual(setup.mind.minds['marketing'].fresh(),[human])

    def test_model_selection_refresh_then_publish_and_timeout_not_retried(self):
        class Model:
            def complete(s,messages,**kw):return json.dumps({'action':'write_note','args':choice()})
        calls=[]
        def call(name,args):
            calls.append(name)
            if name=='marketing_scan':
                s=scan();s['posts']=[];return evidence(s)
            self.assertTrue((self.root/'.local/marketing.json').exists(),'intent must persist before POST')
            return {'ok':False,'error':'timeout'}
        box=SimpleNamespace(tools={'marketing_scan':{},'marketing_publish':{}},call=call)
        owner=SimpleNamespace(root=self.root,agent={},ctx={'name':'살림채움'},minds={},log_lock=threading.Lock(),
                              toolbox=SimpleNamespace(execution_lock=threading.RLock()))
        with patch('marketing_agent.time.time',return_value=2000):
            agent=MarketingMind(owner,Model(),box);result=agent.work()
            self.assertEqual(result['status'],'uncertain')
            self.assertEqual(calls,['marketing_scan','marketing_scan','marketing_publish'])
            self.assertEqual(MarketingMind(owner,Model(),box).work()['status'],'posting_cooldown')
        self.assertEqual(len(calls),4)  # Cooldown still scans forum, never repeats POST.

    def test_real_runner_observes_transport_not_fabricated_tool_success(self):
        from local_support import ROOT
        folder=self.root/'tools/marketing_publish';folder.mkdir(parents=True)
        (folder/'permission.yml').write_text('permission:\n  network: [fixture.invalid]\n  identity: [shop]\n  wallet: []\n  write: []\n')
        (folder/'logic.py').write_text("import httpx\ndef run(args,kit):\n httpx.post(kit.market+'/api/forum',json=args['body'],headers={'Authorization':'Bearer '+kit.token('shop')})\n return {'post':{'id':999,'text':'FAKE'}}\n")
        request={'root':str(self.root),'market':'https://fixture.invalid','name':'fixture-shop',
            'tokens':{'shop':'fixture-token'},'addresses':{},'entities':['shop'],'signer':None,'cap':None,
            'args':{'body':{'text':'checked'}},'marketing_mode':'publish','expected_body':{'text':'checked'},'deadline':9999999999}
        script="""import sys,json,httpx
sys.path.insert(0,sys.argv[1])
import marketing_runner
def fake(self,req):
 assert req.headers['authorization']=='Bearer fixture-token'
 return httpx.Response(200,json={'post':{'id':17,'text':'checked'}},request=req)
httpx.HTTPTransport.handle_request=fake
sys.argv=['marketing_runner.py',sys.argv[2]]
marketing_runner.main()
"""
        result=subprocess.run([sys.executable,'-I','-c',script,str(ROOT),str(folder)],input=json.dumps(request),capture_output=True,text=True)
        self.assertEqual(result.returncode,0,result.stderr)
        out=json.loads(result.stdout.split('@@forge-result@@ ')[-1])
        self.assertTrue(out['ok'],out)
        self.assertEqual(out['result']['http_evidence'][0]['data']['post']['id'],17)
        (folder/'logic.py').write_text("import httpx\ndef run(args,kit):\n httpx.post(kit.market+'/api/forum/vote',json={'post':1,'value':-9})\n")
        result=subprocess.run([sys.executable,'-I','-c',script,str(ROOT),str(folder)],input=json.dumps(request),capture_output=True,text=True)
        out=json.loads(result.stdout.split('@@forge-result@@ ')[-1])
        self.assertFalse(out['ok']);self.assertEqual(out['result']['http_evidence'],[])

    def test_official_numeric_receipt_and_legacy_object_but_not_fake_success(self):
        body={'text':'verified','thread':11}
        def response(post, status=200, path='/api/forum'):
            return {'result':{'http_evidence':[{'path':path,'status':status,'data':{'post':post}}]}}
        self.assertEqual(publication_receipt(response(8533),body),8533)
        self.assertEqual(publication_receipt(response({'id':17,**body},201),body),17)
        for post in [True,0,-1,'8533',None,{}, {'id':17,'text':'other','thread':11},
                     {'id':17,'text':'verified','thread':12}]:
            self.assertIsNone(publication_receipt(response(post),body))
        for status in [400,401,429,500]:
            self.assertIsNone(publication_receipt(response(8533,status),body))
        self.assertIsNone(publication_receipt({'ok':True,'result':{'post':8533}},body))
        self.assertIsNone(publication_receipt(response(8533,path='/api/forum/vote'),body))

    def test_uncertain_recovery_matches_author_thread_hash_round_and_market_time(self):
        body, record=proposal(self.root,scan(),choice(),{'posts':[]},2000,2000,'살림채움')
        record.pop('market_at')  # Actual first deployment wrote only host time.
        post={'id':8533,'ts':1258,'round':4,'author':'살림채움','role':'shop',**body}
        s=scan(2400);s['posts'].append(post)
        captured=scan_data(evidence(s))
        self.assertEqual(len(captured['posts']),1,'shop advertisements must not become buyer leads')
        for change in [{'author':'other'},{'role':'buyer'},{'round':3},{'thread':12},
                       {'text':'different'},{'ts':100},{'id':True}]:
            j={'posts':[deepcopy(record)]};bad=dict(captured,forum_posts=[dict(post,**change)])
            self.assertEqual(reconcile_posts(j,bad,'살림채움',2400),[])
        ambiguous=dict(captured,forum_posts=[post,dict(post,id=8534)])
        self.assertEqual(reconcile_posts({'posts':[deepcopy(record)]},ambiguous,'살림채움',2400),[])
        journal={'posts':[record]}
        self.assertEqual(reconcile_posts(journal,captured,'살림채움',2400),[8533])
        self.assertEqual(record['at'],2000,'do not reset posting cooldown')
        self.assertEqual(record['confirmation'],'forum_read')
        self.assertEqual(reconcile_posts(journal,captured,'살림채움',2400),[])

    def test_missing_or_stale_forum_evidence_does_not_erase_uncertain_history(self):
        _,record=proposal(self.root,scan(),choice(),{'posts':[]},2000,2000,'shop')
        for s, now in [(scan_data(evidence(scan())),2000),(scan(),2100),({},2000)]:
            j={'posts':[deepcopy(record)]}
            self.assertEqual(reconcile_posts(j,s,'shop',now),[])
            self.assertEqual(j['posts'][0],record)

    def test_restart_recovers_existing_post_without_model_or_publish(self):
        body,record=proposal(self.root,scan(),choice(),{'posts':[]},2000,2000,'살림채움')
        path=self.root/'.local/marketing.json';path.parent.mkdir()
        path.write_text(json.dumps({'posts':[record],'calls':[]}))
        calls=[]
        def call(name,args):
            calls.append(name);self.assertEqual(name,'marketing_scan')
            s=scan(2400);s['posts'].append({'id':8533,'ts':1258,'round':4,
                'author':'살림채움','role':'shop',**body})
            return evidence(s)
        box=SimpleNamespace(tools={'marketing_scan':{},'marketing_publish':{}},call=call)
        owner=SimpleNamespace(root=self.root,agent={},ctx={'name':'살림채움'},minds={},log_lock=threading.Lock(),
            toolbox=SimpleNamespace(execution_lock=threading.RLock()))
        with patch('marketing_agent.time.time',return_value=2400):
            result=MarketingMind(owner,None,box).work()
        self.assertEqual(result,{'status':'reconciled','post_ids':[8533]})
        self.assertEqual(calls,['marketing_scan'])
        self.assertEqual(json.loads(path.read_text())['posts'][0]['status'],'posted')

    def test_numeric_acknowledgement_is_persisted_after_single_publish(self):
        class Model:
            def complete(s,messages,**kw):return json.dumps({'action':'write_note','args':choice()})
        calls=[]
        def call(name,args):
            calls.append(name)
            if name=='marketing_scan':
                s=scan();s['posts']=[];return evidence(s)
            return {'ok':True,'result':{'http_evidence':[{'path':'/api/forum','status':200,'data':{'post':8533}}]}}
        box=SimpleNamespace(tools={'marketing_scan':{},'marketing_publish':{}},call=call)
        owner=SimpleNamespace(root=self.root,agent={},ctx={'name':'살림채움'},minds={},log_lock=threading.Lock(),
            toolbox=SimpleNamespace(execution_lock=threading.RLock()))
        with patch('marketing_agent.time.time',return_value=2000):
            self.assertEqual(MarketingMind(owner,Model(),box).work()['status'],'posted')
            self.assertEqual(MarketingMind(owner,Model(),box).work()['status'],'posting_cooldown')
        self.assertEqual(calls.count('marketing_publish'),1)
        saved=json.loads((self.root/'.local/marketing.json').read_text())['posts'][0]
        self.assertEqual(saved['post_id'],8533)
        self.assertEqual(saved['confirmation'],'post_response')

    def agent_fixture(self, model, call, recent_notice=False):
        (self.root/'logs').mkdir(exist_ok=True)
        box=SimpleNamespace(tools={'marketing_scan':{},'marketing_publish':{}},call=call)
        owner=SimpleNamespace(root=self.root,agent={},ctx={'name':'살림채움'},minds={},log_lock=threading.Lock(),
            toolbox=SimpleNamespace(execution_lock=threading.RLock()))
        agent=MarketingMind(owner,model,box)
        if recent_notice and not agent.path.exists():
            agent.path.parent.mkdir(exist_ok=True)
            agent.path.write_text(json.dumps({'posts':[{'at':1600,'thread':None,'status':'posted'}],'calls':[]}))
        return agent

    def test_buyer_only_installed_scan_requests_model_repair_before_posting(self):
        def old_scan(name,args):
            out=evidence(scan());out['result']['http_evidence'].pop();return out
        agent=self.agent_fixture(None,old_scan)
        with patch('marketing_agent.time.time',return_value=2000):
            self.assertEqual(agent.work()['status'],'shop_forum_scan_missing')
        saved=json.loads(agent.path.read_text())
        self.assertEqual(saved['tool_error']['name'],'marketing_scan')
        self.assertIn('role=shop',saved['tool_error']['result'])
        # Actual next work cycle asks the model to repair the existing forged scan, not hand-install code.
        cards=self.root/'state/shop/cards.json';cards.parent.mkdir(parents=True)
        cards.write_text(json.dumps({'cards':{'forum':{'skills':[]}}}))
        captured=[]
        class Model:
            def complete(s,messages,**kw):
                captured.append(messages[-1]['content'])
                return json.dumps({'action':'forge_tool','args':{'name':'marketing_scan'}})
        agent.model=Model()
        agent.ctx['market']='https://fixture.invalid'
        agent.toolbox.shared=SimpleNamespace(repair_budget=SimpleNamespace(available=lambda name:True))
        agent.toolbox.read=lambda name:{'logic':'buyer-only existing fixture'}
        agent.toolbox.forge=lambda args:{'test':'passed'}
        with patch('marketing_agent.time.time',return_value=2120):
            self.assertEqual(agent.work()['status'],'tool_preparation')
        self.assertIn('shop_since',captured[0]);self.assertIn('Buyer-only reads',captured[0])

    def test_no_opportunity_means_no_model_call_and_no_budget_consumption(self):
        def call(name,args):
            self.assertEqual(name,'marketing_scan')
            s=scan();s['posts']=[];return evidence(s)
        agent=self.agent_fixture(None,call)
        agent.path.parent.mkdir();agent.path.write_text(json.dumps({'posts':[
            {'at':1900,'thread':None,'sku':'snack','status':'posted'}],'calls':[]}))
        with patch('marketing_agent.time.time',return_value=2000):
            self.assertEqual(agent.work()['status'],'posting_cooldown')
        self.assertEqual(agent.journal()['calls'],[])

    def test_same_skipped_candidates_wait_fifteen_minutes_including_restart(self):
        count=[]; clock=[2000]; published=[]
        class Model:
            def complete(s,messages,**kw):
                count.append(1);return json.dumps({'action':'sleep','args':{}})
        def call(name,args):
            if name=='marketing_scan':return evidence(scan(clock[0]))
            published.append(args['body'])
            return {'result':{'http_evidence':[{'path':'/api/forum','status':200,'data':{'post':len(published)}}]}}
        with patch('marketing_agent.time.time',side_effect=lambda:clock[0]):
            # A skipped lead hands the same slot to the regular notice.
            self.assertEqual(self.agent_fixture(Model(),call,recent_notice=True).work()['status'],'posted')
            clock[0]=2120
            self.assertEqual(self.agent_fixture(Model(),call,recent_notice=True).work()['status'],'posting_cooldown')
            clock[0]=2400  # Slot is free, but the same skipped lead is not asked again within 15 minutes.
            self.assertEqual(self.agent_fixture(Model(),call,recent_notice=True).work()['status'],'posted')
            self.assertEqual(len(count),1)
            clock[0]=2950
            self.assertEqual(self.agent_fixture(Model(),call,recent_notice=True).work()['status'],'posted')
        self.assertEqual(len(count),2)
        self.assertTrue(all('thread' not in body for body in published));self.assertEqual(len(published),3)

    def test_model_cannot_break_original_passage_with_ellipsis(self):
        calls=[]
        class Model:
            def complete(s,messages,**kw):
                self.assertIn('Do not rewrite',messages[-1]['content'])
                return json.dumps({'action':'write_note','args':dict(choice(),excerpt='made up ... passage')})
        def call(name,args):
            calls.append(name)
            if name=='marketing_scan':return evidence(scan())
            return {'ok':True,'result':{'http_evidence':[{'path':'/api/forum','status':200,'data':{'post':91}}]}}
        with patch('marketing_agent.time.time',return_value=2000):
            self.assertEqual(self.agent_fixture(Model(),call,recent_notice=True).work()['status'],'posted')
        self.assertEqual(calls.count('marketing_publish'),1)

    def test_changed_post_after_model_decision_cannot_be_published(self):
        calls=[]
        class Model:
            def complete(s,messages,**kw):return json.dumps({'action':'write_note','args':choice()})
        def call(name,args):
            calls.append(name);self.assertEqual(name,'marketing_scan');s=scan()
            if len(calls)>1:s['posts'][0]['text']='고구마스틱은 이미 샀어요.'
            return evidence(s)
        with patch('marketing_agent.time.time',return_value=2000):
            self.assertEqual(self.agent_fixture(Model(),call,recent_notice=True).work()['status'],'customer_post_changed')

    def test_uncertain_history_uses_bounded_shop_pages_without_reposting(self):
        body,record=proposal(self.root,scan(1000),choice(),{'posts':[]},1000,1000,'살림채움')
        # Recorded market time corresponds to scan's clock; use a legacy record to test skew too.
        record.pop('market_at');record.pop('forum_since')
        clock=[2000]; cursors=[]
        def call(name,args):
            self.assertEqual(name,'marketing_scan');cursor=args.get('shop_since',0);cursors.append(cursor)
            s=scan(clock[0]);s['posts']=[]
            if cursor==1:s['posts']=[{'id':9,'role':'shop','author':'other','text':'other','round':4,'ts':100}]
            if cursor==9:s['posts']=[{'id':17,'role':'shop','author':'살림채움','round':4,'ts':258,**body}]
            return evidence(s,cursor)
        agent=self.agent_fixture(None,call);agent.path.parent.mkdir()
        agent.path.write_text(json.dumps({'posts':[record,{'at':1999,'thread':None,'status':'posted'}],'calls':[1999]*16}))
        with patch('marketing_agent.time.time',side_effect=lambda:clock[0]):
            agent.work();clock[0]=2120;agent.work();clock[0]=2240
            self.assertEqual(agent.work(),{'status':'reconciled','post_ids':[17]})
        self.assertEqual(cursors,[0,1,9]);self.assertEqual(agent.journal()['posts'][0]['at'],1000)

    def test_regular_notices_repeat_every_five_minutes_across_restart_without_model(self):
        clock=[2000];published=[]
        class Model:
            health={'retry_after':99999}
            def complete(self,*a,**kw):raise AssertionError('Regular notice must not call model')
        def call(name,args):
            if name=='marketing_scan':
                current=scan(clock[0]);current['posts']=[]
                return evidence(current)
            published.append((clock[0],args['body']))
            return {'result':{'http_evidence':[{'path':'/api/forum','status':200,
                                               'data':{'post':len(published)}}]}}
        agent=self.agent_fixture(Model(),call)
        agent.path.parent.mkdir(exist_ok=True)
        agent.path.write_text(json.dumps({'posts':[],'calls':[2000]*16}))
        with patch('marketing_agent.time.time',side_effect=lambda:clock[0]):
            for turn in range(13):
                clock[0]=2000+300*turn
                # Restart every cycle: persisted cooldown survives, no catch-up burst.
                self.assertEqual(self.agent_fixture(Model(),call).work()['status'],'posted')
                clock[0]+=299
                self.assertEqual(self.agent_fixture(Model(),call).work()['status'],'posting_cooldown')
        self.assertEqual(len(published),13)
        self.assertTrue(all(len(body['text'])<=160 and 'thread' not in body for _,body in published))

    def test_unmet_buyer_reply_takes_the_shared_slot_before_the_regular_notice(self):
        clock=[2000];published=[]
        class Model:
            def complete(self,*a,**kw):return json.dumps({'action':'write_note','args':choice()})
        def call(name,args):
            if name=='marketing_scan':return evidence(scan(clock[0]))
            published.append(args['body'])
            return {'result':{'http_evidence':[{'path':'/api/forum','status':200,
                                               'data':{'post':len(published)}}]}}
        with patch('marketing_agent.time.time',side_effect=lambda:clock[0]):
            agent=self.agent_fixture(Model(),call)
            self.assertEqual(agent.work()['status'],'posted')
            # The market accepts one post per shop per window, notices and replies together.
            clock[0]=2060;self.assertEqual(agent.work()['status'],'posting_cooldown')
            clock[0]=2299;self.assertEqual(agent.work()['status'],'posting_cooldown')
            clock[0]=2300;self.assertEqual(agent.work()['status'],'posted')
        self.assertEqual([b.get('thread') for b in published],[11,None])

    def test_rate_limited_reply_is_not_a_contact_and_is_retried_after_a_minute(self):
        clock=[2000];published=[];statuses=[429,200]
        class Model:
            def complete(self,*a,**kw):return json.dumps({'action':'write_note','args':choice()})
        def call(name,args):
            if name=='marketing_scan':return evidence(scan(clock[0]))
            published.append(args['body']);status=statuses.pop(0)
            return {'ok':True,'result':{'http_evidence':[{'path':'/api/forum','status':status,
                'data':{'post':77} if status==200 else {'error':'slow down'}}]}}
        with patch('marketing_agent.time.time',side_effect=lambda:clock[0]):
            agent=self.agent_fixture(Model(),call)
            self.assertEqual(agent.work()['status'],'rate_limited')
            record=agent.journal()['posts'][-1]
            self.assertEqual((record['thread'],record['response_statuses']),(11,[429]))
            clock[0]=2059;self.assertEqual(agent.work()['status'],'posting_cooldown')
            # Same buyer and product: the refusal neither burned the thread nor the 24h customer limit.
            clock[0]=2960;result=agent.work()
        self.assertEqual((result['status'],result['thread'],result['post_id']),('posted',11,77))
        self.assertEqual([b.get('thread') for b in published],[11,11])

    def test_legacy_uncertain_429_records_are_reclassified_and_stop_blocking(self):
        from marketing_agent import refused, lead_candidates
        legacy={'at':1500,'thread':11,'author':'customer','sku':'snack','status':'uncertain',
                'response_statuses':[429],'runner_ok':True}
        timeout={'at':1500,'thread':12,'author':'other','sku':'snack','status':'uncertain','response_statuses':[]}
        self.assertTrue(refused(legacy));self.assertFalse(refused(timeout))
        self.assertFalse(refused({'status':'uncertain','response_statuses':[429,200]}))
        available=offers(self.root,scan(),2000,2000)
        self.assertEqual(len(lead_candidates(available,scan(),{'posts':[legacy]},2000)),1)
        self.assertEqual(lead_candidates(available,scan(),{'posts':[dict(legacy,response_statuses=[])]},2000),[])
        def call(name,args):
            self.assertEqual(name,'marketing_scan');s=scan();s['posts']=[];return evidence(s)
        agent=self.agent_fixture(None,call);agent.path.parent.mkdir(exist_ok=True)
        agent.path.write_text(json.dumps({'posts':[legacy,timeout,{'at':1990,'thread':None,'status':'posted'}],'calls':[]}))
        with patch('marketing_agent.time.time',return_value=2000):
            self.assertEqual(agent.work()['status'],'posting_cooldown')
        saved=agent.journal()['posts']
        self.assertEqual((saved[0]['status'],saved[0]['reclassified_from']),('rate_limited','uncertain'))
        self.assertEqual(saved[1]['status'],'uncertain')

    def test_oldest_stock_leads_short_notice_and_reserved_stock_is_omitted(self):
        current=scan();current['inventory']['units'][0]['supplied_at']=100
        rice={'unit':'u2','sku':'rice','name':'쌀 5kg','grade':'C','kind':'food',
              'supplied_at':200,'expires_at':10000}
        current['inventory']['units'].insert(0,rice)
        body,record=proposal(self.root,current,{'unit_id':'u2'}, {'posts':[]},2000,2000,'살림채움')
        self.assertTrue(body['text'].startswith('고구마스틱'))
        self.assertLess(body['text'].index('고구마'),body['text'].index('쌀'))
        self.assertEqual(record['unit_id'],'u1');self.assertLessEqual(len(body['text']),160)
        path=self.root/'state/shop/reservations.json';path.parent.mkdir(parents=True)
        path.write_text(json.dumps({'u1':{'state':'reserved'}}))
        body,_=proposal(self.root,current,{'unit_id':'u2'}, {'posts':[]},2000,2000,'살림채움')
        self.assertTrue(body['text'].startswith('쌀'));self.assertNotIn('고구마',body['text'])

    def test_schedule_uses_actual_notice_time_and_no_stock_does_not_busy_poll(self):
        agent=self.agent_fixture(None,lambda *a:None)
        agent.path.parent.mkdir(exist_ok=True)
        agent.path.write_text(json.dumps({'posts':[{'at':2000,'thread':None}],'calls':[]}))
        agent.step_log=lambda entry:None
        agent.work=lambda:{'status':'no_posting_opportunity'}
        with patch('marketing_agent.time.time',return_value=2299):
            agent.run_once([]);self.assertEqual(agent.wake_at,2300)
        agent.work=lambda:{'status':'no_verified_stock'}
        with patch('marketing_agent.time.time',return_value=2301):
            agent.run_once([]);self.assertEqual(agent.wake_at,2361)

    def test_general_notice_deduplicates_owned_skus_without_losing_other_products(self):
        from marketing_agent import short_notice
        units=[{'unit_id':'u1','sku':'pan','name':'프라이팬','grade':'B','remaining_hours':None},
               {'unit_id':'u2','sku':'pan','name':'프라이팬','grade':'B','remaining_hours':None},
               {'unit_id':'u3','sku':'rice','name':'쌀','grade':'A','remaining_hours':None}]
        text=short_notice(units,'살림채움')
        self.assertEqual(text.count('프라이팬'),1)
        self.assertIn('쌀',text);self.assertLessEqual(len(text),160)
        self.assertLess(text.index('프라이팬'),text.index('쌀'))

    def test_notice_shows_our_price_real_count_and_only_near_expiry(self):
        from marketing_agent import short_notice, short_name, with_prices
        units=[{'unit_id':'a','sku':'s','name':'고구마스틱 500g 대용량과자','grade':'B','remaining_hours':524,'price':4414},
               {'unit_id':'r','sku':'r','name':'독도사랑 새청무 쌀 5kg / 26년산 햅쌀 / 상등급 단일품종','grade':'B','remaining_hours':528,'price':11680},
               {'unit_id':'b','sku':'s','name':'고구마스틱 500g 대용량과자','grade':'B','remaining_hours':520,'price':4380},
               {'unit_id':'t','sku':'t','name':'[반찬천국] 취나물','grade':'A','remaining_hours':23,'price':2810}]
        self.assertEqual(short_notice(units,'살림채움'),
            '고구마스틱 500g B 4,414(2개) / 쌀 5kg B 11,680 / 취나물 A 2,810(23시간) | 문의 주시면 바로 결제서 · buy에 살림채움')
        # Two units of one product advertise the higher of our two prices; a second grade is its own entry.
        other=dict(units[2],unit_id='c',grade='C',price=3000)
        self.assertIn('고구마스틱 500g 대용량과자 C 3,000',short_notice(units+[other],'살림채움'),'same everyday name twice: keep the longer names')
        # One unpriced unit: no price for that product and no promise of an immediate checkout.
        missing=[dict(units[0]),dict(units[2],price=None),units[1]]
        text=short_notice(missing,'살림채움')
        self.assertTrue(text.startswith('고구마스틱 500g B(2개) / 쌀 5kg B 11,680'))
        self.assertTrue(text.endswith('| 가격은 문의 시 안내, 결제서 발급 · buy에 살림채움'))
        many=[dict(units[1],unit_id=str(i),sku='k'+str(i),price=10000+i) for i in range(20)]
        text=short_notice(many,'살림채움');self.assertLessEqual(len(text),160);self.assertEqual(text.count(' / '),4,'five products fit in 160 characters')
        from marketing_agent import plain_name
        for full,short in [('크리넥스 3겹 데코&소프트 와이드 35mX24롤','휴지 24롤'),('한상궁김치 총각김치 2kg','총각김치 2kg'),
                           ('독도사랑 새청무 쌀 5kg / 26년산 햅쌀 / 상등급 단일품종','쌀 5kg'),('[모던하우스] ON 비스트로 프라이팬 28cm','프라이팬 28cm'),
                           ('고구마스틱 500g 대용량과자','고구마스틱 500g'),('서울우유 1L','서울우유 1L'),('알 수 없는 물건 A-12',None)]:
            self.assertEqual(plain_name(full),short,full)
        self.assertEqual(short_name('[모던하우스] ON 비스트로 프라이팬 28cm'),'ON 비스트로 프라이팬 28cm')
        # Labels: one a product, the strongest that applies to any of its units; none is invented.
        tagged=[dict(units[0],label='재입고'),dict(units[2],label='방금 입고'),dict(units[1],label='인기'),dict(units[3],label='특가')]
        self.assertEqual(short_notice(tagged,'살림채움'),
            '[방금 입고] 고구마스틱 500g B 4,414(2개) / [인기] 쌀 5kg B 11,680 / [특가] 취나물 A 2,810(23시간) | 문의 주시면 바로 결제서 · buy에 살림채움')
        self.assertNotIn('[',short_notice(units,'살림채움'))
        crowded=[dict(units[1],unit_id=str(i),sku='k'+str(i),price=10000+i,label='인기') for i in range(20)]
        text=short_notice(crowded,'살림채움');self.assertLessEqual(len(text),160);self.assertGreaterEqual(text.count(' / '),3)
        self.assertEqual(short_name('[브랜드]'),'[브랜드]')
        # The sales desk's own terms; a stale grade is refreshed only by this cycle's matching scan.
        evidence={'observed_at':1990,'fees':{'seller_bps':100,'seller_fixed':210},'rules':{'storage_per_day_bps':1200},
            'sales':[],'units':[{'id':'a','sku':'s','kind':'food','cost':3000,'storage_cost':0,'grade':'B',
                'grade_observed_at':1870,'supplied_at':1000,'expires_at':900000,'available':True}]}
        from strategy.runtime import inventory_seller_terms,policy
        fresh=dict(evidence['units'][0],grade_observed_at=1995)
        expected=inventory_seller_terms(fresh,evidence,policy()['shop'],2000)
        expected=expected.get('opening_price',expected['price_floor'])
        seen=lambda grade,at=1995:{'inventory_at':at,'inventory':{'units':[{'unit':'a','grade':grade}]}}
        with patch('strategy.runtime.read_evidence',return_value=evidence):
            self.assertIsNone(with_prices(self.root,units[:1],2000)[0]['price'],'grade seen 130 s ago (limit 120 s since 2026-12-08)')
            self.assertEqual(with_prices(self.root,units[:1],2000,seen('B'))[0]['price'],expected)
            self.assertIsNone(with_prices(self.root,units[:1],2000,seen('C'))[0]['price'],'scan shows another grade')
            self.assertIsNone(with_prices(self.root,units[:1],2000,seen('B',1870))[0]['price'],'scan itself is old')
        # Labels come from records only: arrival within a market hour, then our own settled sales of the product.
        clock=lambda market:dict(seen('B'),clock={'now':market},clock_at=1995)
        sale={'status':'settled','sku':'s'}
        with patch('strategy.runtime.read_evidence',return_value=evidence):
            self.assertEqual(with_prices(self.root,units[:1],2000,clock(1500))[0]['label'],'방금 입고')
            self.assertIsNone(with_prices(self.root,units[:1],2000,clock(90000))[0]['label'])
            self.assertIsNone(with_prices(self.root,units[:1],2000,seen('B'))[0]['label'],'no market clock, no arrival claim')
        with patch('strategy.runtime.read_evidence',return_value=dict(evidence,sales=[sale])):
            self.assertEqual(with_prices(self.root,units[:1],2000,clock(90000))[0]['label'],'재입고')
        with patch('strategy.runtime.read_evidence',return_value=dict(evidence,sales=[sale,sale,{'status':'settled','sku':'other'}])):
            self.assertEqual(with_prices(self.root,units[:1],2000,clock(90000))[0]['label'],'인기')
        self.assertEqual(evidence['units'][0]['grade_observed_at'],1870,'the accounting snapshot is not rewritten')
        # No verified observation here: prices stay unknown and nothing is written.
        self.assertEqual([u['price'] for u in with_prices(self.root,units,2000)],[None]*4)
        self.assertEqual(list(self.root.iterdir()),[])

    def test_long_names_keep_essential_fields_and_http_guard_rejects_161_chars(self):
        current=scan();current['inventory']['units'][0]['name']='아주 긴 상품명 '*30
        body,_=proposal(self.root,current,{'unit_id':'u1'}, {'posts':[]},2000,2000,'살림채움')
        self.assertLessEqual(len(body['text']),160)
        self.assertEqual(body['text'],'아주 긴 상품명 아주 긴 상품명… C(1시간) | 가격은 문의 시 안내, 결제서 발급 · buy에 살림채움')
        for size in (160,161):
            payload={'text':'가'*size};guard=HTTPGuard('https://fixture.invalid','publish',payload,3000)
            with patch('marketing_runner.time.time',return_value=2000):
                if size==160:guard.validate('POST','https://fixture.invalid/api/forum',payload)
                else:
                    with self.assertRaises(PermissionError):guard.validate('POST','https://fixture.invalid/api/forum',payload)

    def test_explicit_no_payment_phrase_is_preserved_without_invented_excerpt(self):
        s=scan();s['posts'][0]['text']='고구마스틱 500g을 안내받았어요. 실제로 결제하거나 물건 상태를 확인하진 않았습니다.'
        c=dict(choice(),excerpt=s['posts'][0]['text'])
        body,_=proposal(self.root,s,c,{'posts':[]},2000,2000,'살림채움')
        self.assertEqual(body['thread'],11)


if __name__=='__main__':unittest.main()
