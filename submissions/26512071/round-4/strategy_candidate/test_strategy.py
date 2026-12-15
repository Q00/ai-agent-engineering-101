"""Human-authored synthetic oracle tests, never market evidence."""
import copy
import importlib.util
import json
from pathlib import Path
import unittest

HERE = Path(__file__).resolve().parent


def api():
    spec = importlib.util.spec_from_file_location('candidate_memory', HERE/'memory.py')
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def event(ref='fixture:intent', status='PAYMENT_PENDING', **kw):
    row = dict(source_ref=ref, status=status, event_time=10, observed_time=11,
               shop='fixture:own', order='fixture:order', unit='fixture:unit',
               sku='fast', checkout_hash='fixture:checkout', role='seller',
               amount=1000, currency='credits', conditions={'grade':'A','certificate':'none','warranty':0,'life':100},
               binding_ref=None, settlement_ref=None, reserved_total=0, genuinely_inflight=False)
    row.update(kw)
    return row


def paid(ref='fixture:paid', **kw):
    return event(ref, 'SETTLED', binding_ref='fixture:intent', settlement_ref='fixture:settlement',
                 event_time=20, observed_time=21, **kw)


class MemoryTests(unittest.TestCase):
    def test_exact_settlement_dedupe_and_restart(self):
        self.assertTrue((HERE/'memory.py').exists(), 'missing executable evidence memory')
        m = api()
        rows = m.ingest([], [event(), paid()])
        rows = m.ingest(json.loads(json.dumps(rows)), [event(), paid(), paid('fixture:mirror')])
        view = m.view(rows, 30)
        self.assertEqual(len(view['paid']), 1)
        self.assertEqual(view['paid'][0]['settlement_ref'], 'fixture:settlement')
        for key in ('shop','order','unit','sku','checkout_hash','conditions','amount','currency','role'):
            wrong = paid()
            wrong[key] = {'grade':'B'} if key == 'conditions' else (1001 if key == 'amount' else 'wrong')
            with self.subTest(key=key), self.assertRaises(ValueError):
                m.ingest([event()], [wrong])


class LiabilityTests(unittest.TestCase):
    def test_unknown_preserved_and_conflict_corrupt_failclosed(self):
        m=api()
        p=event(role='procurement',reserved_total=1220,genuinely_inflight=True)
        unknown=event('fixture:unknown','UNKNOWN',role='procurement',reserved_total=1220,event_time=12,observed_time=13)
        refused=event('fixture:refused','REFUSED',role='procurement',event_time=100,observed_time=101)
        rows=m.ingest([], [p,unknown,refused])
        v=m.view(rows,1000000)
        self.assertEqual(v['unresolved'][0]['status'],'UNKNOWN')
        self.assertEqual(v['unresolved'][0]['reserved_total'],1220)
        self.assertFalse(v['unresolved'][0]['genuinely_inflight'])
        for bad in [{},None,[{'status':'SETTLED'}]]:
            with self.assertRaises(ValueError): m.ingest(bad,[])
        with self.assertRaises(ValueError): m.ingest(rows,[dict(p,amount=1001)])
        self.assertEqual(m.view(m.ingest([], [event(),paid()]),20)['paid'],[])
        self.assertEqual(len(m.view(m.ingest([], [event(),paid()]),21)['paid']),1)
        # A different source cannot turn conflicting amounts for the same exact
        # authority into a separate safe transaction.
        wrong=event('fixture:changed-amount',amount=1001)
        with self.assertRaises(ValueError): m.ingest([event()],[wrong])


def policy_api():
    import sys
    sys.path.insert(0, str(HERE))
    import economics
    return economics


def schedule(path='agent', rounding='exact'):
    return dict(path=path, rate_num=1, rate_den=100, fixed=210, rounding=rounding,
                source_ref='fixture:fee-card', observed_time=1, currency='credits')


