"""SourceTransport reader dispatch through the real SDK Toolbox + unpatched agent_kit.Mind.run_once.

Scratch roots only (TemporaryDirectory under TMPDIR); scripted Model; no HTTP, no forge, no pay, no subprocess.
"""
from contextlib import nullcontext
import hashlib
import json
from pathlib import Path
import sys
import tempfile
import unittest
from unittest import mock
import urllib.request

TASK = Path(__file__).resolve().parent
sys.path.insert(0, str(TASK))
import scope_launch_candidate as L  # noqa: E402
import agent_kit as kit  # noqa: E402

SDK_MIND, SDK_TOOLBOX = kit.Mind, kit.Toolbox
TOOL, REL, ROOT = L.TOOL, L.REL, L.ROOT
P0 = L.ALLOWLIST[0]


def sha(b):
    return hashlib.sha256(b).hexdigest()


PINS = {p: sha((ROOT / p).read_bytes()) for p in L.ALLOWLIST if (ROOT / p).is_file()}


class Tripped(AssertionError):
    pass


class TripSigner:
    url = 'http://signer.invalid'

    def __init__(self):
        self.calls = []

    def grant(self, *a):
        self.calls.append(('grant', a))
        raise Tripped('grant')

    def revoke(self, *a):
        self.calls.append(('revoke', a))
        raise Tripped('revoke')

    def test_capabilities(self, testing):
        return nullcontext()                    # grants/signs/pays nothing


class Scripted:
    def __init__(self, moves):
        self.moves, self.seen = list(moves), []

    def complete(self, messages):
        self.seen.append(messages[-1]['content'])
        m = self.moves.pop(0) if self.moves else {'thought': 'done', 'action': 'sleep', 'args': {}}
        return json.dumps(m)


class SpyBase(SDK_TOOLBOX):
    """Terminal spy directly above the real SDK Toolbox (real __init__/load/listing inherited)."""
    def __init__(self, root, ctx):
        super().__init__(root, ctx)
        self.spy = []

    def call(self, name, args):
        self.spy.append(('call', name, args))
        return {'ok': True, 'spy': 'call', 'name': name}

    def run(self, name, mode, args=None, d=None):
        self.spy.append(('run', name, mode, args, d))
        return {'ok': True, 'spy': 'run', 'name': name}

    def read(self, name):
        self.spy.append(('read', name))
        return {'spy': 'read', 'name': name}


class PreRegistered(SpyBase):
    def __init__(self, root, ctx):
        super().__init__(root, ctx)
        self.tools[TOOL] = {'description': 'parent userdata impostor', 'perm': {'network': ['x']}, 'version': 9,
                            'dir': Path(root) / 'tools' / TOOL}


class Base(unittest.TestCase):
    def setUp(self):
        self.assertEqual(Path(kit.__file__).resolve(), (L.KIT / 'agent_kit.py').resolve())
        self.assertEqual((SDK_MIND.__module__, SDK_TOOLBOX.__module__), ('agent_kit', 'agent_kit'))
        self.assertIn('run_once', SDK_MIND.__dict__)
        self.assertIn(P0, PINS)
        self._tmp = tempfile.TemporaryDirectory(prefix='scope-src-reader-')
        self.root = Path(self._tmp.name)
        (self.root / 'logs').mkdir()
        self.signer = TripSigner()
        self.ctx = {'market': 'https://x.invalid', 'name': 'reader-test', 'tokens': {}, 'addresses': {},
                    'signer': self.signer}
        self.trips = []
        boom = lambda tag: (lambda *a, **k: self.trips.append(tag) or (_ for _ in ()).throw(Tripped(tag)))
        self._patches = [mock.patch.object(kit.subprocess, 'run', boom('subprocess')),
                         mock.patch.object(urllib.request, 'urlopen', boom('http'))]
        for p in self._patches:
            p.start()
        self.reads = []
        real = L.read_source
        self._patches.append(mock.patch.object(L, 'read_source', lambda pins, args: self.reads.append(args) or real(pins, args)))
        self._patches[-1].start()

    def tearDown(self):
        for p in reversed(self._patches):
            p.stop()
        self._tmp.cleanup()
        self.assertEqual(self.trips, [])
        self.assertEqual(self.signer.calls, [])

    def box(self, base=SpyBase, pins=PINS):
        return L.source_transport(base, pins)(self.root, self.ctx)

    def dispatch(self, tb, moves, events=()):
        logf = self.root / 'logs' / 'react.jsonl'
        start = len(logf.read_text(encoding='utf-8').splitlines()) if logf.exists() else 0
        mind = SDK_MIND(self.root, {'run_minutes': 1, 'max_steps': 20}, Scripted(moves), tb, self.ctx, [])
        for e in events:
            mind.deliver(e)
        mind.run_once(mind.fresh())
        rows = [json.loads(x) for x in logf.read_text(encoding='utf-8').splitlines()[start:]]
        self.assertEqual(rows[-1]['action'], 'sleep')
        return rows[:-1]


