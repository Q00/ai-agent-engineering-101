"""Bootstrap batch CLI. Read-only probes only; no market financial writes.

Usage:
    python batch_cli.py --check     # verify authority, balance, catalog, inventory
    python batch_cli.py --facts     # read-only demand/catalog/price facts
    python batch_cli.py --status    # ledger status
    python batch_cli.py --request   # send one authenticated operator decision request (read-only msg)
    python batch_cli.py --capture   # poll for response to the same request
    python batch_cli.py --prepare-decision          # fixed facts + public catalog GET + 188 observations -> owned snapshot
    python batch_cli.py --decide                    # local owned decision RPC on the running server (once per snapshot)
    python batch_cli.py --decision-status           # offline: owned dir states/captures, manifest, approvals
    python batch_cli.py --execute --nonce od-...    # gated: parent execute approval bound to source/capture/nonce/lease
"""
import argparse
import hashlib
import json
import sys
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]

sys.path[:0] = [str(HERE), str(ROOT)]
import batch_capture as bc  # noqa: E402
import decision_transport_launch as dt  # noqa: E402

DB_PATH = ROOT / '.kit' / 'recurring_trade_100_v1.sqlite3'
DEMAND_SUMMARY = HERE / 'PARENT_DEMAND_SUMMARY.json'
REQUEST_STATE_FILE = HERE / 'BOOTSTRAP_REQUEST_STATE.json'
RECEIPT_FILE = HERE / 'BOOTSTRAP_CAPTURE_RECEIPT.json'
KNOWN_READY_SKUS = ['Ge7c7a1f6', 'Gee21123c', 'Gfb75cab6', 'G02f9f99c']


def _load_request_state():
    if REQUEST_STATE_FILE.exists():
        return json.loads(REQUEST_STATE_FILE.read_text(encoding='utf-8'))
    return None


def _save_request_state(state):
    REQUEST_STATE_FILE.write_text(json.dumps(state, indent=2, ensure_ascii=False) + '\n', encoding='utf-8')


def sdk_bootstrap():
    """Actual SDK initialization, existing wallet only, zero grants/signatures/join."""
    result = {'ok': False, 'authenticated_ctx_loaded': False, 'observed_at': time.time()}
    signer = None
    try:
        sdk = ROOT.parents[2] / 'scripts/round4'
        sys.path.insert(0, str(sdk))
        import agent_kit
        import maroo
        import native_transport as nt
        existing = ROOT / 'shop_wallet.key'
        if not existing.is_file():
            raise FileNotFoundError('existing identity absent; creation prohibited')
        wallet = maroo.Wallet.load(existing)
        result['identity_exists'] = True
        cls = nt.batch_signer(agent_kit.Signer, DB_PATH)
        signer = cls({'shop': wallet}, ROOT)
        result['actual_signer_initialized'] = isinstance(signer, agent_kit.Signer)
        result['signer_capability_count'] = len(signer.caps)
        result['signer_ledger_matches'] = str(signer.batch_ledger.db_path) == str(DB_PATH)
        result['wallet_balance_wei'] = str(maroo.balance(wallet.address))
        result['wallet_balance_observed_at'] = time.time()
        result['sdk_has_Identity'] = hasattr(agent_kit, 'Identity')
        result['sdk_has_APIClient'] = hasattr(agent_kit, 'APIClient')
        result['blocker'] = 'SDK_ctx_tokens_only_live_Market.join; no_saved_ctx_loader; rejoin_not_authorized'
    except Exception as exc:
        result['error_class'] = type(exc).__name__
    finally:
        if signer is not None:
            signer.http.shutdown()
            signer.http.server_close()
    return result


def cmd_check():
    """Verify original authority init, current wallet balance, active catalog, owned inventory."""
    results = {}
    results['sdk'] = sdk_bootstrap()
    print(json.dumps({'sdk': results['sdk']}, ensure_ascii=True))

    results['db_status'] = bc.probe_db_status(DB_PATH)
    results['demand'] = bc.probe_demand_summary()
    results['price_readiness'] = bc.probe_price_readiness()

    # catalog and inventory require live server
    results['catalog'] = bc.probe_catalog(None)
    results['inventory'] = bc.probe_inventory(None)

    all_ok = all(v.get('ok', False) for v in results.values() if isinstance(v, dict))
    results['all_checks_passed'] = all_ok

    if results['db_status'].get('ok'):
        db = results['db_status']
        print(f"DB: init_id={db['init_id'][:16]}..., remaining={db['remaining_tokrw']:.5f} tOKRW, "
              f"batch_installed={db['batch_installed']}")
    else:
        print(f"DB: {results['db_status'].get('error', 'unknown error')}")

    if results['catalog'].get('ok'):
        print(f"Catalog: {results['catalog']['sku_count']} SKUs")
    else:
        print(f"Catalog: UNAVAILABLE ({results['catalog'].get('error', 'server not running')})")

    if results['inventory'].get('ok'):
        print(f"Inventory: {results['inventory']['unit_count']} units")
    else:
        print(f"Inventory: UNAVAILABLE ({results['inventory'].get('error', 'server not running')})")

    if results['demand'].get('ok'):
        print(f"Demand: {results['demand']['observations']} observations")
    else:
        print(f"Demand: {results['demand'].get('error')}")

    if results['price_readiness'].get('ok'):
        pr = results['price_readiness']['sku_readiness']
        ready = [k for k, v in pr.items() if v]
        print(f"Price floors: {len(ready)} SKUs ready: {ready}")
    else:
        print(f"Price floors: {results['price_readiness'].get('error')}")

    return results


