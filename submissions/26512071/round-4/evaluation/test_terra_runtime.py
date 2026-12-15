"""Production wiring tests: intercepted provider, no wallet/market startup."""
import io
import json
from pathlib import Path
import sys
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT.parents[2] / 'scripts/round4'))

class RuntimeTests(unittest.TestCase):
    def test_launcher_selects_owned_entry_and_terra_config(self):
        cfg = json.loads((ROOT/'agent.json').read_text(encoding='utf-8'))
        self.assertEqual(cfg['llm'], {'base':'market'})
        source = (ROOT/'launch_round4.py').read_text()
        self.assertIn('market_runtime.run_official', source)
        self.assertNotIn('agent_kit.main()', source)

    def test_adapter_through_real_mind(self):
        import terra_runtime as rt
        import agent_kit as kit
        import tempfile
        self.assertTrue(hasattr(rt, 'TerraModel'), 'production adapter missing')
        cfg=json.loads((ROOT/'evaluation/market-desk-migration/agent.before.json').read_text(encoding='utf-8'))
        cfg['max_steps']=1
        requests=[]
        def provider(req, **kwargs):
            requests.append((json.loads(req.data),kwargs))
            return io.BytesIO(json.dumps({'model':'gpt-6.1-terra','choices':[{'message':{'content':'{"action":"sleep"}'}}]}).encode())
        with tempfile.TemporaryDirectory(dir=ROOT/'evaluation/runs') as d:
            root=Path(d); (root/'logs').mkdir()
            ctx=dict(tokens={}, addresses={}, signer=None, market='https://fixture.invalid', name='OFFLINE ONLY')
            box=kit.Toolbox(root,ctx)
            model=rt.TerraModel(cfg,key='test-only')
            mind=kit.Mind(root,cfg,model,box,ctx,[])
            with patch.object(rt.urllib.request,'urlopen',provider): mind.run_once([])
            body,kw=requests[0]
            self.assertEqual(set(body), {'model','messages','max_completion_tokens','reasoning_effort'})
            self.assertEqual(body['max_completion_tokens'],4000)
            self.assertEqual(body['reasoning_effort'],'none')
            self.assertIn(cfg['goal'],body['messages'][1]['content'])
            self.assertIn(cfg['persona'],body['messages'][1]['content'])
            self.assertEqual(json.loads((root/'logs/react.jsonl').read_text())['action'],'sleep')

    def test_official_main_cmd_run_wires_adapter_toolbox_mind(self):
        import terra_runtime as rt
        import agent_kit as kit
        import tempfile
        from types import SimpleNamespace
        cfg=json.loads((ROOT/'evaluation/market-desk-migration/agent.before.json').read_text(encoding='utf-8'))
        cfg['max_steps']=1
        original_model, original_main, old_argv = kit.Model, kit.main, sys.argv
        class Boundary(BaseException): pass
        seen=[]
        with tempfile.TemporaryDirectory(dir=ROOT/'evaluation/runs') as d:
            fixture=Path(d); (fixture/'agent.json').write_text(json.dumps(cfg),encoding='utf-8')
            def main_fixture():
                # Only redirect --dir; execute authentic official argparse and cmd_run.
                self.assertIs(kit.Model,rt.TerraModel)
                sys.argv[sys.argv.index('--dir')+1]=str(fixture)
                return original_main()
            def app_boundary(root,name,mind,box,public):
                self.assertEqual(name,'kimchyoungman')
                self.assertIs(type(mind),kit.Mind)
                self.assertIs(type(box),kit.Toolbox)
                self.assertIs(type(mind.model),rt.TerraModel)
                self.assertEqual(mind.roles, ['shop'], 'latest live village contract + explicit user shop identity supersedes dual-role intent')
                mind.run_once([])
                seen.append(json.loads((fixture/'logs/react.jsonl').read_text())['action'])
                raise Boundary()
            response=io.BytesIO(json.dumps({'model':'gpt-6.1-terra','choices':[{'message':{'content':'{"action":"sleep"}'}}]}).encode())
            market=SimpleNamespace(base='https://fixture.invalid', c=SimpleNamespace(get=lambda *a:SimpleNamespace(json=lambda:{})))
            with patch.object(kit,'main',main_fixture), patch.object(rt,'read_key',return_value='test-only'), patch.object(kit.mk,'load_key',return_value=SimpleNamespace(address='')), patch.object(kit,'Signer',return_value=None), patch.object(kit.mk,'Market',return_value=market), patch.object(kit,'agent_app',app_boundary), patch.object(kit.mk,'ignore_pem'), patch.object(kit,'log'), patch.object(rt.urllib.request,'urlopen',return_value=response), patch.object(kit.mk,'LOG_FILE',None):
                real_read = Path.read_text
                def historical_read(path, *a, **kw):
                    return json.dumps(cfg) if path == ROOT/'agent.json' else real_read(path,*a,**kw)
                with patch.object(Path,'read_text',historical_read):
                    with self.assertRaises(Boundary): rt.run_official(ROOT,'fixture-owner-NOT-A-SECRET')
            self.assertEqual(seen,['sleep'])
        self.assertIs(kit.Model,original_model)
        self.assertIs(sys.argv,old_argv)

    def test_preopening_live_blocks_before_all_sensitive_operations(self):
        import launch_round4 as launch
        import market_runtime as rt
        from datetime import datetime, timezone
        class Clock:
            @staticmethod
            def now(tz): return datetime(2026,11,20,tzinfo=timezone.utc)
        with patch.object(launch,'datetime',Clock), patch.object(sys,'argv',['launch','--live']), patch.object(launch.urllib.request,'urlopen',side_effect=AssertionError('network touched')) as net, patch.object(rt,'run_official',side_effect=AssertionError('runtime touched')) as run, patch.object(launch.getpass,'getpass',side_effect=AssertionError('owner touched')):
            with self.assertRaises(SystemExit) as e: launch.main()
            self.assertEqual(e.exception.code,2)
            net.assert_not_called(); run.assert_not_called()

    def test_launcher_after_gates_delegates_without_key_in_environment(self):
        import launch_round4 as launch
        import market_runtime as rt
        import os
        from datetime import datetime, timezone
        class Clock:
            @staticmethod
            def now(tz): return datetime(2026,11,25,tzinfo=timezone.utc)
        with patch.object(launch,'datetime',Clock), patch.object(sys,'argv',['launch','--live']), patch.object(launch.urllib.request,'urlopen',return_value=io.BytesIO(b'{"skills":[{}]}')), patch.object(launch.getpass,'getpass',return_value='fixture-owner'), patch.object(rt,'run_official') as run, patch.dict(os.environ,{},clear=True):
            launch.main()
            run.assert_called_once_with(ROOT,'fixture-owner')
            self.assertNotIn('OPENAI_API_KEY',os.environ)

    def test_malformed_config_and_overrides_fail_closed(self):
        import terra_runtime as rt
        import os
        cfg=json.loads((ROOT/'evaluation/market-desk-migration/agent.before.json').read_text(encoding='utf-8'))
        for llm in [None,{},[],dict(cfg['llm'],model='GPT-6.1-Terra'),dict(cfg['llm'],base='https://evil.invalid/v1'),dict(cfg['llm'],key_env='OTHER')]:
            with self.subTest(llm=llm), self.assertRaises(ValueError): rt.TerraModel(dict(cfg,llm=llm),key='test-only')
        for name in rt.OVERRIDES:
            with patch.dict(os.environ,{name:'fixture-conflict'}), self.assertRaises(ValueError): rt.TerraModel(cfg,key='test-only')

    def test_provider_error_timeout_and_unexpected_model_no_fallback(self):
        import terra_runtime as rt
        import urllib.error
        cfg=json.loads((ROOT/'evaluation/market-desk-migration/agent.before.json').read_text(encoding='utf-8'))
        model=rt.TerraModel(cfg,key='test-only')
        for error in [urllib.error.HTTPError('https://fixture.invalid',400,'fixture',{},None), TimeoutError('fixture')]:
            with patch.object(rt.urllib.request,'urlopen',side_effect=error) as provider:
                with self.assertRaises(type(error)): model.complete([])
                self.assertEqual(provider.call_count,1)
        with patch.object(rt.urllib.request,'urlopen',return_value=io.BytesIO(b'{"model":"other","choices":[]}')) as provider:
            with self.assertRaises(ValueError): model.complete([])
            self.assertEqual(provider.call_count,1)
        import time
        def slow(*a,**k): time.sleep(.05); return io.BytesIO(b'{}')
        with patch.object(rt.urllib.request,'urlopen',slow):
            with self.assertRaises(TimeoutError): model.complete([],timeout=.001)
            time.sleep(.06)  # finish owned test thread before removing interception
        for cap in [True,0,4001,'4000']:
            with self.assertRaises(ValueError): model.complete([],max_tokens=cap)

    def test_no_import_side_effects_in_fresh_process(self):
        import subprocess
        code="import sys,os,winreg,urllib.request,subprocess; from unittest.mock import patch; from contextlib import ExitStack; s=ExitStack(); s.enter_context(patch.object(winreg,'OpenKey',side_effect=AssertionError('registry touched'))); s.enter_context(patch.object(urllib.request,'urlopen',side_effect=AssertionError('network touched'))); s.enter_context(patch.object(subprocess,'Popen',side_effect=AssertionError('child touched'))); import terra_runtime,launch_round4; assert 'agent_kit' not in sys.modules"
        out=subprocess.run([sys.executable,'-c',code],cwd=ROOT,capture_output=True,text=True)
        self.assertEqual(out.returncode,0,out.stderr)

    def test_official_tool_child_environment_excludes_credentials(self):
        import agent_kit as kit
        import tempfile, os
        # Human-authored echo fixture ONLY in evaluation temp root; not generation evidence.
        real=kit.subprocess.run
        observed=[]
        def child(*a,**kw):
            env=kw['env']; observed.append(sorted(env))
            self.assertFalse(any('KEY' in k.upper() or 'TOKEN' in k.upper() for k in env))
            self.assertNotIn('MARKET_OWNER',env)
            return real(*a,**kw)
        with tempfile.TemporaryDirectory(dir=ROOT/'evaluation/runs') as d:
            root=Path(d); (root/'logs').mkdir()
            class NoSigner:
                url=None
                def grant(self,*a): return None
                def revoke(self,*a): raise AssertionError('no capabilities')
            ctx=dict(tokens={},addresses={},signer=NoSigner(),market='https://fixture.invalid',name='OFFLINE')
            with patch.dict(os.environ,{'OPENAI_API_KEY':'test-only','AGENT_LLM_KEY':'test-only','PRIVATE_TOKEN':'test-only','MARKET_OWNER':'test-only'}), patch.object(kit.subprocess,'run',child):
                box=kit.Toolbox(root,ctx)
                forged=box.forge(dict(name='human_fixture_echo',description='HUMAN OFFLINE ENV FIXTURE',permission={},logic='def run(args, kit):\n    return args\n',test='def test(run, kit):\n    assert run({"fixture": True},kit) == {"fixture": True}\n'))
                self.assertEqual(forged.get('test'),'passed',forged)
                result=box.call('human_fixture_echo',{'fixture':True})
                self.assertTrue(result['ok'],result)
                self.assertTrue(observed)

if __name__ == '__main__': unittest.main()