class EconomicsTests(unittest.TestCase):
    def test_explicit_path_fee_rounding_and_units(self):
        self.assertTrue((HERE/'economics.py').exists(), 'missing fee/price policy')
        e = policy_api()
        self.assertEqual(e.payable(1000, schedule(), 'agent', 30), 1220)
        self.assertEqual(e.net(1000, schedule(), 'agent', 30), 780)
        self.assertEqual(e.fee(1001, schedule(rounding='ceil'), 'agent', 30), 221)
        self.assertEqual(e.fee(1001, schedule(rounding='floor'), 'agent', 30), 220)
        for s, path in [(None,'customer'), (schedule(),'customer'), (schedule(),'agent')]:
            with self.subTest(s=s,path=path), self.assertRaises(ValueError):
                e.payable(1001,s,path,30)
        with self.assertRaises(ValueError):
            e.fee(1000,dict(schedule(),currency='tOKRW'),'agent',30)
        self.assertEqual(e.credits_to_tok(1), {'numerator':1,'denominator':1000,'unit':'tOKRW'})

    def test_nonincreasing_bounded_ask_and_exact_cost(self):
        e = policy_api()
        args = dict(cost={'amount':600,'source_ref':'fixture:own-cost','observed_time':1},
                    schedule=schedule(), path='agent', as_of=30, prices=[900,1000,1100,1200],
                    fallback=1200, prior_ask=None, offer=800, max_concession=100,
                    sku='fast', conditions=event()['conditions'], comparables=[])
        first = e.ask(**args)
        self.assertEqual(first['ask'],1200)
        second = e.ask(**dict(args, prior_ask=1000, fallback=1200))
        self.assertEqual(second['ask'],900)
        self.assertEqual(second['net_contribution'],81)
        self.assertEqual(e.ask(**dict(args,prior_ask=700))['action'],'ABSTAIN')
        with self.assertRaises(ValueError):
            e.ask(**dict(args,cost=None))
        compatible = dict(paid(),amount=1000)
        cheap_wrong = dict(paid('fixture:wrong'),amount=900,conditions={'grade':'B'})
        r = e.ask(**dict(args,comparables=[compatible,cheap_wrong]))
        self.assertEqual((r['ask'],r['n']), (1000,1))


def procurement_api():
    import sys
    sys.path.insert(0,str(HERE))
    import procurement
    return procurement


def context():
    item=dict(sku='fast',conditions=event()['conditions'],on_hand=0,
              inventory_source='fixture:inventory',inventory_observed_time=25,
              buy_price=1000,sale_price=1600,buy_schedule=schedule(),sale_schedule=schedule(),
              path='agent',remaining_life=100,additional_unit_cost=0,price_scope='per_unit',
              cost_source='fixture:acquisition-quote',cost_observed_time=25)
    return dict(as_of=30,own_shop='fixture:own',window=20,coverage=20,cutoff=100,
                cash=10000,cash_source='fixture:cash',cash_observed_time=25,
                other_commitments=0,exploration_units=0,max_units=5,items=[item])


class ProcurementTests(unittest.TestCase):
    def test_paid_rate_held_pending_inquiry_and_exploration(self):
        self.assertTrue((HERE/'procurement.py').exists(),'missing restock policy')
        p=procurement_api()
        c=context()
        v=api().view(api().ingest([], [event(),paid()]),30)
        r=p.plan(v,c)
        self.assertEqual((r['items'][0]['target'],r['items'][0]['quantity']), (1,1))
        # Same clock/window, new genuinely paid unit changes the decision.
        e2=event('fixture:intent2',unit='fixture:unit2',checkout_hash='fixture:checkout2',order='fixture:order2')
        s2=paid('fixture:paid2',unit='fixture:unit2',checkout_hash='fixture:checkout2',order='fixture:order2')
        s2['binding_ref']=e2['source_ref']; s2['settlement_ref']='fixture:settle2'
        v2=api().view(api().ingest([], [event(),paid(),e2,s2]),30)
        self.assertEqual(p.plan(v2,c)['items'][0]['quantity'],2)
        stock=copy.deepcopy(c); stock['items'][0]['on_hand']=2
        self.assertEqual(p.plan(v2,stock)['items'][0]['quantity'],0)
        inflight=event('fixture:buy','PAYMENT_PENDING',role='procurement',unit='fixture:incoming',
                       checkout_hash='fixture:buy-checkout',reserved_total=1220,genuinely_inflight=True)
        rows=api().ingest([event(),paid(),e2,s2],[inflight])
        self.assertEqual(p.plan(api().view(rows,30),c)['items'][0]['quantity'],1)
        inquiry=event('fixture:inquiry','INQUIRY')
        self.assertEqual(p.plan(api().view(api().ingest([], [inquiry]),30),c)['items'][0]['quantity'],0)
        explore=copy.deepcopy(c); explore['exploration_units']=1
        self.assertEqual(p.plan(api().view([],30),explore)['items'][0]['quantity'],1)
        explore['items'][0]['on_hand']=1
        self.assertEqual(p.plan(api().view([],30),explore)['items'][0]['quantity'],0)
        scarce=copy.deepcopy(c); scarce['cash']=1500
        self.assertEqual(p.plan(api().view(rows,30),scarce)['items'][0]['quantity'],0)
        expired=copy.deepcopy(c); expired['cutoff']=30
        self.assertEqual(p.plan(v2,expired)['items'][0]['quantity'],0)
        loss=copy.deepcopy(c); loss['items'][0]['sale_price']=1100
        self.assertEqual(p.plan(v2,loss)['items'][0]['quantity'],0)

    def test_independent_compatible_all_in_quote_selection(self):
        p=procurement_api()
        need=dict(sku='fast',conditions=event()['conditions'],quantity=1)
        def q(mid,price,**kw):
            r=dict(merchant_id=mid,shop='fixture:shop-'+mid,source_ref='fixture:quote-'+mid,
                   price=price,schedule=schedule(),path='agent',event_time=20,observed_time=21,
                   expires_at=40,received_at=22,**need)
            r.update(kw); return r
        quotes=[q('A',1200),q('B',1000),q('C',900,conditions={'grade':'B'})]
        r=p.select(quotes,need,as_of=30,deadline=35)
        self.assertEqual((r['selected']['merchant_id'],r['payable'],r['independent_n']),('B',1220,2))
        self.assertEqual(p.select(list(reversed(quotes)),need,as_of=30,deadline=35),r)
        self.assertEqual(p.select([q('A',1000),q('A',900)],need,as_of=30,deadline=35)['action'],'ABSTAIN')
        self.assertEqual(p.select(quotes,need,as_of=35,deadline=35)['action'],'ABSTAIN')
        self.assertEqual(p.select([q('A',1000),q('B',1000)],need,as_of=30,deadline=35)['selected']['merchant_id'],'A')
        self.assertEqual(p.select([q('A',1000),q('B',900,received_at=36)],need,as_of=30,deadline=35)['action'],'ABSTAIN')


