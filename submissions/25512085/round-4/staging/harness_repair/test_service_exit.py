"""Interrupt cmd_run after a real loopback model response starts, without serving the shop."""
import os
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
import tempfile
import threading
import time
from types import SimpleNamespace
import unittest
from unittest.mock import Mock, patch

from test_react import CANDIDATE, load


class Stop(unittest.TestCase):
    @unittest.skipUnless(CANDIDATE, "requires built candidate")
    def test_interrupt_while_model_has_open_socket(self):
        k = load()
        opened, closed, teardown = (threading.Event() for _ in range(3))
        class Peer(BaseHTTPRequestHandler):
            def log_message(self, *_):
                pass
            def do_POST(self):
                self.rfile.read(int(self.headers["Content-Length"]))
                self.send_response(200)
                self.end_headers()
                try:
                    while not teardown.wait(0.02):
                        self.wfile.write(b" ")
                        opened.set()
                except OSError:
                    closed.set()
        srv = ThreadingHTTPServer(("127.0.0.1",0), Peer)
        host = threading.Thread(target=srv.serve_forever,daemon=True)
        host.start()
        self.addCleanup(srv.server_close)
        self.addCleanup(host.join,2)
        self.addCleanup(srv.shutdown)
        self.addCleanup(teardown.set)
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            (root/"agent.json").write_text("{}")
            mk, tb = Mock(), Mock()
            tb.stop_rescan = threading.Event()
            market = mk.Market.return_value
            market.base = "https://fixture.invalid"
            market.join.return_value = {"name":"fixture","round":4}
            market.token = {"buyer":"fixture"}
            mind_threads, failures = [], []
            def fake_mind(root,agent,model,*_):
                def loop():
                    try:
                        model.complete([],timeout=15)
                    except Exception as exc:
                        failures.append(type(exc).__name__)
                return SimpleNamespace(liveness=None,loop=loop)
            def thread(*a, **kw):
                if kw.get("name") == "promo-forum":
                    return Mock()  # Never start the publisher.
                obj = threading.Thread(*a,**kw)
                if kw.get("name") == "shop-mind":
                    mind_threads.append(obj)
                return obj
            clock = Mock(wraps=time)
            def interrupt(seconds):
                self.assertEqual(seconds,60)
                self.assertTrue(opened.wait(8), "loopback response never began")
                raise KeyboardInterrupt
            clock.sleep.side_effect = interrupt
            threads = Mock(wraps=threading)
            threads.Thread.side_effect = thread
            # Only the public Thread constructor is interposed; preserve the
            # real synchronization objects used by model creation and close.
            threads.Event, threads.Lock, threads.RLock = threading.Event, threading.Lock, threading.RLock
            with patch.dict(os.environ,{"AGENT_LLM_BASE":f"http://127.0.0.1:{srv.server_port}",
                                        "AGENT_LLM_MODEL":"loopback","AGENT_LLM_KEY":"fixture",
                                        "no_proxy":"127.0.0.1"}), \
                 patch.object(k,"log"), patch.object(k,"mk",mk), patch.object(k,"maroo",Mock()), \
                 patch.object(k,"Signer"), patch.object(k,"Mind",side_effect=fake_mind), \
                 patch.object(k,"Toolbox",return_value=tb), patch.object(k,"serve"), \
                 patch.object(k,"agent_app"), patch.object(k,"time",clock), patch.object(k,"threading",threads):
                k.cmd_run(SimpleNamespace(dir=root,buyer_only=True,market="fixture",name="fixture",owner=None,
                                          port=1111,tunnel=False,public_url=None,app=False))
                self.assertEqual(len(mind_threads),1)
                mind_threads[0].join(2)
                self.assertFalse(mind_threads[0].is_alive())
                self.assertEqual(len(failures),1)
                self.assertTrue(tb.stop_rescan.is_set())
                self.assertTrue(closed.wait(2),"operating-system socket remained open")


if __name__ == "__main__":
    unittest.main()
