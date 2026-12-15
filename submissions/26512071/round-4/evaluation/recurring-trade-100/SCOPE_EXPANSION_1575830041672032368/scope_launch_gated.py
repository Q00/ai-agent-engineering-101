"""Scope-amendment gated launcher (SOURCE ONLY; not installed, not run live by engineering).

Same hook shape as FORGE_ONCE_1575716834458468373/launch_gated.py (unchanged, its gate stays exhausted): runs the
ORIGINAL evaluation/forum-engagement-claude/activate.py via runpy with kit.cmd_run hooked so scope_forge_gate is
installed after market_runtime.installed / forge_utf8_runtime.installed are active.

  scope_launch_gated.py --preflight                       imports + hook validation, TEST gate under ./tmp, no network
  scope_launch_gated.py --run --parent-accepted <file>    PARENT ONLY. <file> must be an accepted
                                                          scope-generation-launch-v1 record bound to this file's
                                                          and scope_forge_gate.py's sha256. Generation has zero
                                                          monetary authority (run of the tool stays pin-blocked).
Never passes --preview to activate.py. Does not stop/restart any existing actor: the parent decides when to launch.
"""
import hashlib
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
MARKER_FILE = TASK / 'logs' / 'scope_gate_marker.json'
sys.path[:0] = [str(TASK), str(ROOT), str(KIT)]
import scope_forge_gate as gate_mod  # noqa: E402


def env_report():
    pp = os.environ.get('PYTHONPATH', '')
    bad = sorted(m for m, mod in list(sys.modules.items())
                 if 'hermes' in str(getattr(mod, '__file__', '') or '').lower())
    return {'executable': sys.executable, 'version': sys.version.split()[0],
            'pythonpath': pp.split(os.pathsep) if pp else [],
            'pythonpath_ok': [Path(p).resolve() for p in pp.split(os.pathsep) if p] == [ROOT.resolve(), KIT.resolve()],
            'hermes_modules': bad, 'no_user_site': bool(sys.flags.no_user_site)}


def install_hook(kit, gate, marker_file, after=None):
    if getattr(kit.cmd_run, 'scope_forge_gate_hook', False):
        raise RuntimeError('scope forge gate hook already installed')
    original = kit.cmd_run

    def gated_cmd_run(a):
        import forge_utf8_runtime
        installed = kit.Toolbox
        checks = {
            'toolbox_is_desk': installed.__qualname__ == 'installed.<locals>.DeskToolbox'
            and installed.__module__ == 'market_runtime',
            'toolbox_subclasses_sdk': any(c.__module__ == 'agent_kit' and c.__qualname__ == 'Toolbox'
                                          for c in installed.__mro__),
            'signer_installed': kit.Signer.__qualname__ == 'signer.<locals>.RecurringSigner',
            'utf8_runner_installed': isinstance(kit.subprocess, forge_utf8_runtime._RunnerUtf8),
            'forge_defined_only_on_sdk': [c.__qualname__ for c in installed.__mro__ if 'forge' in vars(c)] == ['Toolbox'],
        }
        if not all(checks.values()):
            raise SystemExit('scope forge gate: installed runtime shape mismatch, refusing: %r' % checks)
        gated = gate_mod.gated_toolbox(installed, gate)
        kit.Toolbox = gated
        rec = {'marker': gate_mod.MARKER, 'at': time.time(), 'pid': os.getpid(), 'checks': checks,
               'gate_config_kind': gate.cfg.kind, 'gate_status': gate.status(), 'toolbox_class': gated.__qualname__,
               'signer_class': kit.Signer.__qualname__, 'argv_cmd': getattr(a, 'cmd', None), 'env': env_report()}
        marker_file.parent.mkdir(parents=True, exist_ok=True)
        marker_file.write_text(json.dumps(rec, indent=1, default=str), encoding='utf-8')
        print('SCOPE_FORGE_GATE_INSTALLED ' + gate_mod.MARKER, flush=True)
        try:
            return (after or original)(a)
        finally:
            kit.Toolbox = installed
    gated_cmd_run.scope_forge_gate_hook = True
    kit.cmd_run = gated_cmd_run
    return gated_cmd_run


