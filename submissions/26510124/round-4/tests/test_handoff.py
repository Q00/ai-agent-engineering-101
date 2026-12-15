"""The live handoff and offline guards must agree; never call a real wallet."""
from copy import deepcopy
import hashlib
import json
import unittest

import test_bootstrap as bootstrap
from test_tool_safety import tool
from tool_safety import ToolSafety
from strategy.runtime import role_context, read_evidence, purchase_policy_problem, evidence_diagnostics


class HandoffTests(unittest.TestCase):
    setUp = bootstrap.BootstrapTests.setUp
    write = bootstrap.BootstrapTests.write

    def quote(self):
        self.raw['raw']['chain']['market_address'] = '0x'+'3'*40
        self.raw['raw']['restock'] = {'round':4,'now':20000,'open':True,'opens_at':19990,'closes_at':20030}
        self.data['demand_signals'] = [{'event_id':'demand-1','sku':'a','at':20000,
                                      'kind':'customer_request','source':'https://fixture.invalid'}]
        self.data['catalog']['a'] = {'kind':'goods','unit_cost_credits':300,
            'expected_net_profit_credits':10,'estimate_basis':{'quote':'fixture-q'}}
        record = {'status':'quoted','http_status':402,'sku':'a','qty':1,'observed_at':20010,
            'response':{'quote':'fixture-q','goods':300,'storage':0,'forum_fees':2,'total':302,
                'expires_in':120,'units':[{'sku':'a','grade':'A','kind':'goods','cost':300}],
                'pay':{'to':'0x'+'3'*40,'wei':str(302*10**15),
                       'data':'0x'+hashlib.sha256(b'fixture-q').hexdigest()}}}
        self.write()
        (self.state/'supply_quote.json').write_text(json.dumps(record))
        return record

    def test_sixty_second_shelf_grade_rule_binds_selling_and_not_buying(self):
        self.quote()
        self.data['units']=[{'id':'u','sku':'a','available':True,'grade':'B','grade_observed_at':19960}]
        self.write()
        stale=lambda now,**kw:[i for i in evidence_diagnostics(self.root,'shop',now,**kw) if 'grade observation' in i]
        self.assertEqual(stale(20040),[])                                  # 80 s old: the buyer goes on
        self.assertEqual(stale(20040,purpose='sale'),[])                   # 2026-12-08: and so does the sales desk, up to 120 s
        self.assertEqual(len(stale(20081,purpose='sale')),1)               # 121 s old: the sales desk refreshes first
        self.assertEqual(stale(20261),['freshness: refresh inventory grade before quoting; grade observation exceeds 300s'])

    def test_normalized_handoff_retains_original_evidence_and_valid_quote_after_window(self):
        self.quote()
        original=(self.state/'evidence.json').read_bytes()
        context=json.loads(role_context(self.root,'shop',20040))
        h=context['purchase_handoff']
        self.assertEqual(h['evidence']['money']['pending_outgoing_wei'],0)
        self.assertEqual(h['evidence']['service']['unresolved'],[])
        self.assertEqual(h['quote']['remaining_seconds'],90)
        self.assertFalse(context['supply_timing']['open'])
        self.assertEqual(evidence_diagnostics(self.root,'shop',20040),[])
        self.assertIsNone(purchase_policy_problem({'request_id':'r','sku':'a','qty':1},context))
        self.assertEqual(original,(self.state/'evidence.json').read_bytes())
        later=json.loads(role_context(self.root,'shop',20130))
        self.assertIsNone(later['purchase_handoff']['quote'])
        self.assertIsNotNone(purchase_policy_problem({'request_id':'r','sku':'a','qty':1},later))

    def test_mismatched_or_tampered_quote_never_authorizes_a_purchase(self):
        record=self.quote()
        ctx=json.loads(role_context(self.root,'shop',20020))
        self.assertIsNotNone(purchase_policy_problem({'request_id':'r','sku':'b','qty':1},ctx))
        self.data['catalog']['a']['estimate_basis']['quote']='different-quote'; self.write()
        ctx=json.loads(role_context(self.root,'shop',20020))
        self.assertIn('exact saved quote',purchase_policy_problem({'request_id':'r','sku':'a','qty':1},ctx))
        for field,value in [('wei','1'),('to','0x'+'4'*40),('data','0x00')]:
            changed=deepcopy(record);changed['response']['pay'][field]=value
            (self.state/'supply_quote.json').write_text(json.dumps(changed))
            self.assertIsNone(json.loads(role_context(self.root,'shop',20020))['purchase_handoff']['quote'])

    def test_real_tmp_write_is_rejected_until_permission_is_declared(self):
        args=tool('purchase')
        args['logic']=args['logic'].replace("    p.parent.mkdir(parents=True, exist_ok=True)",
            "    p.parent.mkdir(parents=True, exist_ok=True)\n    temp=p.with_suffix('.tmp'); temp.write_text('{}'); temp.replace(p)")
        safety=ToolSafety(self.root)
        failed=safety.verify(args)
        self.assertFalse(failed['passed'])
        self.assertIn('permission.write',str(failed))
        self.assertIn('intent.tmp',str(failed))
        args['permission']['write'].append('state/shop/intent.tmp')
        self.assertTrue(safety.verify(args)['passed'])

    def test_null_missing_or_unknown_grade_never_reaches_purchase_permission(self):
        record=self.quote();good=json.loads(role_context(self.root,'shop',20020))
        for grade in (None,'','null','D'):
            changed=deepcopy(record);changed['response']['units'][0]['grade']=grade
            (self.state/'supply_quote.json').write_text(json.dumps(changed))
            self.assertIsNotNone(json.loads(role_context(self.root,'shop',20020))['purchase_handoff']['quote'])
            malformed=deepcopy(good);malformed['purchase_handoff']['quote']['response']['units'][0]['grade']=grade
            self.assertIn('quality_grade',purchase_policy_problem({'request_id':'r','sku':'a','qty':1},malformed))
        changed=deepcopy(record);del changed['response']['units'][0]['grade']
        (self.state/'supply_quote.json').write_text(json.dumps(changed))
        missing=json.loads(role_context(self.root,'shop',20020))
        self.assertIn('quality_grade',purchase_policy_problem({'request_id':'r','sku':'a','qty':1},missing))
        valid=deepcopy(good);valid['purchase_handoff']['quote']['response']['units'][0]['cert']={'cert':{'grade':None}}
        self.assertIsNone(purchase_policy_problem({'request_id':'r','sku':'a','qty':1},valid))

    def test_saved_quote_case_rejects_second_quote_even_when_error_is_swallowed(self):
        args=tool('purchase')
        args['logic']=args['logic'].replace("    p = Path('state/shop/intent.json')", """    import httpx
    try: httpx.post(kit.market+'/api/supply',json={'sku':'a','qty':1})
    except Exception: pass
    p = Path('state/shop/intent.json')""")
        report=ToolSafety(self.root).verify(args)
        saved=next(c for c in report['cases'] if c['case']=='saved_quote')
        self.assertFalse(saved['passed'])
        self.assertIn('existing quote',saved['detail'])


if __name__=='__main__':unittest.main()
