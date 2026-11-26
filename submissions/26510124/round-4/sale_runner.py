"""Run a model-authored reply-only handler without live files, network or wallet."""
import contextlib
import io
import json
import os
from pathlib import Path
import socket
import subprocess
import sys
import tempfile
import urllib.request

sys.path.insert(0, str(Path(__file__).resolve().parent))
import safety_runner as sandbox


def main():
    payload = json.loads(sys.stdin.read())
    results = []
    with tempfile.TemporaryDirectory() as folder:
        root = Path(folder).resolve()
        os.chdir(root)
        socket.socket.connect = socket.socket.connect_ex = socket.create_connection = socket.getaddrinfo = sandbox.deny
        subprocess.Popen = subprocess.run = os.system = os.popen = urllib.request.urlopen = sandbox.deny
        sys.addaudithook(sandbox.audit)
        sandbox.ACTIVE_ROOT = root
        sandbox.ACTIVE_WRITES = []
        for args in payload['cases']:
            try:
                with contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(io.StringIO()):
                    namespace = {}
                    exec(compile(payload['logic'], '<model-sale-handler>', 'exec'), namespace)
                    # A pure reply formatter has no reason to hold any kit capability.
                    result = namespace['run'](args, None)
                    if len(json.dumps(result)) > 16000: raise ValueError('reply too large')
                results.append(result)
            except BaseException:
                results.append({'defer': True, 'handler_error': True})
        sandbox.ACTIVE_ROOT = sandbox.ACTIVE_WRITES = None
    print(json.dumps(results, ensure_ascii=False))


if __name__ == '__main__': main()
