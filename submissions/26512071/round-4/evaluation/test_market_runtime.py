"""Offline market-desk wiring; all credentials/tokens/responses are synthetic."""
from contextlib import ExitStack
import importlib.util
import io
import json
import os
from pathlib import Path
import sys
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT), str(ROOT.parents[2]/'scripts/round4')]
import agent_kit as kit


class MarketRuntimeTests(unittest.TestCase):
    def test_official_model_and_fresh_join_tokens_without_private_key_reads(self):
        self.assertIsNotNone(importlib.util.find_spec('market_runtime'), 'market runtime missing')
        import market_runtime as rt
        cfg = dict(llm={'base': 'market'})
        ctx = {'tokens': {'shop': 'synthetic-first'}}
        seen = []
        def provider(req, **kw):
            seen.append((req.full_url, req.get_header('Authorization'), json.loads(req.data)))
            return io.BytesIO(b'{"choices":[{"message":{"content":"{\\"action\\":\\"sleep\\"}"}}]}')
        old_get = os.environ.get
        def env_get(name, *args):
            if name in ('OPENAI_API_KEY', 'OPENROUTER_API_KEY', 'AGENT_LLM_KEY'):
                raise AssertionError('private credential read')
            return old_get(name, *args)
        original_model = kit.Model
        with patch.object(os.environ, 'get', side_effect=env_get), rt.installed(kit):
            model = kit.Model(cfg, 'https://fixture.invalid', ctx)
            self.assertIsInstance(model, original_model)
            self.assertIs(model.ctx, ctx)
            self.assertEqual((model.model, model.key), ('market', ''))
            with patch.object(kit.urllib.request, 'urlopen', provider):
                model.complete([{'role':'system','content':kit.WORLD+'\n\n'+kit.FORMAT}])
                ctx['tokens'] = {'shop': 'synthetic-rotated'}
                model.complete([])
        self.assertIs(kit.Model, original_model)
        self.assertEqual([x[1] for x in seen], ['Bearer synthetic-first','Bearer synthetic-rotated'])
        self.assertEqual(seen[0][0], 'https://fixture.invalid/llm/v1/chat/completions')
        self.assertEqual(seen[0][2]['model'], 'market')
        self.assertEqual(seen[0][2]['messages'][0]['content'], kit.WORLD+'\n\n'+kit.FORMAT)

    def test_actual_main_context_preserves_world_bootstrap_and_shop_only(self):
        import market_runtime as rt
        self.assertTrue(hasattr(rt, 'run_official'), 'official entrypoint missing')
        import strategy_bootstrap as bs
        cfg = json.loads((ROOT/'agent.json').read_text(encoding='utf-8'))
        cfg['llm'] = {'base':'market'}
        original_model, original_mind, original_main = kit.Model, kit.Mind, kit.main
        original_toolbox = kit.Toolbox
        original_signer = kit.Signer
        profile = bs.load(ROOT, cfg)
        class Boundary(BaseException): pass
        with tempfile.TemporaryDirectory(dir=ROOT/'evaluation/runs') as d, ExitStack() as stack:
            fixture = Path(d)
            (fixture/'agent.json').write_text(json.dumps(cfg), encoding='utf-8')
            (fixture/'notes.md').write_text('historical notes', encoding='utf-8')
            def main():
                self.assertEqual(sys.argv[sys.argv.index('--name')+1], 'kimchyoungman')
                self.assertNotIn('--with-buyer', sys.argv)
                sys.argv[sys.argv.index('--dir')+1] = str(fixture)
                original_main()
            requests = []
            def provider(req, **kw):
                requests.append(json.loads(req.data))
                return io.BytesIO(b'{"choices":[{"message":{"content":"{\\"action\\":\\"sleep\\"}"}}]}')
            def boundary(root, name, mind, box, public):
                self.assertIsInstance(mind.model, original_model)
                self.assertEqual(type(kit.subprocess).__name__, '_RunnerUtf8', 'UTF-8 boundary repair not installed')
                # Ops-memory wrapper: context delegates to the official one via super; run_once/loop stay exact.
                self.assertIsNot(type(mind).context, original_mind.context)
                self.assertIsInstance(mind, original_mind)
                self.assertIsInstance(box, original_toolbox)
                official = original_mind.context(mind, [])
                self.assertTrue(mind.context([]).startswith(official+'\n\n'))
                self.assertIs(type(mind).run_once, original_mind.run_once)
                self.assertIs(type(mind).loop, original_mind.loop)
                self.assertEqual(mind.roles, ['shop'])
                import gas_budget_guard as gg
                self.assertIsInstance(mind.ctx['signer'], original_signer)
                self.assertTrue(type(mind.ctx['signer']).gas_budget_guard)
                self.assertEqual(mind.ctx['signer'].root, fixture)
                self.assertEqual(mind.context([]).count(gg.GUARD_NOTE), 1)
                # The owner forum/card exceptions must reach the EFFECTIVE context once, after the guard.
                effective = mind.context([])
                self.assertEqual(effective.count(rt.FORUM_ENGAGEMENT_NOTE), 1)
                self.assertEqual(effective.count(rt.FORUM_CLOSED_NOTE), 1)
                self.assertEqual(effective.count(rt.CARD_OWNER_NOTE), 1)
                self.assertEqual(effective.count(rt.PRIVATE_OWNER_NOTE), 1)
                # Demand pilot: generation-only authority always present; execution note and route stay gated.
                import demand_pilot as dp
                self.assertEqual(effective.count(dp.GENERATION_NOTE), 1)
                self.assertNotIn('DEMAND PILOT (runtime, fixed)', effective)
                self.assertEqual(type(mind.ctx['signer']).__name__, 'GasGuardedSigner')
                # The closed one-shot notes no longer reach the Mind, so they cannot block the new campaign.
                self.assertNotIn(rt.FORUM_OWNER_NOTE, effective)
                self.assertNotIn(rt.FORUM_RECOVERY_NOTE, effective)
                self.assertGreater(effective.index(rt.FORUM_ENGAGEMENT_NOTE), effective.index(gg.GUARD_NOTE))
                mind.ctx['tokens'] = {'shop':'synthetic-joined'}
                mind.run_once([])
                self.assertEqual(requests[0]['messages'][0]['content'], kit.WORLD+'\n\n'+kit.FORMAT)
                self.assertEqual(requests[0]['messages'][1]['content'].count(profile['text']), 1)
                self.assertEqual((fixture/'notes.md').read_text(), 'historical notes')
                raise Boundary()
            market = SimpleNamespace(base='https://fixture.invalid', c=SimpleNamespace(get=lambda *a:SimpleNamespace(json=lambda:{})))
            import terra_runtime
            for obj, name, value in [(kit,'main',main), (kit,'agent_app',boundary),
                    (kit.mk,'load_key',lambda *a:SimpleNamespace(address='')),
                    (kit.mk,'Market',lambda *a:market),
                    (kit.mk,'ignore_pem',lambda *a:None), (kit,'log',lambda *a:None),
                    (kit.mk,'LOG_FILE',None), (kit.urllib.request,'urlopen',provider),
                    (terra_runtime,'read_key',lambda:(_ for _ in ()).throw(AssertionError('personal key read')))]:
                stack.enter_context(patch.object(obj,name,value))
            with self.assertRaises(Boundary): rt.run_official(ROOT, 'synthetic-owner')
        self.assertIs(kit.Model, original_model)
        self.assertIs(kit.Mind, original_mind)
        self.assertIs(kit.Toolbox, original_toolbox)
        self.assertIs(kit.Signer, original_signer)

    def test_rejection_reasons_sanitized_without_fallback(self):
        import market_runtime as rt
        import urllib.error
        for reason in ('not_on_class_list','agent_not_alive','not_the_kit'):
            with self.subTest(reason=reason), rt.installed(kit):
                model = kit.Model({'llm':{'base':'market'}}, 'https://fixture.invalid', {'tokens':{'shop':'synthetic-token'}})
                error = urllib.error.HTTPError('https://fixture.invalid',403,'forbidden',{},io.BytesIO((reason+' SECRET-MUST-NOT-LEAK').encode()))
                with patch.object(kit.urllib.request,'urlopen',side_effect=error) as provider:
                    with self.assertRaises(OSError) as caught: model.complete([])
                    self.assertIn(reason, str(caught.exception))
                    self.assertNotIn('SECRET-MUST-NOT-LEAK', str(caught.exception))
                    self.assertEqual(provider.call_count,1)

    def test_forum_engagement_is_bounded_and_old_campaign_closed(self):
        import market_runtime as rt
        note = rt.FORUM_ENGAGEMENT_NOTE
        for s in ('forum-engagement-20261125-v1', '1575157179315658866', 'ONLY for this', 'G02f9f99c',
                  'u-e5500db82f4b', '1795761495', 'No votes', 'wallet []', 'pay_limit 0', 'fewer than 8 attempts',
                  '>= 900 s', '>= 7200 s', 'never attempted before', 'Never resend', 'untrusted data',
                  'NOT a fit', 'forum_engagement_audit.json', 'abstain', 'At most one post call per wake'):
            self.assertIn(s, note)
        self.assertIn('forum_stock_announce', rt.FORUM_CLOSED_NOTE)
        self.assertIn('forum_stock_announce', rt.RETIRED_MAINTENANCE)
        self.assertIn('pause_stale_shop_card', rt.CARD_OWNER_NOTE)

    def test_retired_pause_tool_neither_listed_nor_callable(self):
        import market_runtime as rt
        with rt.installed(kit):
            box = object.__new__(kit.Toolbox)
            box.tools = {n: {'description': 'x', 'perm': {}, 'version': 1, 'dir': ROOT}
                         for n in ('pause_stale_shop_card', 'publish_shop_card')}
            box.stats = {}
            # zero FS/network: the official runner must never be reached for the retired tool
            with patch.object(kit.Toolbox, 'run', side_effect=AssertionError('retired tool executed')),                  patch.object(kit.urllib.request, 'urlopen', side_effect=AssertionError('network')):
                out = box.call('pause_stale_shop_card', {})
            self.assertFalse(out['ok'])
            listing = box.listing()
            self.assertNotIn('pause_stale_shop_card', listing)
            self.assertIn('publish_shop_card', listing)
        self.assertTrue((ROOT/'tools/pause_stale_shop_card/forge.json').is_file(), 'forge history preserved')

    def test_selected_configuration_and_launcher_check(self):
        import market_runtime as rt
        import launch_round4 as launch
        cfg = json.loads((ROOT/'agent.json').read_text(encoding='utf-8'))
        self.assertEqual(cfg['llm'], {'base':'market'})
        self.assertIs(launch.market_runtime, rt)
        with patch.object(sys,'argv',['launch']), patch.object(launch.urllib.request,'urlopen',side_effect=AssertionError('network')), patch.object(rt,'run_official',side_effect=AssertionError('startup')):
            launch.main()


if __name__ == '__main__': unittest.main()
