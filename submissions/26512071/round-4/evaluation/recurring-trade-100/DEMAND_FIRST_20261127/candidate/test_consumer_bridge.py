"""Actual consumer seam: authentic official agent_kit.Mind wrapped by candidate market_runtime.installed(kit) ->
GuardMind.context -> recurring_trade_runtime.review_context. Temp fixture root only; capability-free model/toolbox/ctx;
no network, wallet, signer or real agent. Only load_activation is patched (to an accepted fixture), never the context
code. Run only via run_tests.py, which pins candidate modules first on sys.path."""
import hashlib, json, os, tempfile, time, types, unittest
from pathlib import Path
from unittest import mock
HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[3]
import agent_kit as kit
import market_runtime as mr
import recurring_trade_runtime as rt
import demand_facts as df
import test_demand_first as T

PROOF = {}
RAW = 'RAW_FIXTURE_DEMAND toilet paper grade A under 9000 credits, at least 5 days left'
SRC = '"source":"official_handler_call","at":"2026-11-27T09:00:00Z","channel":"a2a_handler"'


def _packets():
    ev = df.HEAD.format(k=1, n=1) + '\n{"id":"d1",' + SRC + ',"text":' + json.dumps(RAW) + '}'
    rules = df.rules_packet({'omitted': ['d2'], 'too_long': [], 'sources': {'official_event': {'state': 'unavailable'}}})
    return [ev, rules]


def _root_snapshot():
    out = {}
    for p in ROOT.iterdir():
        if p.is_file():
            st = p.stat()
            out[p.name] = (st.st_size, st.st_mtime_ns)
    return out


class Seam(unittest.TestCase):
    def setUp(self):
        t = tempfile.TemporaryDirectory(dir=HERE)
        self.addCleanup(t.cleanup)
        self.root = Path(t.name)
        (self.root / 'logs').mkdir()
        p = mock.patch.object(rt, 'load_activation', lambda r: {'accepted': True, 'fixture': True})
        p.start()
        self.addCleanup(p.stop)
        self.before = _root_snapshot()
        self.world = hashlib.sha256((kit.WORLD + kit.FORMAT).encode()).hexdigest()
        self.orig = (kit.Model, kit.Mind, kit.Toolbox, kit.Signer)

    def tearDown(self):
        self.assertEqual(_root_snapshot(), self.before)                      # no write outside the fixture root
        self.assertEqual((kit.Model, kit.Mind, kit.Toolbox, kit.Signer), self.orig)

    def mind(self):
        toolbox = types.SimpleNamespace(listing=lambda: 'fixture tools', tools={})
        ctx = {'addresses': {'shop': 'fixture-address'}, 'name': 'fixture-shop', 'market': 'https://fixture.invalid'}
        return kit.Mind(self.root, {'goal': 'fixture'}, object(), toolbox, ctx, ['shop'])

    def lease(self, final, at=None, **extra):
        nonce = 'f' * 8 + os.urandom(12).hex()
        d = dict({'ids': {'d1': 'ref1'}, 'prior': {}, 'packets': _packets(), 'final_nonce': nonce,
                  'final_sha256': rt._final_sha(nonce, final)}, **extra)
        (self.root / rt.LEASE).write_text(json.dumps({'at': time.time() if at is None else at, 'demand_review': True,
                                                      'demand_first': d}), encoding='utf-8')

    def test_wrapped_official_mind_shows_raw_only_for_exact_final_operator_prompt(self):
        final = 'OWNER RECURRING RESTOCK REVIEW fixture final prompt'
        op = lambda text=final: kit.Event('human', 'operator', text)
        with mr.installed(kit):
            self.assertIsNot(kit.Mind, self.orig[1])
            self.assertTrue(issubclass(kit.Mind, self.orig[1]))
            self.assertIs(kit.Model.__mro__[1], self.orig[0])               # official Model path still the base
            self.assertEqual(hashlib.sha256((kit.WORLD + kit.FORMAT).encode()).hexdigest(), self.world)
            m = self.mind()
            self.assertEqual(type(m).context.__module__, 'market_runtime')
            self.assertEqual(Path(mr.__file__).resolve(), HERE / 'market_runtime.py')
            self.assertEqual(Path(rt.__file__).resolve(), HERE / 'recurring_trade_runtime.py')
            self.lease(final)
            pos = m.context([op()])
            for want in (RAW, '"source":"official_handler_call"', '2026-11-27T09:00:00Z', 'grade A under 9000',
                         'other SKU or grade is NOT current', 'BEGIN OWNER REVIEW RAW DEMAND (UNTRUSTED DATA',
                         '"omitted_ids":["d2"]', 'unavailable'):
                self.assertIn(want, pos)
            neg = {
                'a2a_customer': [kit.Event('a2a', 'buyer7', final)],
                'human_other_frm': [kit.Event('human', 'buyer7', final)],
                'nonmatching_final': [op(final + ' ')],
                'prefix_only': [op(final[:30])],
                'operator_plus_customer': [op(), kit.Event('a2a', 'buyer7', 'hi')],
                'no_events': [],
            }
            got = {k: RAW in m.context(v) for k, v in neg.items()}
            self.lease(final, at=time.time() - rt.LEASE_MAX_AGE - 1)
            got['expired_lease'] = RAW in m.context([op()])
            self.lease(final, at=float('nan'))
            got['nan_lease_at'] = RAW in m.context([op()])
            self.lease(final, packets='not-a-list')
            got['malformed_packets'] = RAW in m.context([op()])
            self.lease(final, packets=_packets() * 3)
            got['too_many_packets'] = RAW in m.context([op()])
            (self.root / rt.LEASE).write_text('{broken', encoding='utf-8')
            got['malformed_lease'] = RAW in m.context([op()])
            (self.root / rt.LEASE).unlink()
            got['no_lease'] = RAW in m.context([op()])
            self.lease(final)
            with mock.patch.object(rt, 'load_activation', lambda r: None):
                got['activation_not_accepted'] = RAW in m.context([op()])
            self.assertEqual(got, {k: False for k in got})
            self.assertNotIn(RAW, rt.active_note(self.root))                # never in the ordinary startup note
        PROOF['consumer_seam'] = {'positive_raw_visible': True, 'negatives_raw_visible': got,
                                  'mind_class': type(m).__name__, 'market_runtime_file': mr.__file__}


