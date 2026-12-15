"""Student-owned Terra compatibility layer; official kit files stay read-only.
No import-time kit, credential, network, wallet or process work.
Plain JSON Mind actions, not native API tool calling. No provider/model fallback.
"""
from contextlib import contextmanager
import json
import os
from pathlib import Path
import sys
import threading
import urllib.request

MODEL = 'gpt-6.1-terra'
BASE = 'https://api.openai.com/v1'
KEY_ENV = 'OPENAI_API_KEY'
OVERRIDES = ('AGENT_LLM_BASE', 'AGENT_LLM_MODEL', 'AGENT_LLM_KEY', 'OPENROUTER_API_KEY')


def describe(agent):
    cfg = agent.get('llm')
    if not isinstance(cfg, dict) or cfg != dict(base=BASE, model=MODEL, key_env=KEY_ENV):
        raise ValueError('Terra requires exact OpenAI base/model/key_env configuration; no fallback')
    if any(os.environ.get(k) for k in OVERRIDES):
        raise ValueError('Conflicting provider/model environment override; remove privately, no fallback')
    return dict(adapter='terra_runtime.TerraModel', effective_model=MODEL, base=BASE,
                key_env=KEY_ENV, parameter_mapping='max_tokens -> max_completion_tokens (1..4000)',
                reasoning_effort='none', native_chat_tools=False, fallback=False)


def read_key():
    key = os.environ.get(KEY_ENV)
    if not key:
        import winreg
        try:
            with winreg.OpenKey(winreg.HKEY_CURRENT_USER, 'Environment') as reg:
                key = winreg.QueryValueEx(reg, KEY_ENV)[0]
        except OSError:
            raise ValueError('OPENAI_API_KEY absent; configure privately, never paste into chat') from None
    if not isinstance(key, str) or not key.strip():
        raise ValueError('OPENAI_API_KEY absent or malformed')
    return key


class TerraModel:
    def __init__(self, agent, market=None, ctx=None, *, key=None):
        # v5.1 passes market/ctx for its optional model desk. Terra never uses
        # that desk or role tokens: exact provider validation remains mandatory.
        describe(agent)
        self.base, self.model = BASE, MODEL
        self.key = read_key() if key is None else key
        if not isinstance(self.key, str) or not self.key.strip():
            raise ValueError('OPENAI_API_KEY absent or malformed')

    def complete(self, messages, max_tokens=4000, timeout=180):
        if type(max_tokens) is not int or not 1 <= max_tokens <= 4000:
            raise ValueError('completion token cap must be integer 1..4000')
        if type(timeout) not in (int, float) or not 0 < timeout <= 180:
            raise ValueError('timeout must be positive and <=180 seconds')
        body = dict(model=self.model, messages=messages, max_completion_tokens=max_tokens,
                    reasoning_effort='none')
        req = urllib.request.Request(self.base+'/chat/completions', data=json.dumps(body).encode(),
              headers={'authorization':'Bearer '+self.key, 'content-type':'application/json'})
        box = {}
        def call():
            try:
                with urllib.request.urlopen(req, timeout=min(timeout,60)) as response:
                    box['out'] = json.load(response)
            except Exception as exc:
                box['error'] = exc
        thread = threading.Thread(target=call, daemon=True)
        thread.start()
        thread.join(timeout)
        if thread.is_alive():
            # Like the official kit, bounds the caller, not remote billing/cancellation.
            raise TimeoutError('Terra completion deadline exceeded; remote outcome unknown')
        if 'error' in box:
            raise box['error']
        out = box['out']
        if out.get('model') != MODEL:
            raise ValueError('Unexpected returned model; no fallback permitted')
        content = out['choices'][0]['message'].get('content')
        if not isinstance(content, str) or not content.strip():
            raise ValueError('Terra returned no text action')
        return content


@contextmanager
def installed(kit, bootstrap=None):
    """Scoped constructors only; inherit the official context/run_once/loop unchanged."""
    original, original_mind = kit.Model, kit.Mind
    kit.Model = TerraModel
    if bootstrap is not None:
        # Official context reads goal on every run; never touch notes/card/tool files.
        # A fresh config copy prevents accumulating instructions across instances.
        class ProfileMind(original_mind):
            def __init__(self, root, agent, model, toolbox, ctx, roles):
                configured = dict(agent, goal=agent['goal']+'\n\n'+bootstrap['text'])
                super().__init__(root, configured, model, toolbox, ctx, roles)
        kit.Mind = ProfileMind
    try:
        yield
    finally:
        kit.Model, kit.Mind = original, original_mind


def run_official(root, claim):
    """Called only after launch_round4 opening + directory gates and hidden owner input.
    Uses actual official main -> cmd_run -> Model -> Toolbox -> Mind. No kit fork.
    """
    root = Path(root).resolve()
    agent = json.loads((root/'agent.json').read_text(encoding='utf-8'))
    describe(agent)
    import strategy_bootstrap
    bootstrap = strategy_bootstrap.load(root, agent)
    kit_path = root.parents[2]/'scripts/round4'
    old_path, old_argv = sys.path[:], sys.argv
    try:
        sys.path.insert(0,str(kit_path))
        import agent_kit
        if Path(agent_kit.__file__).resolve() != (kit_path/'agent_kit.py').resolve():
            raise ValueError('Unexpected official kit import path')
        sys.argv = [str(kit_path/'agent_kit.py'),'run','--dir',str(root),'--market','https://market.ourolabs.ai',
                    '--name','kimchyoungman','--owner',claim,'--tunnel','--port','18940',
                    '--app','18840','--app-tunnel']
        with installed(agent_kit, bootstrap):
            agent_kit.main()
    finally:
        sys.argv, sys.path[:] = old_argv, old_path
