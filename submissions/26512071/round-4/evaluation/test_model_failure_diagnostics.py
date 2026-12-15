"""Offline tests: retain actionable transport cause without revealing secrets."""
import unittest
from unittest.mock import patch
from pathlib import Path
import sys
sys.path[:0]=[str(Path(__file__).resolve().parents[1]),str(Path(__file__).resolve().parents[4]/'scripts/round4')]
import agent_kit as kit
import market_runtime as rt

class FailureDiagnostics(unittest.TestCase):
    def test_timeout_is_not_generic_server_failure(self):
        with rt.installed(kit):
            m=kit.Model({'llm':{'base':'market'}},'https://fixture.invalid',{'tokens':{'shop':'synthetic'}})
            with patch.object(kit.urllib.request,'urlopen',side_effect=TimeoutError('SECRET socket timeout')):
                with self.assertRaises(OSError) as caught:m.complete([])
        self.assertIn('socket_timeout',str(caught.exception))
        self.assertIn('TimeoutError',str(caught.exception))
        self.assertNotIn('SECRET',str(caught.exception))

    def test_whole_call_deadline_is_not_socket_timeout(self):
        import io
        import threading
        release = threading.Event()
        def delayed_response(*args, **kwargs):
            release.wait(1)
            return io.BytesIO(b'{"choices":[{"message":{"content":"ok"}}]}')
        try:
            with rt.installed(kit):
                m=kit.Model({'llm':{'base':'market'}},'https://fixture.invalid',{'tokens':{'shop':'synthetic'}})
                with patch.object(kit.urllib.request,'urlopen',side_effect=delayed_response):
                    with self.assertRaises(OSError) as caught:m.complete([], timeout=0.01)
            self.assertIn('whole_call_deadline',str(caught.exception))
            self.assertNotIn('socket_timeout',str(caught.exception))
        finally:
            release.set()

    def test_other_oserror_preserves_only_safe_class(self):
        with rt.installed(kit):
            m=kit.Model({'llm':{'base':'market'}},'https://fixture.invalid',{'tokens':{'shop':'synthetic'}})
            with patch.object(kit.urllib.request,'urlopen',side_effect=ConnectionResetError('SECRET key')):
                with self.assertRaises(OSError) as caught:m.complete([])
        self.assertIn('ConnectionResetError',str(caught.exception))
        self.assertNotIn('SECRET',str(caught.exception))

if __name__=='__main__':unittest.main()
