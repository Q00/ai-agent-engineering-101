"""Old ledger rows move to an append-only archive; accounting still gets one complete chain or nothing."""
import hashlib
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

import ledger_archive
from ledger_archive import compact, full, state, archived


def chain(count, salt='', start=1, link='0'*64, own=()):
    rows = []
    for seq in range(start, start+count):
        row = {'seq': seq, 'round': 4, 'kind': 'settle', 'ts': 1000+seq, 'data': {'shop': 'https://other.invalid', 'sku': 'x'}, 'prev': link}
        if seq in own: row.update(kind='supply', data={'shop': 'fixture', 'tx_hash': '0x'+str(seq)})
        link = hashlib.sha256((salt+link+json.dumps(row, sort_keys=True)).encode()).hexdigest()
        rows.append(dict(row, hash=link))
    return rows


class LedgerArchiveTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory(); self.addCleanup(tmp.cleanup); self.root = Path(tmp.name)
        (self.root/'.local').mkdir(); (self.root/'state/shop').mkdir(parents=True)
        (self.root/'.local/shop-identity.json').write_text(json.dumps({'shop': 'fixture', 'wallet': '0xAbC', 'market': 'https://m.invalid'}))
        for name in ('WINDOW', 'SLACK'): self.addCleanup(setattr, ledger_archive, name, getattr(ledger_archive, name))
        ledger_archive.WINDOW, ledger_archive.SLACK = 20, 5
        ledger_archive._cache.clear()
        self.market = chain(100, own={3, 40, 95})
        self.market[9].update(kind='join', data={'name': 'fixture', 'url': 'https://mine.invalid/'})
        self.market = self.relink(self.market)
        self.market[59]['data']['shop'] = 'https://mine.invalid'; self.market = self.relink(self.market)

    @staticmethod
    def relink(rows):
        out, link = [], '0'*64
        for row in rows:
            row = {k: v for k, v in row.items() if k != 'hash'}; row['prev'] = link
            link = hashlib.sha256((link+json.dumps(row, sort_keys=True)).encode()).hexdigest(); out.append(dict(row, hash=link))
        return out

    def put(self, ledger, complete=True):
        (self.root/'state/shop/evidence_raw.json').write_text(json.dumps(
            {'observed_at': 5, 'raw': {'ledger': ledger, 'catalog': []}, 'reconciliation': {'ledger_complete': complete}}))

    def disk(self):
        return json.loads((self.root/'state/shop/evidence_raw.json').read_text())['raw']['ledger']

    def test_first_run_archives_everything_but_the_window_and_keeps_own_rows_beside_it(self):
        self.put(self.market[:60])
        self.assertEqual(compact(self.root), 'archived')
        self.assertEqual(state(self.root)['count'], 40)
        self.assertEqual(state(self.root)['urls'], ['https://mine.invalid'])
        # Own supply rows 3 and 40 and the join row 10 stay readable; the window is rows 41..60.
        self.assertEqual([r['seq'] for r in self.disk()], [3, 10, 40]+list(range(41, 61)))
        self.assertEqual(full(self.root, self.disk()), self.market[:60])
        self.assertEqual(compact(self.root), 'window_small')

    def test_later_runs_append_only_and_a_sale_under_an_old_tunnel_url_is_kept(self):
        self.put(self.market[:60]); compact(self.root)
        archive = self.root/'.local/ledger-archive.jsonl'; before = archive.read_bytes()
        self.put(self.disk()+self.market[60:90])           # The reader appended thirty rows to the window.
        self.assertEqual(compact(self.root), 'archived')
        self.assertTrue(archive.read_bytes().startswith(before)); self.assertEqual(state(self.root)['count'], 70)
        self.assertEqual([r['seq'] for r in self.disk()], [3, 10, 40, 60]+list(range(71, 91)))
        self.assertEqual(full(self.root, self.disk()), self.market[:90])
        self.assertEqual(len(archived(self.root)[0]), 70)

    def test_anything_that_does_not_join_fails_closed(self):
        self.put(self.market[:60]); compact(self.root); window = self.disk()
        for broken in (window[:3]+window[5:], window[:3], [dict(r, prev='x') if r['seq'] == 41 else r for r in window],
                       window[:3]+chain(20, 'fork', 41, 'f'*64)):
            with self.assertRaises(ValueError): full(self.root, broken)
        archive = self.root/'.local/ledger-archive.jsonl'; lines = archive.read_bytes().splitlines(True)
        archive.write_bytes(b''.join(lines[:20]+lines[21:])); ledger_archive._cache.clear()
        with self.assertRaises(ValueError): full(self.root, window)
        archive.write_bytes(b''.join(lines[:-1])); ledger_archive._cache.clear()
        with self.assertRaises(ValueError): full(self.root, window)
        # A window that does not continue the archive is not archived either; the files are left alone.
        archive.write_bytes(b''.join(lines)); ledger_archive._cache.clear()
        self.put(window[:3]+self.market[45:90]); kept = self.disk()
        self.assertEqual(compact(self.root), 'window_does_not_continue_archive'); self.assertEqual(self.disk(), kept)

    def test_incomplete_read_is_left_alone_and_a_crash_between_steps_heals(self):
        self.put(self.market[:60], complete=False)
        self.assertEqual(compact(self.root), 'skipped_incomplete'); self.assertEqual(state(self.root)['count'], 0)
        # Crash after the archive and summary were written but before the working file was rewritten.
        self.put(self.market[:60])
        real, calls = ledger_archive.save, []
        def second_write_fails(path, value):
            calls.append(path)
            if len(calls) == 2: raise OSError('disk')
            real(path, value)
        with patch.object(ledger_archive, 'save', side_effect=second_write_fails):
            with self.assertRaises(OSError): compact(self.root)
        self.assertEqual(state(self.root)['count'], 40); self.assertEqual(len(self.disk()), 60)
        self.assertEqual(full(self.root, self.disk()), self.market[:60])
        self.assertEqual(compact(self.root), 'trimmed'); self.assertEqual(len(self.disk()), 23)
        # Crash after appending rows but before the summary: the stray rows are cut off, not counted twice.
        self.put(self.disk()+self.market[60:90])
        with patch.object(ledger_archive, 'save', side_effect=OSError('disk')):
            with self.assertRaises(OSError): compact(self.root)
        self.assertEqual(state(self.root)['count'], 40)
        self.assertEqual(compact(self.root), 'archived')
        self.assertEqual(full(self.root, self.disk()), self.market[:90])
        self.assertEqual(len((self.root/'.local/ledger-archive.jsonl').read_bytes().splitlines()), 70)

    def test_whole_ledger_reread_keeps_a_matching_archive_and_replaces_a_forked_one(self):
        self.put(self.market[:60]); compact(self.root)
        self.put(self.market[:62])                         # The reader fell back to a full read.
        self.assertEqual(compact(self.root), 'archived'); self.assertEqual(state(self.root)['count'], 42)
        self.assertEqual(full(self.root, self.disk()), self.market[:62]); self.assertEqual(self.disk()[3]['seq'], 43)
        other = chain(80, 'another history', own={7})
        self.put(other)
        self.assertEqual(compact(self.root), 'archived'); self.assertEqual(state(self.root)['count'], 60)
        self.assertEqual(full(self.root, self.disk()), other)
        self.assertEqual(len((self.root/'.local/ledger-archive.jsonl').read_bytes().splitlines()), 60)
        self.assertEqual([r['seq'] for r in self.disk()][:2], [7, 61])


if __name__ == '__main__': unittest.main()
