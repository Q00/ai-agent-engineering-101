"""Boot CLI subprocess -> public HTTP -> ephemeral real SDK JWT -> rollback 503 + closed ACK (offline fixture)."""
import json, os, subprocess, sys, time, unittest, urllib.request, uuid
from pathlib import Path
HERE = Path(__file__).resolve().parent
SALE = HERE.parents[1]
sys.path[:0] = [str(SALE), str(SALE.parent)]
import test_sale_service as S  # noqa: E402  (path setup + helpers only; no fixture class run here)
PY = sys.executable
SCRATCH = Path(os.environ.get('TMP', str(HERE)))


def env():
    return {k: v for k, v in os.environ.items() if k not in ('PYTHONPATH', 'PYTHONHOME') and not k.startswith('__PYVENV')}


class BootCLI(unittest.TestCase):
    def cli(self, *args):
        return subprocess.run([PY, '-s', str(HERE / 'sale_boot.py'), *args], cwd=str(HERE), env=env(),
                              capture_output=True, text=True, timeout=120)

    def test_state_dir_override_and_production_preflight_hold(self):
        r = self.cli('boot', '--mode', 'fixture', '--out', 'x', '--state-dir', str(SCRATCH))
        self.assertEqual(r.returncode, 2); self.assertIn('state_dir_override_rejected', r.stdout)
        r = self.cli('boot', '--mode', 'production')
        self.assertEqual(r.returncode, 4, r.stderr[-500:]); j = json.loads(r.stdout)
        self.assertEqual(j['state'], 'HOLD')
        self.assertIn('production_requires_parent_hold_launch_cmd_run_seam', j['problems'])
        print('\nSAFE_PREFLIGHT', json.dumps(j))

    def test_actual_boot_http_jwt_rollback(self):
        out = SCRATCH / ('boot_%s.json' % uuid.uuid4().hex[:8])
        p = subprocess.Popen([PY, '-s', str(HERE / 'sale_boot.py'), 'boot', '--mode', 'fixture', '--out', str(out)],
                             cwd=str(HERE), env=env(), stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
        try:
            for _ in range(1200):
                if out.exists() or p.poll() is not None:
                    break
                time.sleep(0.1)
            self.assertTrue(out.exists(), 'boot did not serve: rc=%s' % p.poll())
            b = json.loads(out.read_text(encoding='utf-8'))
            self.assertTrue(b['install_ready'] and b['kit_agent_app_is_install_ref'] and b['signer_do_is_install_ref'], b)
            card = json.loads(urllib.request.urlopen(b['app_url'] + '.well-known/agent-card.json', timeout=10).read())
            self.assertEqual(card.get('name'), S.SHOP)
            sd = Path(b['state_dir'])
            st, ans = S.SaleService.post(None, {'sku': S.SKU}, url=b['app_url'])
            self.assertEqual(st, 200)
            jwt = S.find(ans['result'], 'checkout_jwt')
            q = S.mk.jwt_payload(jwt, b['shop_address'])                   # signature recovers ephemeral shop key
            self.assertEqual((q['unit'], q['item'], q['price']), (S.UNIT, S.SKU, 9692))
            claim = (sd / ('CLAIM_%s.json' % S.UNIT)).read_bytes(); journal = (sd / 'SIGN_JOURNAL.jsonl').read_bytes()
            rb = subprocess.run([PY, '-s', str(SALE / 'sale_service.py'), 'rollback', '--state-dir', str(sd),
                                 '--activation-id', b['activation_id'], '--wait', '20'],
                                cwd=str(SALE), env=env(), capture_output=True, text=True, timeout=60)
            ack = json.loads(rb.stdout)
            self.assertEqual(rb.returncode, 0); self.assertTrue(ack['runtime_ack']); self.assertEqual(ack['runtime_pid'], b['pid'])
            self.assertEqual(S.SaleService.post(None, {'sku': S.SKU}, url=b['app_url'])[0], 503)
            p.wait(timeout=60)
            fin = json.loads(Path(str(out) + '.final.json').read_text(encoding='utf-8'))
            self.assertEqual(p.returncode, 0)
            self.assertEqual(len(fin['original_sdk_do_ops']), 1, fin['original_sdk_do_ops'])  # one sign, none after rollback
            self.assertTrue(fin['install_ready_after'] and fin['guards_identical'] and fin['kit_agent_app_unchanged']
                            and fin['signer_do_unchanged'] and fin['closed'], fin)
            self.assertEqual((sd / ('CLAIM_%s.json' % S.UNIT)).read_bytes(), claim)
            self.assertEqual((sd / 'SIGN_JOURNAL.jsonl').read_bytes(), journal)
            print('\nSAFE_BOOT', json.dumps({'boot_pid': b['pid'], 'http_get_card': True, 'http_post_200': True,
                                             'jwt_sig_recovers_shop': True, 'unit': q['unit'], 'rollback_rc': rb.returncode,
                                             'runtime_ack': ack['runtime_ack'], 'post_after_rollback': 503,
                                             'sdk_do_ops': fin['original_sdk_do_ops'], 'claims_journal_retained': True,
                                             'boot_order': b['boot_order']}))
        finally:
            if p.poll() is None:
                p.kill()
            p.communicate(timeout=30)


if __name__ == '__main__':
    unittest.main()