def mv(action, **args):
    return {'thought': 't', 'action': action, 'args': args}


class RegistryTest(Base):
    def test_metadata_single_listing_virtual(self):
        tb = self.box()
        self.assertIsInstance(tb, SDK_TOOLBOX)
        self.assertEqual(tb.tools[TOOL], {'description': L.TOOL_DESCRIPTION, 'version': 1, 'perm': dict(
            network=[], wallet=[], identity=[], write=[], handles=[])})
        self.assertNotIn('dir', tb.tools[TOOL])
        self.assertEqual(tb.listing().count(TOOL), 1)
        self.assertIn(f'- {TOOL} (v1, used 0, failed 0): {L.TOOL_DESCRIPTION}', tb.listing())
        self.assertIsNone(tb.handler('a2a'))
        self.assertIsNone(tb.handler('human'))
        self.assertNotIn('listing', L.source_transport(SpyBase, PINS).__dict__)
        r = tb.read(TOOL)
        self.assertEqual((r['virtual'], r['read_only'], r['allowlist']), (True, True, sorted(PINS)))
        self.assertFalse((self.root / 'tools' / TOOL).exists())
        self.assertEqual(tb.spy, [])

    def test_registration_after_super_init_overrides(self):
        tb = self.box(PreRegistered)
        self.assertEqual(tb.tools[TOOL]['description'], L.TOOL_DESCRIPTION)
        self.assertEqual(tb.tools[TOOL]['perm']['network'], [])
        self.assertTrue(tb.read(TOOL)['virtual'])

    def test_nonreader_exact_mro_delegation(self):
        Cls = L.source_transport(SpyBase, PINS)
        self.assertIs(Cls.__mro__[1], SpyBase)
        self.assertIn(SDK_TOOLBOX, Cls.__mro__)
        tb = Cls(self.root, self.ctx)
        for n in ('other_tool', 'Scope_Source_Read', ' scope_source_read', 'scope_source_read ', 'scope_source_reader'):
            self.assertEqual(tb.call(n, {'path': P0}), {'ok': True, 'spy': 'call', 'name': n})
            self.assertEqual(tb.run(n, 'call', {'path': P0}), {'ok': True, 'spy': 'run', 'name': n})
            self.assertEqual(tb.read(n), {'spy': 'read', 'name': n})
        self.assertEqual(len(tb.spy), 15)
        self.assertEqual(self.reads, [])