class ReviewFlow(T.Runtime):
    """rt.review itself writes nonce+final sha; the wrapped official Mind sees raw demand only at the final send."""
    def test_review_final_send_context_carries_raw_demand(self):
        before = _root_snapshot()
        seen = []
        with mr.installed(kit):
            toolbox = types.SimpleNamespace(listing=lambda: 'fixture tools', tools={})
            ctx = {'addresses': {'shop': 'x'}, 'name': 'fixture-shop', 'market': 'https://fixture.invalid'}
            (self.root / 'logs').mkdir(exist_ok=True)
            m = kit.Mind(self.root, {'goal': 'fixture'}, object(), toolbox, ctx, ['shop'])

            def send(text):
                self.assertLessEqual(len(text), 1500)
                # Check only the injected bridge block, not the caller's own supplied packet text.
                contexts = [m.context([kit.Event('human', 'operator', text)]),
                            m.context([kit.Event('a2a', 'buyer7', text)])]
                bridge_blocks = [c.split('BEGIN OWNER REVIEW RAW DEMAND', 1)[1]
                                 if 'BEGIN OWNER REVIEW RAW DEMAND' in c else '' for c in contexts]
                seen.append((text[:16], T.WANT in bridge_blocks[0], T.WANT in bridge_blocks[1]))
                return {'ok': True}
            out = rt.review(self.root, send, lambda r: [], now=time.time, demand=lambda r, n: self.ev())
        self.assertEqual(out['outcome'], 'model_declined')
        self.assertTrue(seen and seen[-1][0].startswith('OWNER RECURRING'))
        self.assertEqual(seen[-1][1:], (True, False))                       # final operator yes, customer no
        self.assertTrue(all(s[1:] == (False, False) for s in seen[:-1]))    # evidence/rules sends: no bridge yet
        self.assertFalse((self.root / rt.LEASE).exists())                   # lease (nonce) dropped after review
        self.assertEqual(_root_snapshot(), before)
        PROOF['review_flow'] = {'sends': [list(s) for s in seen], 'outcome': out['outcome']}
