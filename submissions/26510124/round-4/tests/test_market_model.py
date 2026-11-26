import io
import json
import os
import ssl
from pathlib import Path
import tempfile
import unittest
import urllib.error
from unittest.mock import patch

from local_support import ROOT
from market_model import MARKET, WORLD, MarketModel, DeskError
from deploy.install_server import check_model_desk
from role_runtime import MultiRoleMind, SharedToolbox, kit


class MarketModelTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)
        self.ctx = {'market': MARKET, 'tokens': {'shop': 'fixture-first'}, 'addresses': {}, 'shop_url': None, 'name': 'fixture'}
        self.agent = json.loads((ROOT / 'agent.json').read_text())
        self.model = MarketModel(self.agent, MARKET, self.ctx, root=self.root)
        self.messages = [{'role': 'system', 'content': WORLD + '\nKit role fixture'}, {'role': 'user', 'content': 'fixture'}]

    def response(self, **changes):
        result = {'model': 'fixture-desk-model', 'choices': [{'finish_reason': 'stop', 'message': {
            'role': 'assistant', 'content': json.dumps({'thought': 'fixture', 'action': 'sleep', 'args': {'seconds': 30}})}}],
            'usage': {'prompt_tokens': 10, 'completion_tokens': 10}}
        result.update(changes)
        return result

    def test_real_request_uses_refreshed_join_token_and_ignores_personal_provider_environment(self):
        requests = []
        def answer(request, **kwargs):
            self.assertTrue(kwargs["context"].check_hostname)
            self.assertEqual(kwargs["context"].verify_mode, ssl.CERT_REQUIRED)
            requests.append(request)
            return io.BytesIO(json.dumps(self.response()).encode())
        with patch.dict(os.environ, {'AGENT_LLM_BASE': 'https://other.invalid', 'AGENT_LLM_KEY': 'private-fixture'}), \
                patch('market_model.urllib.request.urlopen', side_effect=answer), patch('subprocess.Popen') as cli:
            self.assertEqual(json.loads(self.model.complete(self.messages, max_tokens=9000))['action'], 'sleep')
            self.ctx['tokens']['shop'] = 'fixture-rejoined'
            self.model.complete(self.messages)
            cli.assert_not_called()
        self.assertEqual([r.get_header('Authorization') for r in requests], ['Bearer fixture-first', 'Bearer fixture-rejoined'])
        for r in requests:
            self.assertEqual(r.full_url, MARKET + '/llm/v1/chat/completions')
            body = json.loads(r.data)
            self.assertEqual(body['messages'][0]['content'], self.messages[0]['content'])
            self.assertEqual(body['max_tokens'], 4000)
        logs = '\n'.join(p.read_text() for p in (self.root / 'logs').rglob('*') if p.is_file())
        for secret in ('fixture-first', 'fixture-rejoined', 'private-fixture'): self.assertNotIn(secret, logs)
        self.assertIn('fixture-desk-model', logs)
        self.assertIn('completion_tokens', logs)

    def test_truncated_multiple_tool_and_refusal_responses_never_execute(self):
        valid = self.response()['choices'][0]
        cases = [dict(valid, finish_reason='length'),
                 dict(valid, message=dict(valid['message'], tool_calls=[{'function': 'pay'}])),
                 dict(valid, message=dict(valid['message'], content=valid['message']['content'] * 2)),
                 dict(valid, message=dict(valid['message'], refusal='fixture refusal'))]
        for choice in cases:
            model = MarketModel(self.agent, MARKET, self.ctx, root=self.root)
            with patch.object(model, 'request', return_value=self.response(choices=[choice])):
                if choice['message'].get('refusal'):
                    self.assertEqual(json.loads(model.complete(self.messages))['action'], 'sleep')
                    self.assertEqual(model.health['reason'], 'model_refusal')
                else:
                    with self.assertRaises(ValueError): model.complete(self.messages)

    def test_gate_denial_backs_off_without_cli_fallback_or_leaking_response(self):
        error = urllib.error.HTTPError(MARKET, 403, 'fixture', {}, io.BytesIO(b'private-body-fixture'))
        with patch('market_model.urllib.request.urlopen', side_effect=error) as request, patch('subprocess.Popen') as cli:
            self.assertEqual(json.loads(self.model.complete(self.messages))['action'], 'sleep')
            self.model.complete(self.messages)
            self.assertEqual(request.call_count, 1)
            cli.assert_not_called()
        self.assertEqual(self.model.health['reason'], 'http_403')
        self.assertNotIn('private-body-fixture', ''.join(p.read_text() for p in (self.root / 'logs').rglob('*') if p.is_file()))

    def test_no_token_and_non_kit_requests_fail_before_network(self):
        self.ctx['tokens'] = {}
        with patch('market_model.urllib.request.urlopen') as request:
            with self.assertRaisesRegex(ValueError, 'missing_join_token'): self.model.complete(self.messages)
            with self.assertRaisesRegex(ValueError, 'WORLD'): self.model.complete([{'role': 'system', 'content': 'chat'}])
            request.assert_not_called()
        with self.assertRaises(ValueError): MarketModel(self.agent, 'https://other.invalid', self.ctx)

    def test_customer_timeouts_back_off_30_60_then_300_without_immediate_retry(self):
        with patch('market_model.time.time',return_value=1000) as clock, \
                patch.object(self.model,'request',side_effect=DeskError('timeout')) as request:
            for now,delay in ((1000,30),(1031,60),(1092,300)):
                clock.return_value=now
                self.assertEqual(json.loads(self.model.complete_customer(self.messages))['action'],'sleep')
                self.assertEqual(self.model.health['retry_after'],now+delay)
                count=request.call_count
                self.model.complete_customer(self.messages)
                self.assertEqual(request.call_count,count)
            self.assertEqual(request.call_count,3)
        with patch('market_model.time.time',return_value=1393), \
                patch.object(self.model,'request',return_value=self.response()):
            self.model.complete_customer(self.messages)
        self.assertEqual(self.model.health['failures'],0)

    def test_customer_path_keeps_rate_limit_refusal_and_auth_backoff(self):
        for reason in ('http_401','http_403','http_429','http_503','model_refusal'):
            model=MarketModel(self.agent,MARKET,self.ctx,root=self.root)
            with patch('market_model.time.time',return_value=1000), \
                    patch.object(model,'request',side_effect=DeskError(reason)) as request:
                model.complete_customer(self.messages)
                self.assertEqual(model.health['retry_after'],1300)
                model.complete_customer(self.messages)
                self.assertEqual(request.call_count,1)

    def test_socket_timeout_is_classified_and_ordinary_agent_keeps_old_backoff(self):
        with patch('market_model.time.time',return_value=1000), \
                patch('market_model.urllib.request.urlopen',side_effect=TimeoutError):
            self.model.complete_customer(self.messages)
            self.assertEqual(self.model.health['reason'],'timeout')
            self.assertEqual(self.model.health['retry_after'],1030)
            self.model.health['retry_after']=0
            self.model.complete(self.messages)
            self.assertEqual(self.model.health['retry_after'],1300)

    def test_real_role_factory_shares_live_context_and_operations_uses_kit_prefix(self):
        toolbox = SharedToolbox(self.root, self.ctx)
        mind = MultiRoleMind(self.root, self.agent, None, toolbox, self.ctx, ['shop'])
        self.assertEqual(set(mind.minds), {'shop', 'operations', 'marketing', 'demand'})
        for child in mind.minds.values():
            self.assertIsInstance(child.raw_model, MarketModel)
            self.assertIs(child.raw_model.ctx, self.ctx)
        ops = mind.minds['operations']
        prepared = {'ready': True, 'version': 1, 'evidence_id': 'fixture-evidence'}
        response = self.response(choices=[{'finish_reason': 'stop', 'message': {'role': 'assistant', 'content':
            json.dumps({'thought': 'hold', 'action': 'write_note', 'args': {'text': 'insufficient improvement', 'policy_change': None}})}}])
        with patch('role_runtime.PolicyController') as controller, patch('role_runtime.read_evidence', return_value={}), \
                patch.object(ops.raw_model, 'request', return_value=response) as request:
            controller.return_value.prepare.return_value = prepared
            ops.run_once([])
            sent = request.call_args.args[0]
            self.assertTrue(sent[0]['content'].startswith(WORLD))
            self.assertIn('operations strategist', sent[0]['content'])
            controller.return_value.apply.assert_not_called()

    def test_deployment_requires_open_desk_and_market_profiles_without_claude(self):
        (self.root / 'agent.json').write_text(json.dumps(self.agent))
        for status in ({'ok': True, 'model': 'fixture'}, {'ok': False, 'model': 'fixture'}):
            with patch('deploy.install_server.urllib.request.urlopen', return_value=io.BytesIO(json.dumps(status).encode())), \
                    patch('subprocess.run') as subprocess:
                if status['ok']: check_model_desk(self.root)
                else:
                    with self.assertRaisesRegex(ValueError, 'unavailable'): check_model_desk(self.root)
                subprocess.assert_not_called()
        self.agent['role_models']['operations'] = {'backend': 'claude-cli'}
        (self.root / 'agent.json').write_text(json.dumps(self.agent))
        with self.assertRaisesRegex(ValueError, 'profiles'): check_model_desk(self.root)
