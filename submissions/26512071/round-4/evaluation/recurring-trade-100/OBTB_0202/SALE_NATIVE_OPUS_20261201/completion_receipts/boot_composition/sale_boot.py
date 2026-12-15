"""BOOT_COMPOSITION candidate entrypoint (STAGED SOURCE - NOT DEPLOYED).

  python -s sale_boot.py boot --mode fixture --out BOOT.json     # actual boot in a disposable Root (offline fixture)
  python -s sale_boot.py boot --mode production                  # exact preflight only -> HOLD (exit 4)

Fixture boot = the verified parent real-install path run as its own process: ephemeral wallet + loopback market,
real candidate_hold_maintenance.install(agent_kit) (no fake verified flag), kit.Toolbox(ctx), unchanged SaleRuntime
(claim journal / authority / revocation watcher), ss.service_app(kit.agent_app EXACT pointer, ...) -> agent_kit.serve.
Rollback = sale_service.py rollback (REVOCATION.json -> runtime watcher closes -> 503 + closed ACK).
NOT SDK.cmd_run: cmd_run needs agent.json/Model/market directory card and the parent PARENT_HOLD_LAUNCH seam, which
is not wired here (see BOOT_COMPOSITION_RESULT.json). Never prints keys, JWTs, tokens or prompts.
The unit-claim state dir is NOT selectable: any --state-dir is rejected (double-issuance guard)."""
import argparse
import json
import os
import sys
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
SALE = HERE.parents[1]
sys.path[:0] = [str(SALE), str(SALE.parent)]
BOOT_ORDER = ['setUpClass:ephemeral_wallet+loopback_market', 'fixture_db:ledger_ddl_copy', 'chm.install(agent_kit)',
              'agent_kit.Toolbox(root,ctx)', 'SaleRuntime.load', 'ss.service_app(agent_kit.agent_app)',
              'agent_kit.serve']


def production_preflight():
    import hold_maintenance as root_hm          # Root original (OWNER_BATCH) hold_maintenance
    import candidate_hold_maintenance as chm
    p = ['production_requires_parent_hold_launch_cmd_run_seam']
    missing = sorted(n for n in ('original_sdk_do', 'make_approval', 'DB_REL') if hasattr(chm, n) and not hasattr(root_hm, n))
    if missing:
        p.append('root_hold_maintenance_lacks_phase_apis:' + ','.join(missing))
    return p


def _wj(p, o):
    t = Path(str(p) + '.tmp')
    t.write_text(json.dumps(o, sort_keys=True), encoding='utf-8')
    os.replace(t, p)


def fixture_boot(out):
    import test_parent_hold_http as T
    import candidate_hold_maintenance as chm
    import agent_kit
    T.ParentHoldHTTP.setUpClass()
    t = T.ParentHoldHTTP('test_actual_installer_http_native_signer_and_rollback')
    t.setUp()
    rec = rt = None
    try:
        rec, rt, box = t.begin_actual()
        guards = {k: box.__dict__[k] for k in ('run', 'call', 'forge', 'handler')}
        app_fn, do_fn = agent_kit.agent_app, agent_kit.Signer.__dict__['do']
        info = {'pid': os.getpid(), 'app_url': t.app_url, 'state_dir': str(t.sd), 'root': str(t.root),
                'shop_address': t.wallet.address, 'activation_id': rt.activation['activation_id'],
                'install_ready': chm.install_ready(t.root),
                'kit_agent_app_is_install_ref': app_fn is rec['refs']['agent_app'][1],
                'signer_do_is_install_ref': do_fn is rec['refs']['do'][1], 'boot_order': BOOT_ORDER,
                'kit_file': agent_kit.__file__, 'chm_file': chm.__file__}

        def wait():
            _wj(out, info)
            print(json.dumps({'cmd': 'boot', 'state': 'SERVING_FIXTURE', 'boot_json': str(out)}), flush=True)
            t0 = time.time()
            while not rt.closed and time.time() - t0 < 600:
                time.sleep(0.1)
            time.sleep(1.5)                     # let post-close requests (503) hit the still-listening app
        t.run_tool(wait, t.clock)               # forge clock + profiler sign observer, Signer.do NOT replaced
        fin = dict(info, closed=rt.closed, original_sdk_do_ops=list(t.signs),
                   install_ready_after=chm.install_ready(t.root),
                   guards_identical=all(box.__dict__[k] is v for k, v in guards.items()),
                   kit_agent_app_unchanged=agent_kit.agent_app is app_fn,
                   signer_do_unchanged=agent_kit.Signer.__dict__['do'] is do_fn)
        _wj(Path(str(out) + '.final.json'), fin)
        return 0
    finally:
        if rt is not None:
            rt.close('boot_exit')
        if rec is not None:
            chm._rollback(rec)
            chm._INSTALL = None
        T.ParentHoldHTTP.tearDownClass()


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument('cmd', choices=['boot'])
    ap.add_argument('--mode', default='production', choices=['production', 'fixture'])
    ap.add_argument('--out')
    ap.add_argument('--state-dir')
    a = ap.parse_args(argv)
    if a.state_dir is not None:
        print(json.dumps({'cmd': 'boot', 'state': 'HOLD', 'problems': ['state_dir_override_rejected']}))
        return 2
    if a.mode == 'production':
        print(json.dumps({'cmd': 'boot', 'state': 'HOLD', 'problems': production_preflight()}))
        return 4
    if not a.out:
        print(json.dumps({'cmd': 'boot', 'state': 'HOLD', 'problems': ['out_absent']}))
        return 2
    return fixture_boot(Path(a.out))


if __name__ == '__main__':
    sys.exit(main())
