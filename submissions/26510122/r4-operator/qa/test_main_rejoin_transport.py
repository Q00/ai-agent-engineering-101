"""Regression for the actual periodic rejoin crash; no network or production writes."""
from pathlib import Path
from types import SimpleNamespace
from tempfile import TemporaryDirectory
from unittest.mock import patch
import sys,unittest,httpx
OP=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(OP.parent/'round-4/codex-r4'))
import worker_bootstrap as bootstrap
class MainRejoinTransportTests(unittest.TestCase):
    def test_tls_timeout_becomes_kit_retry_without_join_or_token(self):
        class Market:
            def join(self,*args,**kwargs):raise AssertionError('unchecked join')
        with TemporaryDirectory() as folder,patch.object(bootstrap,'registered_party',side_effect=httpx.ConnectTimeout('synthetic TLS timeout')):
            root=Path(folder);market=bootstrap.market_class(Market,root)()
            with self.assertRaises(SystemExit):market.join('shop','outseop-r4',SimpleNamespace(address=bootstrap.EXPECTED_WALLET))
            self.assertFalse(bootstrap.token_file(root).exists())
    def test_changed_identity_is_rejected_before_registry_or_join(self):
        with patch.object(bootstrap,'registered_party') as registry:
            market=bootstrap.market_class(object,Path('/nonexistent-fixture'))()
            with self.assertRaises(bootstrap.shop.Unavailable):market.join('buyer','outseop-r4',SimpleNamespace(address=bootstrap.EXPECTED_WALLET))
            registry.assert_not_called()
    def test_valid_existing_join_keeps_original_official_result_and_exports_token(self):
        fixture={'name':'outseop-r4','role':'shop','round':4,'token':'fixture-only-not-a-real-token-00000000'}
        class Market:
            def join(self,*args,**kwargs):return fixture
        with TemporaryDirectory() as folder,patch.object(bootstrap,'registered_party',return_value={'name':'outseop-r4'}):
            root=Path(folder);result=bootstrap.market_class(Market,root)().join('shop','outseop-r4',SimpleNamespace(address=bootstrap.EXPECTED_WALLET))
            self.assertIs(result,fixture)
            self.assertEqual(bootstrap.token_file(root).read_text().strip(),fixture['token'])
if __name__=='__main__':unittest.main()
