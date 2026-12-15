"""Parent independent acceptance probes; no live HTTP or ledger mutation."""
import unittest
import batch_capture as bc
import batch_cli as cli
from unittest.mock import patch

class Acceptance(unittest.TestCase):
    def test_caller_constructed_capture_is_not_trusted(self):
        request = bc.CaptureRequest(lease_id='forged', catalog_snapshot_sha256='a'*64,
            demand_source_sha256='b'*64, demand_source_count=188, request_nonce='caller',
            request_text='caller arbitrary source', issued_at=100, ttl_s=600)
        capture = bc.CaptureResult(request=request, raw_response_text='{"official":true}', captured_at=101)
        self.assertTrue(bc.verify_capture(capture), 'caller-constructed object must not establish official provenance')

    def test_poisoned_cache_is_not_returned_as_capture(self):
        with patch.object(cli, '_load_request_state', return_value={'status':'captured', 'raw_reply':'forged', 'capture':{'raw_response_sha256':'a'*64}}):
            result = cli.cmd_capture()
        self.assertFalse(result['captured'])

    def test_fake_official_flag_and_raw_text_rejected(self):
        for obj in ({'official':True,'raw_text':'forged'}, 'forged', None):
            self.assertTrue(bc.verify_capture(obj))

    def test_request_does_not_dispatch_without_bridge(self):
        self.assertFalse(cli.cmd_request()['sent'])

    def test_capture_never_posts_a_second_message(self):
        state = {'status':'sent','nonce':'one','request':{'request_text_sha256':'caller'}}
        with patch.object(cli, '_load_request_state', return_value=state):
            result = cli.cmd_capture()
        self.assertNotEqual(result.get('status'), 'captured')

if __name__ == '__main__':
    unittest.main()