class ReplayTests(unittest.TestCase):
    def test_integrated_restart_dedupe_next_decision_and_cli_failclosed(self):
        self.assertTrue((HERE/'orchestrator.py').exists(),'missing integrated decision policy')
        import sys
        sys.path.insert(0,str(HERE))
        from orchestrator import decide
        request=dict(schema='strategy-request-v1',state={'schema':'strategy-state-v1','evidence':[],'quotes':{}},
                     events=[event(),paid()],context=context(),pricing=[],rfq=None)
        first=decide(request)
        self.assertFalse(first['purchase_authorized'])
        self.assertEqual(first['restock']['items'][0]['quantity'],1)
        replay=copy.deepcopy(request); replay['state']=json.loads(json.dumps(first['state']))
        self.assertEqual(decide(replay),first)
        # Genuine new paid fixture observation, not inquiry or feedback.
        i=event('fixture:i2',order='fixture:o2',unit='fixture:u2',checkout_hash='fixture:c2')
        s=paid('fixture:s2',order='fixture:o2',unit='fixture:u2',checkout_hash='fixture:c2')
        s.update(binding_ref='fixture:i2',settlement_ref='fixture:r2')
        replay['events']=[i,s]
        after=decide(replay)
        self.assertEqual(after['restock']['items'][0]['quantity'],2)
        self.assertIn('fixture:s2',after['source_refs'])
        # Pricing history is read from returned state, not supplied as a fresh prior.
        pricing=dict(quote_id='fixture:task',shop='fixture:own',unit='fixture:stock',sku='fast',
                     conditions=event()['conditions'],cost={'amount':600,'source_ref':'fixture:cost','observed_time':1},
                     schedule=schedule(),path='agent',prices=[900,1000,1100,1200],fallback=1200,
                     offer=800,max_concession=100)
        request['pricing']=[pricing]
        one=decide(request)
        again=copy.deepcopy(request); again['state']=one['state']
        two=decide(again)
        self.assertLessEqual(two['pricing'][0]['ask'],one['pricing'][0]['ask'])
        self.assertLessEqual(one['pricing'][0]['ask']-two['pricing'][0]['ask'],100)
        bad=copy.deepcopy(again); bad['pricing'][0]['unit']='fixture:other-unit'
        self.assertEqual(decide(bad)['status'],'FAIL_CLOSED')
        corrupt=copy.deepcopy(request); corrupt['state']={}
        self.assertEqual(decide(corrupt)['status'],'FAIL_CLOSED')
        import subprocess
        cli=HERE/'cli.py'
        run=subprocess.run([sys.executable,str(cli)],input=json.dumps(request),text=True,capture_output=True)
        self.assertEqual(run.returncode,0,run.stderr)
        repeat=subprocess.run([sys.executable,str(cli)],input=json.dumps(request),text=True,capture_output=True)
        self.assertEqual(run.stdout,repeat.stdout)
        badrun=subprocess.run([sys.executable,str(cli)],input='{broken',text=True,capture_output=True)
        self.assertEqual(badrun.returncode,2)
        self.assertFalse(json.loads(badrun.stdout)['purchase_authorized'])


