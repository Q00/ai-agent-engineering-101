"""Real installed SDK fixture for forge_gate tests: market_runtime.installed + forge_utf8_runtime.installed over the
official agent_kit, actual installed kit.Signer (RecurringSigner) with an ephemeral key, and SDK-level spies on the
ORIGINAL agent_kit.Toolbox.forge and agent_kit.Signer.grant. TEST gate config only (never the live counter)."""
import json
import os
import sys
import time
from contextlib import ExitStack
from pathlib import Path
from unittest.mock import patch

T = Path(__file__).resolve().parents[1]
ROOT = T.parents[2]
KIT = ROOT.parents[2] / 'scripts/round4'
for p in (str(KIT), str(ROOT), str(T)):
    if p not in sys.path:
        sys.path.insert(0, p)
import agent_kit as kit  # noqa: E402
import maroo  # noqa: E402
import market_runtime  # noqa: E402
import forge_utf8_runtime  # noqa: E402
import forge_gate  # noqa: E402

SDK_TOOLBOX, SDK_SIGNER = kit.Toolbox, kit.Signer
ALLOWED = forge_gate.ALLOWED
PERM = dict(forge_gate.EXPECTED_PERMISSION)
LOGIC = "def run(args, kit):\n    return {'ok': True, 'testing': bool(kit.testing), 'echo': args.get('x')}\n"
TEST = "def test(run, kit):\n    assert run({}, kit)['testing'] is True\n"


def forge_args(name=ALLOWED, **over):
    a = {'name': name, 'description': 'gate fixture', 'logic': LOGIC, 'test': TEST, 'permission': dict(PERM)}
    a.update(over)
    return a


def append(path, obj):
    fd = os.open(str(path), os.O_CREAT | os.O_APPEND | os.O_WRONLY)
    try:
        os.write(fd, (json.dumps(obj) + '\n').encode())
    finally:
        os.close(fd)


def lines(path):
    p = Path(path)
    return [json.loads(x) for x in p.read_text().splitlines()] if p.exists() else []


class Installed:
    """with Installed(root, tmp, gated=True) as fx: fx.toolbox / fx.signer / fx.gate"""
    def __init__(self, root, tmp, gated=True, crash_in_original=False):
        self.root, self.tmp, self.gated, self.crash = Path(root), Path(tmp), gated, crash_in_original
        self.spy_forge, self.spy_grant = self.tmp / 'spy_original_forge.jsonl', self.tmp / 'spy_sdk_grant.jsonl'
        self.spy_run = self.tmp / 'spy_runner.jsonl'

    def __enter__(self):
        (self.root / 'logs').mkdir(parents=True, exist_ok=True)
        st = self.stack = ExitStack()
        fx = self
        real_forge, real_grant = SDK_TOOLBOX.forge, SDK_SIGNER.grant

        def spy_forge(tb, args):
            append(fx.spy_forge, {'pid': os.getpid(), 'name': args.get('name'), 'at': time.time()})
            if fx.crash:
                os._exit(9)                                   # simulated crash inside the admitted original
            return real_forge(tb, args)

        def spy_grant(signer, tool, perm, seconds):
            cap = real_grant(signer, tool, perm, seconds)
            append(fx.spy_grant, {'pid': os.getpid(), 'tool': tool,
                                  'scope': getattr(getattr(signer, '_test_scope', None), 'enabled', None), 'cap': bool(cap)})
            return cap
        st.enter_context(patch.object(SDK_TOOLBOX, 'forge', spy_forge))
        st.enter_context(patch.object(SDK_SIGNER, 'grant', spy_grant))
        st.enter_context(patch.object(kit, 'log', lambda *a: None))
        st.enter_context(market_runtime.installed(kit, None))
        st.enter_context(forge_utf8_runtime.installed(kit))
        real_sub_run = kit.subprocess.run

        def spy_sub_run(cmd, *a, **k):
            append(fx.spy_run, {'pid': os.getpid(), 'cmd_tail': [str(x) for x in cmd[-2:]]})
            return real_sub_run(cmd, *a, **k)
        st.enter_context(patch.object(kit.subprocess, 'run', spy_sub_run))
        self.desk = kit.Toolbox
        self.gate = forge_gate.Gate(forge_gate.test_config(self.tmp))
        self.cls = forge_gate.gated_toolbox(self.desk, self.gate) if self.gated else self.desk
        self.key = maroo.Wallet.generate()                    # ephemeral; never a real key
        self.signer = kit.Signer({'shop': self.key}, self.root)
        st.callback(self.signer.http.server_close)
        st.callback(self.signer.http.shutdown)
        self.ctx = {'market': 'https://market.ourolabs.ai', 'name': 'gatefixture', 'tokens': {},
                    'addresses': {'shop': self.key.address}, 'signer': self.signer}
        self.toolbox = self.cls(self.root, self.ctx)
        return self

    def new_toolbox(self):
        return self.cls(self.root, self.ctx)

    def __exit__(self, *a):
        self.stack.close()