def cmd_facts():
    """Read-only facts from actual sources. No writes."""
    facts = {}
    facts['db'] = bc.probe_db_status(DB_PATH)
    facts['demand'] = bc.probe_demand_summary()
    facts['price_readiness'] = bc.probe_price_readiness()
    facts['known_ready_skus'] = KNOWN_READY_SKUS
    facts['timestamp'] = time.time()
    facts['demand_freshness'] = 'saved_parent_snapshot_not_fresh_recollection'
    facts['known_ready_skus_are_policy_restriction'] = False
    facts['catalog'] = bc.probe_catalog(None)
    print(json.dumps(facts, indent=2, ensure_ascii=False, default=str))
    return facts


def cmd_status():
    """Ledger status read-only."""
    st = bc.probe_db_status(DB_PATH)
    print(json.dumps(st, indent=2, ensure_ascii=False, default=str))
    return st


def cmd_request():
    """Do not submit an unbound request through the SDK's nonrecoverable chat route."""
    result = {'status': 'blocked', 'reason': 'trusted_operator_capture_bridge_not_installed',
              'sent': False, 'sdk_evidence': 'miniapp.post_chat sets Event.done on timeout; Mind.reply then rejects it'}
    print(json.dumps(result))
    return result


def cmd_capture():
    """No replay: installed SDK has no recoverable operator queue endpoint."""
    result = {'status': 'pending_unrecoverable', 'captured': False,
              'reason': 'miniapp_timeout_sets_Event_done; Mind.reply_rejects_late_reply; no_queue_API'}
    print(json.dumps(result))
    return result


def _rpc(method, op, body=None, port=None, timeout=None):
    """Local owned decision RPC. The app key is sent as the app cookie only; it is never printed."""
    import urllib.error
    import urllib.request
    key = dt.read_app_key()
    if not key:
        return 0, {'ok': False, 'error': 'app_key_unavailable'}
    port = port or int(dt.os.environ.get('OWNED_DECISION_APP_PORT', '18840'))
    data = None if body is None else json.dumps(body).encode()
    req = urllib.request.Request(f'http://127.0.0.1:{port}{dt.PREFIX}{op}', data=data, method=method,
                                 headers={'Cookie': 'miniapp_access=' + key, 'X-Owner-Decision': '1',
                                          'Content-Type': 'application/json'})
    try:
        with urllib.request.urlopen(req, timeout=timeout or dt.HTTP_WAIT_S) as r:
            return r.status, json.load(r)
    except urllib.error.HTTPError as e:
        try:
            return e.code, json.loads(e.read(4000))
        except ValueError:
            return e.code, {'ok': False, 'error': 'non_json_error'}
    except OSError as e:          # includes wait timeout: NOT retried; the server state file records the outcome
        return 0, {'ok': False, 'error': 'rpc_unreachable_or_wait_timeout_no_retry', 'error_class': type(e).__name__}


CATALOG_SOURCE = HERE / 'MAIN_PUBLIC_SOURCE_SNAPSHOT_1795792560.json'
BUYER_POSTS_SOURCE = HERE / 'MAIN_CURRENT_BUYER_POSTS_1795792582.json'


