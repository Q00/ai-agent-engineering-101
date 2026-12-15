"""Fixture-only tests for checkout_barrier + exact unit sets + staged-generation verification. No live Root writes."""
import hashlib
import json
import os
import sys
import tempfile
import time
import unittest
from pathlib import Path

import checkout_barrier as cbar
import checkout_closure as cc
from test_checkout_closure import SKU, FinalDefects, tree_hashes


def census(*procs):
    return lambda: {'source': 'fixture', 'taken_at': time.time(), 'self_pid': os.getpid(),
                    'processes': [dict(pid=os.getpid(), ppid=None, name='python.exe', birth=0, cmdline='me', cwd=None)]
                    + list(procs)}


class Barriered(FinalDefects):
    def approval(self, actions=('confirmed_apply', 'recover', 'reader_gate'), **kw):
        gen = self.tmp / 'generation.json'
        gen.write_text(json.dumps({'pid': 13612, 'created': 1795800000.0}))
        a = cbar.approval_template(self.root, self.dbp, gen)
        a.update(approved=True, approved_by='parent', maintenance_responsibility_accepted=True,
                 restart_disabled_externally=True, actions=list(actions))
        a.update(kw)
        return a

    def gone(self):
        return dict(pid=99, ppid=None, name='notepad.exe', birth=1, cmdline='notepad', cwd=None)

    # 1 exact unit sets
    def test_extra_same_sku_unit_rejected_any_order_zero_writes(self):
        u, _ = self.confirmed()
        extra = self.unit(uid='u-extra0002bb')
        before = tree_hashes(self.root)
        for units in ((u, extra), (extra, u)):
            r = self.apply(*units)
            self.assertIs(r['applied'], False, r)
            self.assertIn('selected_unit_set_mismatch', r['reason'])
        self.assertEqual(tree_hashes(self.root), before)

    def test_duplicate_and_missing_receipt_unit_rejected(self):
        obs = {'unit': 'a', 'tx_hash': 't', 'quote_id': 'q', 'grade': 'A', 'expires_at': None}
        rc = {k: dict(unit=k, tx_hash='t', quote_id='q', grade='A', expires_at=None, cost=1) for k in ('a', 'b')}
        mk = lambda *ids: {'units': [dict(unit=i, sku=SKU, grade='A', expires_at=None, cost=1) for i in ids]}  # noqa
        for ids, why in ((('a', 'x'), 'selected_unit_set_mismatch'), (('a',), 'selected_unit_set_mismatch'),
                         (('a', 'a', 'b'), 'selected_unit_duplicate')):
            with self.assertRaises(cc.Refuse) as e:
                cc._bind_snapshot_to_receipt(SKU, mk(*ids), {'observed': obs}, rc)
            self.assertIn(why, str(e.exception))
        cc._bind_snapshot_to_receipt(SKU, mk('b', 'a'), {'observed': obs}, rc)     # exact set, any order

    def test_full_inventory_projection_from_db_ids_applies(self):
        u, _ = self.confirmed()
        other_owner = self.unit(uid='u-other0003cc')
        other_sku = dict(self.unit(uid='u-sku0004dd'), sku='Gzzz99999')
        did, expected = cc.expected_unit_ids(self.dbp, SKU)
        self.assertEqual(expected, [u['unit']])
        full = self.snap(other_owner, u, other_sku)
        sel = cc.project_selected_inventory(full, SKU, expected)
        self.assertEqual([x['unit'] for x in sel['units']], ['u-sku0004dd', u['unit']])   # other SKU preserved
        with self.assertRaises(cc.Refuse):
            cc.project_selected_inventory(self.snap(other_owner), SKU, expected)
        with self.assertRaises(cc.Refuse):
            cc.project_selected_inventory(self.snap(u, u), SKU, expected)
        r = cc.confirmed_apply(SKU, sel, root=self.root, db_path=self.dbp, now=time.time(),
                               market_address=self.market.address)
        self.assertIs(r['applied'], True, r)
        self.assertEqual(r['generation_id'], cc.generation_of(self.root, r['generation'])['generation_id'])
        v = cbar.verify_generation(self.root, r['generation_id'], list(r['generation']))
        self.assertTrue(v['same_generation'])
        self.assertIs(v['public_publication_allowed'], False)

    # 2 barrier
    def test_barrier_apply_positive_and_active_writer_rejected(self):
        u, _ = self.confirmed()
        root_s = str(self.root)
        writer = dict(pid=4242, ppid=None, name='python.exe', birth=5, cmdline=f'python {root_s}/price_forge.py',
                      cwd=None)
        with self.assertRaises(cc.Refuse) as e:
            cbar.establish(self.root, self.approval(), 'confirmed_apply', census_fn=census(writer))
        self.assertIn('root_writer', str(e.exception))
        for bad in (dict(pid=13612, name='python.exe', cmdline='x', cwd=None),        # owned actor still alive
                    dict(pid=18940, name='python.exe', cmdline='y', cwd=None),        # signer
                    dict(pid=7, name='python.exe', cmdline=None, cwd=None),           # uninspectable
                    dict(pid=8, name='python.exe', cmdline='python run_owner_oneoff.py', cwd=None)):
            with self.assertRaises(cc.Refuse):
                cbar.establish(self.root, self.approval(), 'confirmed_apply', census_fn=census(bad))
        # writer appears between establish and commit: rechecked inside the barrier -> zero writes
        calls = []

        def flip():
            calls.append(1)
            return census(writer)() if len(calls) > 3 else census(self.gone())()
        b = cbar.establish(self.root, self.approval(), 'confirmed_apply', census_fn=flip)
        before = tree_hashes(self.root)
        r = cc.confirmed_apply(SKU, self.snap(u), root=self.root, db_path=self.dbp, now=time.time(),
                               market_address=self.market.address, barrier=b)
        self.assertIs(r['applied'], False, r)
        self.assertIn('barrier_active_writers@commit', r['reason'])
        self.assertEqual(tree_hashes(self.root), before)
        self.assertEqual(cc.txn_state(self.root), 'clean')
        b = cbar.establish(self.root, self.approval(), 'confirmed_apply', census_fn=census(self.gone()))
        r = cc.confirmed_apply(SKU, self.snap(u), root=self.root, db_path=self.dbp, now=time.time(),
                               market_address=self.market.address, barrier=b)
        self.assertIs(r['applied'], True, r)
        self.assertEqual([p['stage'] for p in b.proofs], ['establish', 'entry:confirmed_apply', 'pre_stage', 'commit'])

    def test_unapproved_unrelated_root_and_binding_rejected(self):
        c = census(self.gone())
        for a, why in ((None, 'barrier_approval_absent'),
                       (self.approval(approved=False), 'barrier_not_approved'),
                       (self.approval(maintenance_responsibility_accepted=False), 'maintenance_responsibility'),
                       (self.approval(actions=['reader_gate']), 'barrier_action_not_approved'),
                       (self.approval(root=str(self.tmp / 'other')), 'barrier_root_mismatch'),
                       (self.approval(db_sha256='0' * 64), 'barrier_db_binding_mismatch'),
                       (self.approval(source_sha256={'x': 'y'}), 'barrier_source_changed')):
            with self.assertRaises(cc.Refuse) as e:
                cbar.establish(self.root, a, 'confirmed_apply', census_fn=c)
            self.assertIn(why, str(e.exception))

    def test_actual_root_rejects_absent_approval_and_injected_census(self):
        before = {n: os.path.exists(cc.ROOT / n) for n in (cc.LOCK, cc.TXN_DIR)}
        self.assertEqual(cc.recover(cc.ROOT)['reason'], 'live_root_requires_parent_maintenance_barrier')
        self.assertEqual(cc.reader_gate(cc.ROOT), 'live_root_requires_parent_maintenance_barrier')
        self.assertEqual(cc.confirmed_apply(SKU, {}, root=cc.ROOT, db_path=self.dbp, now=0, market_address='')
                         ['reason'], 'live_root_refused_owner_run')
        a = self.approval(root=str(cc.ROOT))
        with self.assertRaises(cc.Refuse) as e:
            cbar.establish(cc.ROOT, a, 'recover', census_fn=census(self.gone()))
        self.assertIn('injected_census_on_actual_root', str(e.exception))
        fixture_barrier = cbar.establish(self.root, self.approval(), 'recover', census_fn=census(self.gone()))
        self.assertEqual(cc.recover(cc.ROOT, barrier=fixture_barrier)['reason'],
                         'live_root_requires_parent_maintenance_barrier')        # unrelated-root barrier
        self.assertEqual(cc.confirmed_apply(SKU, {}, root=cc.ROOT, db_path=self.dbp, now=0, market_address='',
                                            barrier=fixture_barrier)['reason'],
                         'live_root_requires_parent_maintenance_barrier')
        with self.assertRaises(cc.Refuse):
            cbar.Barrier(object(), cc.ROOT, a, cbar.os_census)                  # cannot fabricate a Barrier
        self.assertEqual({n: os.path.exists(cc.ROOT / n) for n in (cc.LOCK, cc.TXN_DIR)}, before)

    # 3 staged generation
    def staged(self, corrupt_last):
        r = self.tmp / 'gen-root'
        (r / 'c').mkdir(parents=True)
        for rel in ('a.json', 'b.json', 'c/d.json'):
            (r / rel).write_bytes(b'OLD')
        d = r / cc.TXN_DIR
        files = {}
        for rel, raw in (('a.json', b'NEW-A'), ('b.json', b'NEW-B'), ('c/d.json', b'NEW-D')):
            files[rel] = {'old_sha256': hashlib.sha256(b'OLD').hexdigest(),
                          'new_sha256': hashlib.sha256(raw).hexdigest()}
            cc._write_durable(d / 'gen' / rel, raw)
        if corrupt_last:
            cc._write_durable(d / 'gen' / 'c/d.json', b'TAMPERED')
        cc._write_durable(d / 'manifest.json', json.dumps({'files': files}, sort_keys=True).encode())
        cc._write_durable(d / cc.TXN_POINTER, json.dumps({'manifest_sha256': cc._sha_file(d / 'manifest.json')})
                          .encode())
        return r

    def test_corrupt_staged_last_file_zero_writes_then_positive_recover(self):
        r = self.staged(corrupt_last=True)
        out = cc.recover(r)
        self.assertIsNone(out['recovered'])
        self.assertIn('closure_txn_staged_corrupt:c/d.json', out['reason'])
        self.assertEqual({(r / x).read_bytes() for x in ('a.json', 'b.json', 'c/d.json')}, {b'OLD'})
        self.assertEqual(cc.txn_state(r), 'committed')                         # fail closed, readers gated
        self.assertEqual(cc.reader_gate(r), 'closure_txn_incomplete:committed')
        cc._write_durable(r / cc.TXN_DIR / 'gen' / 'c/d.json', b'NEW-D')        # parent restores staged file
        out = cc.recover(r)
        self.assertEqual(out['recovered'], 'rolled_forward')
        self.assertEqual([(r / x).read_bytes() for x in ('a.json', 'b.json', 'c/d.json')],
                         [b'NEW-A', b'NEW-B', b'NEW-D'])
        self.assertTrue(cbar.verify_generation(r, out['generation_id'], out['files'])['same_generation'])
        self.assertFalse(cbar.verify_generation(r, '0' * 64, out['files'])['same_generation'])

    def test_bad_path_and_signed_journal_overwrite_refused(self):
        with self.assertRaises(cc.Refuse):
            cc._publish_locked(self.tmp / 'p', {'../escape.json': b'x'})
        r = self.staged(corrupt_last=False)
        m = json.loads((r / cc.TXN_DIR / 'manifest.json').read_text())
        m['files']['demand_checkout_records/X.json'] = m['files'].pop('a.json')
        (r / cc.TXN_DIR / 'gen' / 'demand_checkout_records').mkdir()
        (r / cc.TXN_DIR / 'gen' / 'a.json').replace(r / cc.TXN_DIR / 'gen' / 'demand_checkout_records/X.json')
        cc._write_durable(r / cc.TXN_DIR / 'manifest.json', json.dumps(m, sort_keys=True).encode())
        cc._write_durable(r / cc.TXN_DIR / cc.TXN_POINTER,
                          json.dumps({'manifest_sha256': cc._sha_file(r / cc.TXN_DIR / 'manifest.json')}).encode())
        out = cc.recover(r)
        self.assertIn('would_overwrite_signed_journal', out['reason'])
        self.assertEqual({(r / x).read_bytes() for x in ('a.json', 'b.json', 'c/d.json')}, {b'OLD'})

    # 4 presale never ready
    def test_presale_dryrun_never_ready_for_sale(self):
        out = cbar.presale_dryrun('Gnew00001', root=self.root, db_path=self.dbp)
        self.assertEqual((out['ready_for_sale'], out['deploy'], out['purchase_performed']), (False, False, False))

    def test_fixture_db_copy_read_only(self):
        src_before = cc._sha_file(self.dbp)
        out = cbar.fixture_db_copy(self.dbp, self.tmp / 'copy.sqlite3')
        self.assertEqual(out['source_sha256_before'], out['source_sha256_after'])
        self.assertEqual(cc._sha_file(self.dbp), src_before)


if __name__ == '__main__':
    unittest.main()
