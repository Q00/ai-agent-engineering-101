"""Tests for batch_capture.py — trusted capture verifier."""
import json
import sys
import time
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
sys.path[:0] = [str(HERE), str(ROOT)]

import batch_capture as bc  # noqa: E402


class TestCaptureRequest(unittest.TestCase):
    def _req(self, **kw):
        defaults = dict(
            lease_id='L1', catalog_snapshot_sha256='a' * 64, demand_source_sha256='b' * 64,
            demand_source_count=188, request_nonce='nonce-1',
            request_text='decide restock for Ge7c7a1f6', issued_at=1800000000.0, ttl_s=600,
        )
        defaults.update(kw)
        return bc.CaptureRequest(**defaults)

    def test_valid_request(self):
        r = self._req()
        self.assertEqual(r.lease_id, 'L1')
        self.assertEqual(r.request_text_sha256, bc.sha256('decide restock for Ge7c7a1f6'))
        d = r.to_dict()
        self.assertEqual(d['schema'], bc.REQUEST_SCHEMA)
        self.assertNotIn('request_text', d)

    def test_empty_text_rejected(self):
        with self.assertRaises(ValueError):
            self._req(request_text='')

    def test_bad_catalog_sha(self):
        with self.assertRaises(ValueError):
            self._req(catalog_snapshot_sha256='short')

    def test_bad_demand_sha(self):
        with self.assertRaises(ValueError):
            self._req(demand_source_sha256='short')

    def test_no_nonce(self):
        with self.assertRaises(ValueError):
            self._req(request_nonce='')

    def test_ttl_bounds(self):
        with self.assertRaises(ValueError):
            self._req(ttl_s=0)
        with self.assertRaises(ValueError):
            self._req(ttl_s=901)

    def test_negative_demand_count(self):
        with self.assertRaises(ValueError):
            self._req(demand_source_count=-1)


class TestCaptureResult(unittest.TestCase):
    def _req(self):
        return bc.CaptureRequest(
            lease_id='L1', catalog_snapshot_sha256='a' * 64, demand_source_sha256='b' * 64,
            demand_source_count=188, request_nonce='nonce-1',
            request_text='decide restock', issued_at=1800000000.0, ttl_s=600,
        )

    def test_valid_capture(self):
        r = self._req()
        c = bc.CaptureResult(request=r, raw_response_text='{"sku":"Ge7c7a1f6"}', captured_at=1800000100.0)
        self.assertFalse(c.is_expired())
        d = c.to_dict()
        self.assertEqual(d['schema'], bc.CAPTURE_SCHEMA)
        self.assertFalse(d['expired'])

    def test_expired_capture(self):
        r = self._req()
        c = bc.CaptureResult(request=r, raw_response_text='resp', captured_at=1800000700.0)
        self.assertTrue(c.is_expired())

    def test_non_request_rejected(self):
        with self.assertRaises(TypeError):
            bc.CaptureResult(request='not_a_request', raw_response_text='x', captured_at=0)


class TestVerifyCapture(unittest.TestCase):
    def _capture(self, expired=False, catalog_sha='a' * 64):
        r = bc.CaptureRequest(
            lease_id='L1', catalog_snapshot_sha256=catalog_sha, demand_source_sha256='b' * 64,
            demand_source_count=188, request_nonce='nonce-1',
            request_text='decide', issued_at=1800000000.0, ttl_s=600,
        )
        t = 1800000700.0 if expired else 1800000100.0
        return bc.CaptureResult(request=r, raw_response_text='response text', captured_at=t)

    def test_valid(self):
        c = self._capture()
        self.assertEqual(bc.verify_capture(c), [])

    def test_expired(self):
        c = self._capture(expired=True)
        probs = bc.verify_capture(c)
        self.assertIn('request_expired', probs)

    def test_catalog_mismatch(self):
        c = self._capture()
        probs = bc.verify_capture(c, catalog_sha256_now='c' * 64)
        self.assertIn('catalog_changed_since_request', probs)

    def test_demand_mismatch(self):
        c = self._capture()
        probs = bc.verify_capture(c, demand_sha256_now='d' * 64)
        self.assertIn('demand_changed_since_request', probs)

    def test_not_capture_result(self):
        probs = bc.verify_capture('not_a_capture')
        self.assertEqual(probs, ['not_a_CaptureResult'])


class TestOperatorTransport(unittest.TestCase):
    def test_send_and_poll(self):
        responses = [{'reply': 'sku decision response'}]
        transport = bc.OperatorTransport(lambda path, body: responses[0])
        r = bc.CaptureRequest(
            lease_id='L1', catalog_snapshot_sha256='a' * 64, demand_source_sha256='b' * 64,
            demand_source_count=100, request_nonce='n1',
            request_text='decide', issued_at=time.time(), ttl_s=600,
        )
        api_resp = transport.send_request(r)
        text, pending = transport.poll_response(r, api_resp)
        self.assertEqual(text, 'sku decision response')
        self.assertFalse(pending)

    def test_duplicate_nonce_rejected(self):
        transport = bc.OperatorTransport(lambda path, body: {'reply': 'ok'})
        r = bc.CaptureRequest(
            lease_id='L1', catalog_snapshot_sha256='a' * 64, demand_source_sha256='b' * 64,
            demand_source_count=100, request_nonce='n1',
            request_text='decide', issued_at=time.time(), ttl_s=600,
        )
        transport.send_request(r)
        with self.assertRaises(ValueError):
            transport.send_request(r)

    def test_pending_when_reply_null(self):
        transport = bc.OperatorTransport(lambda path, body: {'reply': None})
        r = bc.CaptureRequest(
            lease_id='L1', catalog_snapshot_sha256='a' * 64, demand_source_sha256='b' * 64,
            demand_source_count=100, request_nonce='n1',
            request_text='decide', issued_at=time.time(), ttl_s=600,
        )
        api_resp = transport.send_request(r)
        text, pending = transport.poll_response(r, api_resp)
        self.assertIsNone(text)
        self.assertTrue(pending)

    def test_text_too_long(self):
        transport = bc.OperatorTransport(lambda path, body: {'reply': 'ok'})
        r = bc.CaptureRequest(
            lease_id='L1', catalog_snapshot_sha256='a' * 64, demand_source_sha256='b' * 64,
            demand_source_count=100, request_nonce='n1',
            request_text='x' * 1501, issued_at=time.time(), ttl_s=600,
        )
        with self.assertRaises(ValueError):
            transport.send_request(r)


class TestProbeDbStatus(unittest.TestCase):
    def test_missing_db(self):
        result = bc.probe_db_status(Path('/nonexistent/db.sqlite3'))
        self.assertFalse(result['ok'])

    def test_real_db_if_exists(self):
        db = ROOT / '.kit' / 'recurring_trade_100_v1.sqlite3'
        if db.exists():
            result = bc.probe_db_status(db)
            self.assertTrue(result['ok'])
            self.assertIn('init_id', result)
            self.assertIn('remaining_tokrw', result)
            self.assertGreater(result['remaining_tokrw'], 0)


class TestProbeDemandSummary(unittest.TestCase):
    def test_demand_summary(self):
        result = bc.probe_demand_summary()
        if (HERE / 'PARENT_DEMAND_SUMMARY.json').exists():
            self.assertTrue(result['ok'])
            self.assertEqual(result['observations'], 188)


class TestProbePriceReadiness(unittest.TestCase):
    def test_price_readiness(self):
        result = bc.probe_price_readiness()
        if (ROOT / 'adaptive_price_bounds.json').exists():
            self.assertTrue(result['ok'])


if __name__ == '__main__':
    unittest.main()
