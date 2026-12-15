"""Independent synthetic controls; no market evidence or identity authentication."""
import copy
import json
from pathlib import Path
import unittest
from orchestrator import decide

HERE=Path(__file__).resolve().parent


def fixture():
    r=json.loads((HERE/'fixtures/before.json').read_text(encoding='utf-8'))
    r['pricing']=[]
    products=[]
    for sku in ('fast','slow'):
        q=json.loads((HERE/'fixtures/before.json').read_text())['pricing'][0]
        q.update(quote_id='fixture:marketing-'+sku,unit='fixture:stock-'+sku,sku=sku,path='customer',offer=None)
        q['schedule']=dict(path='customer',rate_num=0,rate_den=1,fixed=0,rounding='exact',source_ref='fixture:customer-fee',observed_time=25,currency='credits')
        products.append(dict(pricing=q,source_ref='fixture:inventory',catalog_ref='fixture:catalog-'+sku,observed_time=25,expires_at=50,stock=1,use_cases=['storage']))
    r['marketing']=dict(state=dict(schema='marketing-state-v1',events=[],outbox=[]),
        session='fixture:session-1',identity=None,verified_bindings=[],products=products,
        inquiry=dict(source_ref='fixture:inquiry',budget=2000,use='storage',conditions=copy.deepcopy(products[0]['pricing']['conditions']),kind='shopping'),
        events=[],campaigns=[],publication=None,incentives_enabled=False)
    return r