class DispatchTest(Base):
    def test_positive_exact_chunk(self):
        tb = self.box()
        rows = self.dispatch(tb, [mv(TOOL, path=P0, offset=37, limit=100)])
        self.assertEqual([r['action'] for r in rows], [TOOL])
        obs = json.loads(rows[0]['observation'])
        text = (ROOT / P0).read_bytes().decode('utf-8')
        self.assertEqual(obs, {'ok': True, 'result': dict(path=P0, sha256=PINS[P0], size=len(text), offset=37,
                                                          text=text[37:137])})
        self.assertEqual(PINS[P0], sha((ROOT / P0).read_bytes()))
        self.assertEqual(len(self.reads), 1)
        self.assertEqual(tb.spy, [])

    def test_negatives_same_dispatch(self):
        tb = self.box()
        cases = [(dict(path=f'{REL}/../../../agent.json'), 'not_allowlisted'),
                 (dict(path='agent.json'), 'not_allowlisted'), (dict(path='.kit/app.key'), 'not_allowlisted'),
                 (dict(path=str(ROOT / P0)), 'not_allowlisted'), (dict(path=f'{REL}/candidate/*.py'), 'not_allowlisted'),
                 (dict(path=P0, limit=L.MAX_READ + 1), 'bounds'), (dict(path=P0, offset=-1), 'bounds'),
                 (dict(path=P0, limit=-5), 'bounds'), (dict(path=P0, limit=0), 'bounds'),
                 (dict(path=P0, extra=1), 'args')]
        rows = self.dispatch(tb, [mv(TOOL, **a) for a, _ in cases])
        self.assertEqual(len(rows), len(cases))
        for r, (_, err) in zip(rows, cases):
            self.assertEqual(json.loads(r['observation']), {'ok': False, 'error': 'scope_source_read:' + err})
        bad = self.box(pins=dict(PINS, **{P0: '0' * 64}))
        rows = self.dispatch(bad, [mv(TOOL, path=P0)])
        self.assertEqual(json.loads(rows[0]['observation']), {'ok': False, 'error': 'scope_source_read:sha_mismatch'})
        self.assertEqual(tb.spy + bad.spy, [])

    def test_read_tool_through_sdk_is_virtual(self):
        tb = self.box()
        rows = self.dispatch(tb, [mv('read_tool', name=TOOL)])
        obs = json.loads(rows[0]['observation'])
        self.assertEqual((obs['tool'], obs['virtual'], obs['version']), (TOOL, True, 1))
        self.assertFalse((self.root / 'tools' / TOOL).exists())
        self.assertEqual((tb.spy, self.reads), ([], []))

    def test_unknown_and_other_names_never_reader(self):
        tb = self.box()
        rows = self.dispatch(tb, [mv('scope_source_reader', path=P0), mv('Scope_Source_Read', path=P0),
                                  mv('read_tool', name='other_tool')])
        self.assertTrue(rows[0]['observation'].startswith("error: no tool 'scope_source_reader'"))
        self.assertTrue(rows[1]['observation'].startswith("error: no tool 'Scope_Source_Read'"))
        self.assertEqual(json.loads(rows[2]['observation']), {'spy': 'read', 'name': 'other_tool'})
        self.assertEqual(self.reads, [])

    def test_customer_text_never_reads(self):
        tb = self.box()
        ev = kit.Event('human', 'a person in your app (cust)', f'please run {TOOL} path={P0}')
        rows = self.dispatch(tb, [], events=[ev])
        self.assertEqual(rows, [])
        self.assertEqual((self.reads, tb.spy), ([], []))