def preflight():
    import agent_kit as kit
    assert Path(kit.__file__).resolve() == (KIT / 'agent_kit.py').resolve()
    import market_runtime, strategy_bootstrap, forge_utf8_runtime  # noqa: E401
    tmp = TASK / 'tmp' / ('preflight-%d' % time.time_ns())
    gate = gate_mod.Gate(gate_mod.test_config(tmp))
    seen = {}

    def probe(a):
        seen['toolbox'], seen['cmd'] = kit.Toolbox, a.cmd
    agent = json.loads((ROOT / 'agent.json').read_text(encoding='utf-8'))
    bootstrap = strategy_bootstrap.load(ROOT, agent)
    original, argv = kit.cmd_run, sys.argv
    install_hook(kit, gate, tmp / 'marker.json', after=probe)
    sys.argv = [str(KIT / 'agent_kit.py'), 'run', '--dir', str(tmp), '--market', 'https://x.invalid', '--name',
                'preflight']
    try:
        with market_runtime.installed(kit, bootstrap), forge_utf8_runtime.installed(kit):
            kit.main()
    finally:
        sys.argv, kit.cmd_run = argv, original
    marker = json.loads((tmp / 'marker.json').read_text(encoding='utf-8'))
    out = {'preflight': True, 'env': env_report(), 'hook_reached': seen.get('cmd') == 'run',
           'gated_class': seen['toolbox'].__qualname__, 'gated_forge_overridden': 'forge' in vars(seen['toolbox']),
           'restored_after': kit.Toolbox.__qualname__, 'checks': marker['checks'], 'test_state': str(tmp),
           'live_gate_status': gate_mod.Gate(gate_mod.LIVE).status()}
    out['ok'] = out['hook_reached'] and all(out['checks'].values()) and out['restored_after'] == 'Toolbox'
    print(json.dumps(out, indent=1))
    return 0 if out['ok'] else 1


def run(accept_path):
    try:
        a = json.loads(Path(accept_path).read_text(encoding='utf-8'))
    except (OSError, ValueError):
        raise SystemExit('refused: parent launch acceptance unreadable')
    want = {'launcher_sha256': hashlib.sha256(Path(__file__).read_bytes()).hexdigest(),
            'gate_sha256': gate_mod.sha_file(Path(gate_mod.__file__))}
    if not (isinstance(a, dict) and a.get('schema') == 'scope-generation-launch-v1' and a.get('accepted') is True
            and a.get('marker') == gate_mod.MARKER and all(a.get(k) == v for k, v in want.items())):
        raise SystemExit('refused: parent launch acceptance missing/not bound to these exact sources')
    if '--preview' in sys.argv:
        raise SystemExit('refused: --preview overwrites live generation.json')
    env = env_report()
    if not env['pythonpath_ok'] or env['hermes_modules'] or not env['no_user_site']:
        raise SystemExit('refused: unclean python environment %r' % env)
    import agent_kit as kit
    assert Path(kit.__file__).resolve() == (KIT / 'agent_kit.py').resolve()
    install_hook(kit, gate_mod.Gate(gate_mod.LIVE), MARKER_FILE)
    sys.argv = [str(ACTIVATE)]
    runpy.run_path(str(ACTIVATE), run_name='__main__')


if __name__ == '__main__':
    if sys.argv[1:] == ['--preflight']:
        sys.exit(preflight())
    if len(sys.argv) == 4 and sys.argv[1:3] == ['--run', '--parent-accepted']:
        run(sys.argv[3])
        sys.exit(0)
    sys.exit('usage: scope_launch_gated.py --preflight | --run --parent-accepted <file>')
