"""Gated launcher: runs the ORIGINAL evaluation/forum-engagement-claude/activate.py unchanged via runpy, with the
official kit.cmd_run hooked so the forge gate is installed immediately before cmd_run starts, i.e. AFTER
market_runtime.installed and forge_utf8_runtime.installed are active (they cannot overwrite it).

  launch_gated.py --preflight   imports + hook validation only (TEST gate config under TASK/tmp; no activate,
                                no network, no generation.json write, no live gate state)
  launch_gated.py --run         parent-only: the actual actor (activate.py writes its generation.json as always)
Never passes --preview to activate.py.
"""
import json
import os
import runpy
import sys
import time
from pathlib import Path

TASK = Path(__file__).resolve().parent
ROOT = TASK.parents[2]
KIT = ROOT.parents[2] / 'scripts/round4'
ACTIVATE = ROOT / 'evaluation/forum-engagement-claude/activate.py'
MARKER_FILE = TASK / 'logs' / 'gate_marker.json'
sys.path[:0] = [str(TASK), str(ROOT), str(KIT)]
import forge_gate  # noqa: E402


def env_report():
    pp = os.environ.get('PYTHONPATH', '')
    bad = sorted(m for m, mod in list(sys.modules.items())
                 if 'hermes' in str(getattr(mod, '__file__', '') or '').lower())
    return {'executable': sys.executable, 'version': sys.version.split()[0], 'pythonpath': pp.split(os.pathsep) if pp else [],
            'pythonpath_ok': [Path(p).resolve() for p in pp.split(os.pathsep) if p] == [ROOT.resolve(), KIT.resolve()],
            'hermes_modules': bad, 'sitecustomize': getattr(sys.modules.get('sitecustomize'), '__file__', None),
            'no_user_site': bool(sys.flags.no_user_site)}


def install_hook(kit, gate, marker_file, after=None):
    """Wraps kit.cmd_run (looked up by name in kit.main at call time). Idempotent refusal: installs once."""
    if getattr(kit.cmd_run, 'forge_gate_hook', False):
        raise RuntimeError('forge gate hook already installed')
    original = kit.cmd_run

    def gated_cmd_run(a):
        import market_runtime
        import forge_utf8_runtime
        installed = kit.Toolbox
        checks = {
            'toolbox_is_desk': installed.__qualname__ == 'installed.<locals>.DeskToolbox' and installed.__module__ == 'market_runtime',
            'toolbox_subclasses_sdk': any(c.__module__ == 'agent_kit' and c.__qualname__ == 'Toolbox' for c in installed.__mro__),
            'signer_installed': kit.Signer.__qualname__ == 'signer.<locals>.RecurringSigner',
            'utf8_runner_installed': isinstance(kit.subprocess, forge_utf8_runtime._RunnerUtf8),
            'forge_defined_only_on_sdk': [c.__qualname__ for c in installed.__mro__ if 'forge' in vars(c)] == ['Toolbox'],
        }
        if not all(checks.values()):
            raise SystemExit('forge gate: installed runtime shape mismatch, refusing to start: %r' % checks)
        gated = forge_gate.gated_toolbox(installed, gate)
        kit.Toolbox = gated
        rec = {'marker': forge_gate.MARKER, 'at': time.time(), 'pid': os.getpid(), 'checks': checks,
               'gate_config_kind': gate.cfg.kind, 'gate_state_dir': str(gate.cfg.state), 'gate_status': gate.status(),
               'toolbox_class': gated.__qualname__, 'toolbox_mro': [c.__module__ + ':' + c.__qualname__ for c in gated.__mro__],
               'signer_class': kit.Signer.__qualname__, 'signer_mro': [c.__qualname__ for c in kit.Signer.__mro__],
               'subprocess': type(kit.subprocess).__qualname__, 'argv_cmd': getattr(a, 'cmd', None), 'env': env_report()}
        marker_file.parent.mkdir(parents=True, exist_ok=True)
        marker_file.write_text(json.dumps(rec, indent=1, default=str), encoding='utf-8')
        print('FORGE_GATE_INSTALLED ' + forge_gate.MARKER, flush=True)
        try:
            return (after or original)(a)
        finally:
            kit.Toolbox = installed
    gated_cmd_run.forge_gate_hook = True
    kit.cmd_run = gated_cmd_run
    return gated_cmd_run


def preflight():
    import agent_kit as kit
    assert Path(kit.__file__).resolve() == (KIT / 'agent_kit.py').resolve()
    import customer_desk, market_runtime, strategy_bootstrap, forge_utf8_runtime, gas_budget_guard, recurring_trade_runtime  # noqa
    sys.path.insert(0, str(ROOT / 'evaluation/public-recovery-claude'))
    import transport  # noqa: F401  (import only; no network)
    import miniapp  # noqa: F401
    tmp = TASK / 'tmp' / ('preflight-%d' % time.time_ns())
    gate = forge_gate.Gate(forge_gate.test_config(tmp))
    seen = {}

    def probe(a):
        seen['toolbox'] = kit.Toolbox
        seen['cmd'] = a.cmd
    agent = json.loads((ROOT / 'agent.json').read_text(encoding='utf-8'))
    bootstrap = strategy_bootstrap.load(ROOT, agent)
    original = kit.cmd_run
    install_hook(kit, gate, tmp / 'marker.json', after=probe)
    argv = sys.argv
    sys.argv = [str(KIT / 'agent_kit.py'), 'run', '--dir', str(tmp), '--market', 'https://x.invalid', '--name', 'preflight']
    try:
        with market_runtime.installed(kit, bootstrap), forge_utf8_runtime.installed(kit):
            kit.main()                          # official main -> hooked cmd_run -> probe (no SDK run body)
    finally:
        sys.argv, kit.cmd_run = argv, original
    marker = json.loads((tmp / 'marker.json').read_text(encoding='utf-8'))
    out = {'preflight': True, 'env': env_report(), 'hook_reached': seen.get('cmd') == 'run',
           'gated_class': seen['toolbox'].__qualname__, 'gated_forge_overridden': 'forge' in vars(seen['toolbox']),
           'restored_after': kit.Toolbox.__qualname__, 'checks': marker['checks'], 'test_state': str(tmp)}
    out['ok'] = out['hook_reached'] and all(out['checks'].values()) and out['env']['pythonpath_ok'] \
        and not out['env']['hermes_modules'] and out['restored_after'] == 'Toolbox'
    print(json.dumps(out, indent=1))
    return 0 if out['ok'] else 1


def run():
    if '--preview' in sys.argv:
        raise SystemExit('refused: --preview overwrites live generation.json')
    env = env_report()
    if not env['pythonpath_ok'] or env['hermes_modules'] or not env['no_user_site']:
        raise SystemExit('refused: unclean python environment %r' % env)
    import agent_kit as kit
    assert Path(kit.__file__).resolve() == (KIT / 'agent_kit.py').resolve()
    install_hook(kit, forge_gate.Gate(forge_gate.LIVE), MARKER_FILE)
    sys.argv = [str(ACTIVATE)]
    runpy.run_path(str(ACTIVATE), run_name='__main__')


if __name__ == '__main__':
    if sys.argv[1:] == ['--preflight']:
        sys.exit(preflight())
    if sys.argv[1:] == ['--run']:
        run()
        sys.exit(0)
    sys.exit('usage: launch_gated.py --preflight | --run')
