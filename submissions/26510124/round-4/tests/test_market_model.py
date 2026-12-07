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

    def test_customer_timeout_pauses_the_agent_but_the_next_customer_still_asks(self):
        # 2026-12-07: 66 of 130 canned customer replies were sent during a pause without asking the model.
        with patch('market_model.time.time',return_value=1000), \
                patch.object(self.model,'request',side_effect=DeskError('timeout')) as request:
            self.assertEqual(json.loads(self.model.complete_customer(self.messages))['action'],'sleep')
            self.assertEqual(self.model.health['retry_after'],1030)
            self.assertEqual(json.loads(self.model.complete(self.messages))['action'],'sleep')   # the agent waits
            self.assertEqual(request.call_count,1)
            with self.assertRaises(ValueError): self.model.complete_customer(self.messages)     # a customer asks again
            self.assertEqual(request.call_count,2)
            self.assertEqual(self.model.health['retry_after'],1030)                               # and does not extend the pause
        with patch('market_model.time.time',return_value=1010), \
                patch.object(self.model,'request',return_value=self.response()) as request:
            self.model.complete_customer(self.messages)
            self.assertEqual(request.call_count,1)                                                # asked during the pause
            self.assertEqual(self.model.health['retry_after'],1030)                               # the agent's pause stays
        with patch('market_model.time.time',return_value=1031), \
                patch.object(self.model,'request',return_value=self.response()):
            self.model.complete_customer(self.messages)
        self.assertEqual(self.model.health['failures'],0)

    def test_customer_turn_passes_a_size_cooldown_but_the_agent_still_waits(self):
        ok={'model':'m','choices':[{'finish_reason':'stop','message':{'content':json.dumps({'thought':'t','action':'sleep','args':{'seconds':30}})}}]}
        with patch('market_model.time.time',return_value=1000), \
                patch.object(self.model,'request',side_effect=DeskError('http_413')):
            for _ in range(3):
                try: self.model.complete(self.messages)
                except ValueError: pass
        self.assertEqual(self.model.health['state'],'backoff'); self.assertEqual(self.model.health['retry_after'],1300)
        with patch('market_model.time.time',return_value=1010), patch.object(self.model,'request',return_value=ok) as request:
            self.model.complete(self.messages); request.assert_not_called()          # agent: still cooling down
            self.model.complete_customer(self.messages); request.assert_called_once()  # customer: served
            self.assertEqual(request.call_args.args[0],self.messages)                  # without the agent's feedback
            self.assertEqual(self.model.health['retry_after'],1300)

    def test_customer_path_keeps_rate_limit_refusal_and_auth_backoff(self):
        for reason in ('http_401','http_403','http_429','model_refusal'):   # 2026-12-07: a 503 pause no longer holds a customer
            model=MarketModel(self.agent,MARKET,self.ctx,root=self.root)
            with patch('market_model.time.time',return_value=1000), \
                    patch.object(model,'request',side_effect=DeskError(reason)) as request:
                model.complete_customer(self.messages)
                self.assertEqual(model.health['retry_after'],1300)
                model.complete_customer(self.messages)
                self.assertEqual(request.call_count,1)

    def test_socket_timeout_is_classified_and_agent_failures_pause_60_120_then_300(self):
        with patch('market_model.time.time',return_value=1000), \
                patch('market_model.urllib.request.urlopen',side_effect=TimeoutError):
            self.model.complete_customer(self.messages)
            self.assertEqual(self.model.health['reason'],'timeout')
            self.assertEqual(self.model.health['retry_after'],1030)
            self.model.health['retry_after']=0
            self.model.complete(self.messages)
            self.assertEqual(self.model.health['retry_after'],1120,'second failure in a row: 120 s, the supply window is 180 s')
            self.model.health['retry_after']=0
            self.model.complete(self.messages)
            self.assertEqual(self.model.health['retry_after'],1300,'third failure: the old five minutes')

    def test_hybrid_factory_preserves_market_context_and_isolates_cli(self):
        from claude_model import ClaudeModel
        toolbox = SharedToolbox(self.root, self.ctx)
        with patch('claude_model.shutil.which',return_value='/fixture/claude'):
            mind = MultiRoleMind(self.root, self.agent, None, toolbox, self.ctx, ['shop'])
        self.assertEqual(set(mind.minds), {'shop','inventory','analyst','marketing','debugger','market','stock'})
        for role in ('shop','inventory','marketing'):
            self.assertIsInstance(mind.minds[role].raw_model,MarketModel)
            self.assertIs(mind.minds[role].raw_model.ctx,self.ctx)
        self.assertIsInstance(mind.minds['analyst'].raw_model,ClaudeModel)
        self.assertIsNone(mind.minds['analyst'].toolbox)
        self.assertEqual(mind.minds['analyst'].raw_model.model,'claude-opus-5-5')

    def test_deployment_requires_open_desk_and_market_profiles_without_claude(self):
        (self.root / 'agent.json').write_text(json.dumps(self.agent))
        for status in ({'ok': True, 'model': 'fixture'}, {'ok': False, 'model': 'fixture'}):
            with patch('deploy.install_server.urllib.request.urlopen', return_value=io.BytesIO(json.dumps(status).encode())), \
                    patch('subprocess.run') as subprocess:
                if status['ok']: check_model_desk(self.root)
                else:
                    with self.assertRaisesRegex(ValueError, 'unavailable'): check_model_desk(self.root)
                subprocess.assert_not_called()
        self.agent['role_models']['inventory'] = {'backend': 'claude-cli'}
        (self.root / 'agent.json').write_text(json.dumps(self.agent))
        with self.assertRaisesRegex(ValueError, 'profiles'): check_model_desk(self.root)
