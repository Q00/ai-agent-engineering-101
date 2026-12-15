"""Student startup wiring for the official v5.1 market model desk.
No personal provider, credential loader, proxy/auth implementation or fallback.
"""
from contextlib import contextmanager
import json
import os
from pathlib import Path
import re
import sys


REJECTION_REASONS = ('not_on_class_list', 'agent_not_alive', 'not_the_kit')


def describe(agent):
    if agent.get('llm') != {'base': 'market'}:
        raise ValueError('Market desk requires llm={"base":"market"}; no personal provider fallback')
    if os.environ.get('AGENT_LLM_BASE') not in (None, '', 'market'):
        raise ValueError('Conflicting AGENT_LLM_BASE; market desk required, no fallback')
    return dict(adapter='official agent_kit.Model', base='market', effective_model='server-selected',
                auth='fresh official join context per call', personal_api_key=False, fallback=False)


@contextmanager
def installed(kit, bootstrap=None):
    """Keep official Model and Mind behavior, injecting only the supported goal,
    the student operational-memory observation/context wrappers and the gas
    budget guard (an owned Signer subclass; pay stays official kit.pay/maroo.pay)."""
    import gas_budget_guard
    import ops_memory
    original_model, original_mind, original_toolbox = kit.Model, kit.Mind, kit.Toolbox
    original_signer = kit.Signer
    memory_mind, memory_toolbox = ops_memory.wrap(kit, original_mind, original_toolbox)
    class MarketModel(original_model):
        def __init__(self, agent, market=None, ctx=None):
            describe(agent)
            if not market or ctx is None:
                raise ValueError('Official market join context required; no fallback')
            super().__init__(agent, market, ctx)

        def complete(self, *args, **kwargs):
            try:
                return super().complete(*args, **kwargs)
            except OSError as exc:
                # Official transport/auth remains intact; do not echo arbitrary
                # server bodies, tokens or request URLs into runtime logs.
                text = str(exc)
                reason = next((r for r in REJECTION_REASONS if re.search(r'\b'+r+r'\b', text)), 'model_desk_request_failed')
                status = re.match(r'HTTP (\d{3}):', text)
                prefix = 'HTTP '+status[1]+': ' if status else ''
                raise OSError(prefix+reason+'; no provider fallback') from None
    kit.Model, kit.Mind, kit.Toolbox = MarketModel, memory_mind, memory_toolbox
    if bootstrap is not None:
        class ProfileMind(memory_mind):
            def __init__(self, root, agent, model, toolbox, ctx, roles):
                configured = dict(agent, goal=agent['goal']+'\n\n'+bootstrap['text'])
                super().__init__(root, configured, model, toolbox, ctx, roles)
        kit.Mind = ProfileMind
    class GuardMind(kit.Mind):
        def context(self, events):
            return super().context(events)+'\n\n'+gas_budget_guard.GUARD_NOTE
    kit.Mind, kit.Signer = GuardMind, gas_budget_guard.guarded_signer(original_signer)
    try:
        yield
    finally:
        kit.Model, kit.Mind, kit.Toolbox = original_model, original_mind, original_toolbox
        kit.Signer = original_signer


def run_official(root, claim):
    """Official main/cmd_run with hidden in-memory owner input; shop-only default."""
    root = Path(root).resolve()
    agent = json.loads((root/'agent.json').read_text(encoding='utf-8'))
    describe(agent)
    import strategy_bootstrap
    bootstrap = strategy_bootstrap.load(root, agent)
    kit_path = root.parents[2]/'scripts/round4'
    old_path, old_argv = sys.path[:], sys.argv
    try:
        sys.path.insert(0, str(kit_path))
        import agent_kit
        if Path(agent_kit.__file__).resolve() != (kit_path/'agent_kit.py').resolve():
            raise ValueError('Unexpected official kit import path')
        sys.argv = [str(kit_path/'agent_kit.py'), 'run', '--dir', str(root),
                    '--market', 'https://market.ourolabs.ai', '--name', 'kimchyoungman',
                    '--owner', claim, '--tunnel', '--port', '18940', '--app', '18840', '--app-tunnel']
        import forge_utf8_runtime
        with installed(agent_kit, bootstrap), forge_utf8_runtime.installed(agent_kit):
            agent_kit.main()
    finally:
        sys.argv, sys.path[:] = old_argv, old_path