def cmd_prepare_decision(now=None):
    """Server-fixed snapshot from the FIXED parent files (5629 catalog, 185 buyer posts; forum cursor != ledger
    cursor). Byte-exact copies; no network, no keyword demand selection."""
    now = now or time.time()
    catalog_raw, demand_raw = CATALOG_SOURCE.read_bytes(), BUYER_POSTS_SOURCE.read_bytes()
    cat, posts = json.loads(catalog_raw)['catalog'], json.loads(demand_raw)
    buyers = [p for p in posts['posts'] if p.get('role') == 'buyer']
    if not isinstance(cat, list) or not cat or posts.get('count') != len(posts['posts']) or len(buyers) != len(posts['posts']):
        out = {'prepared': False, 'error': 'fixed_source_shape', 'catalog': len(cat or []), 'posts': len(buyers)}
        print(json.dumps(out))
        return out
    facts = {'db': bc.probe_db_status(DB_PATH), 'price_readiness': bc.probe_price_readiness(),
             'known_ready_skus': KNOWN_READY_SKUS, 'known_ready_skus_are_policy_restriction': False,
             'forum_cursor': max(p['id'] for p in buyers), 'forum_cursor_is_not_ledger_cursor': True,
             'prepared_at': now}
    files = {'facts.json': bc.canon(facts), 'catalog_raw.json': catalog_raw, 'demand_observations.json': demand_raw}
    dt.SNAP.mkdir(parents=True, exist_ok=True)
    for n, b in files.items():
        (dt.SNAP / n).write_bytes(b)
    body = {'schema': dt.SNAPSHOT_SCHEMA, 'prepared_at': now, 'files': {n: dt.sha256(b) for n, b in files.items()},
            'catalog_snapshot_sha256': dt.sha256(catalog_raw), 'catalog_count': len(cat),
            'demand_source_sha256': dt.sha256(demand_raw), 'demand_source_count': len(buyers),
            'lease_id': 'od-lease-' + hashlib.sha256(f'{now}|{dt.sha256(catalog_raw)}'.encode()).hexdigest()[:16],
            'source_manifest_sha256': dt.source_manifest_sha()}
    dt._replace(dt.SNAP / 'manifest.json', {'body': body, 'hmac': dt.seal(body, dt.server_key())})
    out = dict(body, prepared=True, snapshot_sha256=dt.sha256(bc.canon(body)))
    print(json.dumps(out, indent=1))
    return out


def cmd_decide(port=None):
    code, out = _rpc('POST', 'decide', {}, port)
    out = dict(out, http_status=code)
    print(json.dumps(out, indent=1))
    return out


def cmd_decision_status():
    st = {'owned_dir': str(dt.OWNED), 'snapshot_present': (dt.SNAP / 'manifest.json').exists(),
          'captures': sorted(p.stem for p in dt.CAPTURES.glob('*.json')) if dt.CAPTURES.exists() else [],
          'states': {p.stem: json.loads(p.read_bytes()).get('status') for p in dt.STATES.glob('*.json')}
          if dt.STATES.exists() else {}, 'source_manifest_sha256': dt.source_manifest_sha(),
          'execute_approval_present': dt.EXECUTE_APPROVAL.exists()}
    print(json.dumps(st, indent=1))
    return st


def cmd_execute(nonce=None, port=None):
    """Gated paid path. Offline pre-check that the parent approval file exists; the server (which alone holds the
    authenticated ctx) re-verifies capture + approval and runs owner_batch.run_batch on the same ledger."""
    gates = ['parent_execute_approval', 'sealed_capture', 'source_manifest', 'nonce_lease_binding', 'batch_installed']
    if not nonce:
        out = {'executed': False, 'reason': 'nonce_required', 'gates': gates}
    elif not dt.EXECUTE_APPROVAL.exists():
        out = {'executed': False, 'reason': 'fail_closed_no_parent_approval', 'gates': gates}
    else:
        code, res = _rpc('POST', 'execute', {'nonce': nonce}, port)
        out = dict(res, http_status=code)
        out.setdefault('executed', False)
    print(json.dumps(out, indent=1, default=str))
    return out


def main():
    p = argparse.ArgumentParser(description='Owned decision CLI: read-only preparation and explicit parent-gated execution')
    g = p.add_mutually_exclusive_group(required=True)
    g.add_argument('--check', action='store_true', help='verify authority, balance, catalog, inventory')
    g.add_argument('--facts', action='store_true', help='read-only demand/catalog/price facts')
    g.add_argument('--status', action='store_true', help='ledger status')
    g.add_argument('--request', action='store_true', help='send operator decision request')
    g.add_argument('--capture', action='store_true', help='poll for response')
    g.add_argument('--execute', action='store_true', help='gated paid path (parent execute approval required)')
    g.add_argument('--prepare-decision', action='store_true', help='prepare server-fixed decision snapshot')
    g.add_argument('--decide', action='store_true', help='call local owned decision RPC once')
    g.add_argument('--decision-status', action='store_true', help='offline owned decision status')
    p.add_argument('--nonce', help='server nonce of the sealed capture (execute only)')
    p.add_argument('--port', type=int, help='local app port (default 18840)')
    a = p.parse_args()

    if a.check:
        return cmd_check()
    elif a.facts:
        return cmd_facts()
    elif a.status:
        return cmd_status()
    elif a.request:
        return cmd_request()
    elif a.capture:
        return cmd_capture()
    elif a.execute:
        return cmd_execute(a.nonce, a.port)
    elif a.prepare_decision:
        return cmd_prepare_decision()
    elif a.decide:
        return cmd_decide(a.port)
    elif a.decision_status:
        return cmd_decision_status()


if __name__ == '__main__':
    result = main()
    if isinstance(result, dict) and (result.get('all_checks_passed') is False
            or result.get('status') in ('blocked', 'pending_unrecoverable')
            or result.get('executed') is False or result.get('ok') is False or result.get('prepared') is False):
        raise SystemExit(2)