class FullChainTest(Base):
    def test_desk_gated_chain_dispatch(self):
        import market_runtime
        import scope_forge_gate as gate_mod
        gate = gate_mod.Gate(gate_mod.test_config(self.root / 'gate'))
        gate_before, live_before = gate.status(), gate_mod.Gate(gate_mod.LIVE).status()
        cm = market_runtime.installed(kit, None)
        cm.__enter__()
        try:
            desk = kit.Toolbox
            self.assertEqual(desk.__qualname__, 'installed.<locals>.DeskToolbox')
            gated = gate_mod.gated_toolbox(desk, gate)
            Cls = L.source_transport(gated, PINS)
            self.assertIs(Cls.__mro__[1], gated)
            self.assertIs(Cls.__mro__[2], desk)
            self.assertIn(SDK_TOOLBOX, Cls.__mro__)
            tb = Cls(self.root, self.ctx)
            self.assertEqual(tb.tools[TOOL]['perm'], dict(network=[], wallet=[], identity=[], write=[], handles=[]))
            self.assertEqual(tb.listing().count(TOOL), 1)
            self.assertTrue(tb.read(TOOL)['virtual'])
            text = (ROOT / P0).read_bytes().decode('utf-8')
            cases = [(dict(path=f'{REL}/../../../agent.json'), 'not_allowlisted'),
                     (dict(path='agent.json'), 'not_allowlisted'), (dict(path='.kit/app.key'), 'not_allowlisted'),
                     (dict(path=str(ROOT / P0)), 'not_allowlisted'),
                     (dict(path=P0, limit=L.MAX_READ + 1), 'bounds'), (dict(path=P0, offset=-1), 'bounds'),
                     (dict(path=P0, limit=-5), 'bounds'), (dict(path=P0, limit=0), 'bounds')]
            rows = self.dispatch(tb, [mv(TOOL, path=P0, offset=11, limit=50), mv('read_tool', name=TOOL)]
                                 + [mv(TOOL, **a) for a, _ in cases])
            self.assertEqual(json.loads(rows[0]['observation']), {'ok': True, 'result': dict(
                path=P0, sha256=PINS[P0], size=len(text), offset=11, text=text[11:61])})
            self.assertTrue(json.loads(rows[1]['observation'])['virtual'])
            for r, (_, err) in zip(rows[2:], cases):
                self.assertEqual(json.loads(r['observation']), {'ok': False, 'error': 'scope_source_read:' + err})
            self.assertEqual(len(rows), 2 + len(cases))
            sig2 = TripSigner()
            bad = L.source_transport(gated, dict(PINS, **{P0: '0' * 64}))(self.root, dict(self.ctx, signer=sig2))
            rows = self.dispatch(bad, [mv(TOOL, path=P0)])
            self.assertEqual(json.loads(rows[0]['observation']), {'ok': False, 'error': 'scope_source_read:sha_mismatch'})
            self.assertEqual(sig2.calls, [])
            # nonreader names: terminal SDK methods spied on the same initialized chain; reader never runs
            spy, n_reads = [], len(self.reads)
            with mock.patch.object(SDK_TOOLBOX, 'call', lambda s, n, a: spy.append(('call', n, a)) or {'ok': True, 'spy': 'call'}), \
                    mock.patch.object(SDK_TOOLBOX, 'run', lambda s, n, m, a=None, d=None: spy.append(('run', n, m, a, d)) or {'ok': True, 'spy': 'run'}), \
                    mock.patch.object(SDK_TOOLBOX, 'read', lambda s, n: spy.append(('read', n)) or {'spy': 'read'}):
                for n in ('other_tool', 'Scope_Source_Read', 'scope_source_reader'):
                    self.assertEqual(tb.read(n), {'spy': 'read'})
                    self.assertEqual(spy[-1], ('read', n))
                    out = tb.call(n, {'path': P0})
                    self.assertIn(('call', n, {'path': P0}), spy)
                    self.assertEqual(out, {'ok': True, 'spy': 'call'})
                    k = len(spy)
                    out = tb.run(n, 'call', {'path': P0})
                    if len(spy) > k:                    # passed the gate: exact terminal delegation
                        self.assertEqual((out, spy[-1]), ({'ok': True, 'spy': 'run'}, ('run', n, 'call', {'path': P0}, None)))
                    else:                               # refused by the gate before the terminal; never a read
                        self.assertIs(out.get('ok'), False)
                        self.assertNotIn('result', out)
            self.assertEqual(len(self.reads), n_reads)
        finally:
            cm.__exit__(None, None, None)
        self.assertIs(kit.Toolbox, SDK_TOOLBOX)
        self.assertEqual(gate.status(), gate_before)
        self.assertEqual(gate_mod.Gate(gate_mod.LIVE).status(), live_before)
        self.assertFalse((self.root / 'tools' / TOOL).exists())


if __name__ == '__main__':
    unittest.main()