class MarketingTests(unittest.TestCase):
    def test_local_brand_and_no_new_app_offers(self):
        root=HERE.parent
        config=json.loads((root/'agent.json').read_text(encoding='utf-8'))
        self.assertTrue(config['persona'].startswith('살림맞춤'))
        page=(root/'app/index.html').read_text(encoding='utf-8')
        self.assertIn('<title>살림맞춤</title>',page)
        self.assertNotIn('fair-furniture',page)
        self.assertIn("name='살림맞춤 · 로컬 미리보기'",(root/'preview.py').read_text(encoding='utf-8'))
        self.assertIn("view.agent === 'salim-fit' ? '살림맞춤'",page)
        self.assertEqual(page.count('miniapp.offer('),2)

    def test_exact_unit_inventory_and_own_seller_funnel(self):
        r=fixture(); p=r['marketing']['products'][0]; p['stock']=2
        self.assertEqual(decide(r)['status'],'FAIL_CLOSED')
        r=fixture(); m=r['marketing']; q=copy.deepcopy(m['products'][0]); q['pricing']['unit']='fixture:extra'; q['pricing']['quote_id']='fixture:extra'; m['products'].append(q)
        self.assertEqual(decide(r)['status'],'FAIL_CLOSED')
        r=fixture(); m=r['marketing']; m['task_links']=[dict(source_ref='fixture:foreign-task',task='fixture:foreign',authority_ref='fixture:supply-pending',observed_time=25)]
        m['events']=[dict(source_ref='fixture:foreign-event',event_time=26,observed_time=27,session=m['session'],identity_binding_ref=None,kind='AGREEMENT',task='fixture:foreign',evidence_ref='fixture:supply-pending')]
        self.assertEqual(decide(r)['status'],'FAIL_CLOSED')

    def test_customer_allin_budget_positive_fee(self):
        r=fixture(); m=r['marketing']; m['products']=m['products'][:1]
        m['products'][0]['pricing']['schedule']['fixed']=100
        m['inquiry']['budget']=1650
        self.assertEqual(decide(r)['marketing']['shortlist'],[])
        m['inquiry']['budget']=1700
        self.assertEqual(decide(r)['marketing']['shortlist'][0]['total_credits'],1700)

    def test_agreement_and_known_campaign_are_distinct_observations(self):
        r=fixture(); m=r['marketing']; m['task_links']=[dict(source_ref='fixture:link',task='fixture:task',authority_ref='fixture:intent-1',observed_time=25)]
        e=dict(source_ref='fixture:agreement',event_time=26,observed_time=27,session=m['session'],identity_binding_ref=None,kind='AGREEMENT',task='fixture:task',evidence_ref='fixture:intent-1')
        m['events']=[e]
        a=decide(r); self.assertEqual(a['marketing']['metrics']['agreement'],1); self.assertEqual(a['marketing']['metrics']['paid_settled'],0)
        m['events'].append(dict(e,source_ref='fixture:payment',kind='PAID_SETTLED',evidence_ref='fixture:paid-1',campaign='fixture:campaign'))
        m['campaigns']=[dict(id='fixture:campaign',source_ref='fixture:attribution',observed_time=25,expires_at=40)]
        self.assertEqual(decide(r)['marketing']['metrics']['attribution'],{'unknown':1})
        m['campaigns'][0].update(task='fixture:task',settlement_ref='fixture:settlement-1')
        a=decide(r)['marketing']['metrics']
        self.assertEqual(a['paid_settled'],1); self.assertEqual(a['attribution'],{'fixture:campaign':1}); self.assertIsNone(a['causal_lift'])
        m['campaigns'][0]['observed_time']=28
        self.assertEqual(decide(r)['marketing']['metrics']['attribution'],{'unknown':1})

    def test_inventory_pricing_integration(self):
        a=decide(fixture())
        self.assertEqual(a['status'],'PROPOSAL_ONLY',a)
        m=a.get('marketing',{})
        self.assertEqual(m.get('action'),'RESPONSE_PROPOSAL',m)
        self.assertEqual(m['shortlist'][0]['sku'],'fast')
        self.assertEqual(m['shortlist'][0]['total_credits'],1600)
        self.assertIn('fixture:inventory',m['source_refs'])
        self.assertFalse(a['purchase_authorized'])
        self.assertEqual(a['side_effects'],[])

    def test_inventory_negative_controls(self):
        for name in ('expired','zero','grade','warranty','fee','budget','life','price_expired','duplicate_unit','incentive'):
            with self.subTest(name=name):
                r=fixture(); m=r['marketing']; m['products']=m['products'][:1]; p=m['products'][0]
                if name=='expired': p['expires_at']=30
                if name=='zero': p['stock']=0
                if name=='grade': p['pricing']['conditions']['grade']='B'
                if name=='warranty': del p['pricing']['conditions']['warranty']
                if name=='fee': p['pricing']['schedule']=None
                if name=='budget': m['inquiry']['budget']=1500
                if name=='life': p['pricing']['conditions']['life']=1; r['context']['items'][0]['conditions']['life']=1; m['inquiry']['conditions']['life']=1
                if name=='price_expired': p['price_expires_at']=30
                if name=='duplicate_unit': m['products'].append(copy.deepcopy(p)); m['products'][1]['pricing']['quote_id']='fixture:other'
                if name=='incentive': m['incentives_enabled']=True
                a=decide(r)
                self.assertTrue(a['status']=='FAIL_CLOSED' or not a['marketing']['shortlist'],a)

    def test_missing_brief_clarifies_without_quote(self):
        for key in ('budget','use'):
            r=fixture(); r['marketing']['inquiry'][key]=None
            a=decide(r)
            self.assertEqual(a['status'],'PROPOSAL_ONLY',a)
            self.assertEqual(a['marketing']['action'],'CLARIFY')
            self.assertEqual(a['marketing']['shortlist'],[])

    def test_verified_identity_changes_next_recommendation(self):
        r=fixture(); a=decide(r)
        self.assertEqual(a['marketing']['shortlist'][0]['sku'],'fast')
        r['marketing']['identity']='fixture:binding'
        r['marketing']['verified_bindings']=[dict(source_ref='fixture:binding',subject='fixture:customer',session='fixture:session-1',observed_time=25,expires_at=50,purchase_refs=['fixture:paid-1'])]
        a=decide(r)
        self.assertEqual(a['marketing']['shortlist'][0]['sku'],'slow')
        self.assertEqual(a['marketing']['repeat_customer'],True)
        for forgery in ('displayname','unknown_ref','other_session','expired'):
            bad=copy.deepcopy(r)
            if forgery=='displayname': bad['marketing']['identity']=dict(displayname='fixture:customer',verified=True)
            if forgery=='unknown_ref': bad['marketing']['identity']='forged'
            if forgery=='other_session': bad['marketing']['verified_bindings'][0]['session']='other'
            if forgery=='expired': bad['marketing']['verified_bindings'][0]['expires_at']=30
            got=decide(bad)['marketing']
            self.assertFalse(got['repeat_customer'])
            self.assertEqual(got['owned_skus'],[])
            self.assertEqual(got['shortlist'][0]['sku'],'fast')

    def test_complaint_persists_no_upsell_session_isolation(self):
        r=fixture(); m=r['marketing']
        event=dict(source_ref='fixture:complaint',event_time=26,observed_time=27,session=m['session'],identity_binding_ref=None,kind='COMPLAINT',case_ref='fixture:case')
        m['events']=[event]
        a=decide(r)
        self.assertEqual(a['marketing']['action'],'SERVICE_REVIEW')
        self.assertEqual(a['marketing']['shortlist'],[])
        m['state']=a['marketing']['state']; m['events']=[]
        self.assertEqual(decide(r)['marketing']['action'],'SERVICE_REVIEW')
        m['session']='fixture:other-session'
        self.assertEqual(decide(r)['marketing']['action'],'RESPONSE_PROPOSAL')
        m['session']='fixture:session-1'; m['events']=[dict(event,source_ref='fixture:resolved',kind='RESOLVED',event_time=28,observed_time=29)]
        self.assertEqual(decide(r)['marketing']['action'],'RESPONSE_PROPOSAL')

    def test_funnel_exact_paid_dedup_unknown_attribution(self):
        r=fixture(); m=r['marketing']
        link=dict(source_ref='fixture:task-link',task='fixture:task',authority_ref='fixture:intent-1',observed_time=25)
        m['task_links']=[link]
        e=dict(source_ref='fixture:funnel-paid',event_time=26,observed_time=27,session=m['session'],identity_binding_ref=None,kind='PAID_SETTLED',task='fixture:task',evidence_ref='fixture:paid-1',campaign='unknown-campaign')
        m['events']=[e,dict(e,source_ref='fixture:mirror')]
        a=decide(r); self.assertEqual(a['status'],'PROPOSAL_ONLY',a.get('reason'))
        metrics=a['marketing']['metrics']
        self.assertEqual(metrics['paid_settled'],1)
        self.assertEqual(metrics['agreement'],0)
        self.assertEqual(metrics['attribution'],{'unknown':1})
        m['state']=a['marketing']['state']
        self.assertEqual(decide(r)['marketing']['metrics'],metrics)
        for change in ('wrong_task','wrong_paid','future_link','preobserved','conflict'):
            bad=copy.deepcopy(r)
            if change!='conflict': bad['marketing']['state']=dict(schema='marketing-state-v1',events=[],outbox=[])
            if change=='wrong_task': bad['marketing']['events'][0]['task']='fixture:wrong'
            if change=='wrong_paid': bad['marketing']['events'][0]['evidence_ref']='fixture:supply-pending'
            if change=='future_link': bad['marketing']['task_links'][0]['observed_time']=31
            if change=='preobserved':
                bad['marketing']['events']=[dict(e,event_time=14,observed_time=15)]
            if change=='conflict': bad['marketing']['events'][0]['kind']='AGREEMENT'
            self.assertEqual(decide(bad)['status'],'FAIL_CLOSED',change)

    def test_public_outbox_draft_queue_cadence_dedupe_expiry(self):
        r=fixture(); m=r['marketing']; m['publication']=dict(intent_ref='fixture:post',status='queued',expires_at=45)
        a=decide(r); public=a['marketing'].get('publication',{})
        self.assertEqual(public.get('action'),'QUEUED',public)
        row=public['entry']; self.assertEqual(row['status'],'queued')
        self.assertNotIn('owned_skus',row)
        self.assertTrue(row['source_refs'])
        self.assertLessEqual(row['expires_at'],45)
        m['state']=a['marketing']['state']; r['state']=a['state']
        self.assertEqual(decide(r),a)
        m['publication']['intent_ref']='fixture:duplicate'
        self.assertEqual(decide(r)['marketing']['publication']['action'],'DEDUPED')
        m['products'][0]['pricing']['fallback']=1500; m['products'][0]['pricing']['prices']=[1400,1500]; m['products'][0]['pricing']['quote_id']='fixture:new-price'
        self.assertEqual(decide(r)['marketing']['publication']['reason'],'cadence limit')
        for change in ('expired','posted','custom_text','certificate','warranty'):
            bad=fixture(); b=bad['marketing']; b['publication']=dict(intent_ref='fixture:bad',status='queued',expires_at=45)
            if change=='expired': b['publication']['expires_at']=30
            if change=='posted': b['publication']['status']='posted'
            if change=='custom_text': b['publication']['text']='1위! 후기 써주면 할인!'
            if change=='certificate': b['products'][0]['pricing']['conditions']['certificate']='certified'; bad['context']['items'][0]['conditions']['certificate']='certified'; b['inquiry']['conditions']['certificate']='certified'
            if change=='warranty': b['products'][0]['pricing']['conditions']['warranty']=100; bad['context']['items'][0]['conditions']['warranty']=100; b['inquiry']['conditions']['warranty']=100
            got=decide(bad)
            self.assertTrue(got['status']=='FAIL_CLOSED' or got['marketing']['publication']['action']=='ABSTAIN',change)


if __name__=='__main__': unittest.main()