class BoundaryTests(unittest.TestCase):
    def test_reject_unknown_conditions_boolean_quotes_and_corrupt_quote_history(self):
        p=procurement_api()
        need=dict(sku='fast',conditions=event()['conditions'],quantity=1)
        q=dict(merchant_id='A',shop='fixture:A',source_ref='fixture:q',price=1000,schedule=schedule(),
               path='agent',event_time=True,observed_time=20,received_at=20,expires_at=40,**need)
        with self.assertRaises(ValueError): p.select([q],need,as_of=30,deadline=35)
        with self.assertRaises(ValueError): api().ingest([], [event(conditions={})])
        import sys
        sys.path.insert(0,str(HERE))
        from orchestrator import decide
        request=dict(schema='strategy-request-v1',state={'schema':'strategy-state-v1','evidence':[],'quotes':{'bad':None}},
                     events=[],context=context(),pricing=[],rfq=None)
        self.assertEqual(decide(request)['status'],'FAIL_CLOSED')
        # A scalar request is malformed input, not a process crash.
        self.assertEqual(decide(None)['status'],'FAIL_CLOSED')


class FrozenOracleTests(unittest.TestCase):
    def test_frozen_cli_replay_matches_independent_oracle(self):
        self.assertTrue((HERE/'verify_replay.py').exists(),'missing independent saved replay')
        import sys
        sys.path.insert(0,str(HERE))
        from verify_replay import evaluate
        import tempfile
        with tempfile.TemporaryDirectory() as d:
            result=evaluate(Path(d))
            self.assertEqual(result['status'],'PASS')
            self.assertTrue(result['restart_output_byte_stable'])
            self.assertTrue(result['duplicate_new_evidence_output_byte_stable'])
            self.assertEqual(result['after']['fast_quantity'],2)


class TemporalAndGateTests(unittest.TestCase):
    def test_no_lookahead_event_and_observation_time(self):
        m=api(); p=procurement_api(); c=context()
        for times in [(20,31),(31,32)]:
            s=paid(); s.update(event_time=times[0],observed_time=times[1])
            v=m.view(m.ingest([], [event(),s]),30)
            self.assertEqual(v['paid'],[])
            self.assertEqual(p.plan(v,c)['items'][0]['quantity'],0)
        v=m.view(m.ingest([], [event(),paid()]),30)
        c['items'][0]['remaining_life']=0
        self.assertEqual(p.plan(v,c)['items'][0]['quantity'],0)

    def test_customer_missing_fee_blocks_and_rfq_cannot_fallback(self):
        import sys
        sys.path.insert(0,str(HERE))
        from orchestrator import decide
        r=json.loads((HERE/'fixtures/before.json').read_text())
        r['context']['items'][0]['buy_schedule']=None
        self.assertEqual(decide(r)['status'],'PROPOSAL_ONLY') # RFQ supplies exact buy schedule.
        r['rfq']=None
        self.assertEqual(decide(r)['status'],'FAIL_CLOSED')
        r=json.loads((HERE/'fixtures/before.json').read_text())
        r['events']+=json.loads((HERE/'fixtures/new_paid_events.json').read_text())
        r['rfq']['quotes']=r['rfq']['quotes'][:1]
        out=decide(r)
        self.assertEqual(out['status'],'PROPOSAL_ONLY')
        self.assertEqual(out['restock']['items'][0]['quantity'],0)
        self.assertIn('RFQ gate',out['restock']['items'][0]['reason'])

    def test_distinct_settlement_refs_for_one_authority_fail_closed(self):
        m=api()
        with self.assertRaises(ValueError):
            m.ingest([], [event(),paid(),dict(paid('fixture:second-result'),settlement_ref='fixture:second-settlement')])

    def test_pending_mirror_never_double_counts_quantity_or_cash(self):
        m=api(); p=procurement_api(); c=context()
        pending=event(role='procurement',reserved_total=1220,genuinely_inflight=True)
        rows=m.ingest([], [pending,dict(pending,source_ref='fixture:mirror-pending')])
        v=m.view(rows,30)
        result=p.plan(v,c)
        self.assertEqual(result['reserved_liability'],1220)
        self.assertEqual(result['items'][0]['genuinely_inflight'],1)


if __name__ == '__main__':
    unittest.main()
