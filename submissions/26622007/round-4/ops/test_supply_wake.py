"""python3 -I ops/test_supply_wake.py: the kit's own loop sleeps the main run until its timer (up to 3600 s) or a
message, and since 11/27 customers' A2A messages go to parallel runs, so a long main sleep went past supply windows
(11/29 18:05:59 sleep 3600: the 18:23, 18:43 and 19:00 windows had no buy call). The wrapper wakes the main run when
the next window opens (seen in any tool's restock), or at two points of the 20-minute slot when it is not known."""
import sys
import tempfile
import types
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import agent_kit_records as rec                             # noqa: E402

SLOT = 1795944000                                           # 11/29 18:20:00 KST, a multiple of 1200
NOW = [SLOT]


def fake_kit():
    class Mind:
        def __init__(self):
            self.pending, self.wake_at, self.asked = {}, 0.0, None

        def deliver(self, ev):
            self.pending[ev.id] = ev
            return ev

        def reply(self, args):
            return 'sent'

        def fresh(self):
            return []

        def loop(self):
            pass

        def run_once(self, events):                         # the kit: a sleep move sets wake_at and ends the run
            self.wake_at = NOW[0] + self.asked

        def step_log(self, entry):
            pass

    class Toolbox:
        def __init__(self, answers):
            self.tools, self.answers = {n: {'perm': {}} for n in answers}, answers

        def call(self, name, args):
            if name == 'boom':
                raise RuntimeError('tool crashed')
            return self.answers[name]

    lines = []
    return types.SimpleNamespace(Mind=Mind, Toolbox=Toolbox, mk=types.SimpleNamespace(LOG_MAX=20_000_000),
                                 log=lines.append, lines=lines)


def restock(o, open_=False):
    return {'ok': True, 'result': {'balance': 1, 'restock': {'open': open_, 'opens_at': o, 'closes_at': o + 180}}}


def main():
    rec.time_now = lambda: NOW[0]
    with tempfile.TemporaryDirectory() as d:
        ak = fake_kit()
        names = rec.install(ak, Path(d) / 'logs')
        assert 'Mind.run_once(supply wake)' in names, names
        m = ak.Mind()

        def sleep(at, secs, mind=m):
            NOW[0] = at
            mind.asked = secs
            ak.Mind.run_once(mind, [])
            return mind.wake_at

        # no window seen yet: the two points of this slot that catch any window (opens 0 to 300 s in, open 180 s)
        assert sleep(SLOT + 10, 3600) == SLOT + 150
        assert sleep(SLOT + 200, 3600) == SLOT + 305
        assert sleep(SLOT + 400, 3600) == SLOT + 1200 + 150
        # the 18:05:59 case: food_candidates said the next window opens 18:23:31 -> woken 3 s after it opens
        o = SLOT + 211                                      # 1795944211
        tb = ak.Toolbox({'food_candidates': restock(o), 'shop_snapshot': {'ok': True, 'result': {
            '/api/inventory': {'status': 200, 'body': {'restock': {'open': False, 'opens_at': o - 1243, 'closes_at': o - 1063}}}}},
            'check_item_inventory': {'ok': True, 'result': {'ok': True, 'restock': 'soon'}},
            'later': restock(o + 1210), 'boom': None})
        NOW[0] = SLOT - 841                                 # 18:05:59
        assert tb.call('food_candidates', {}) == restock(o)                     # the tool's answer is unchanged
        assert sleep(SLOT - 841, 3600) == o + 3
        assert any('supply window' in str(x) for x in ak.lines), ak.lines
        tb.call('shop_snapshot', {})                        # an older window (nested, as shop_snapshot gives it) is not taken
        tb.call('check_item_inventory', {})                 # restock that is not a window: ignored, no error
        assert sleep(SLOT - 841, 3600) == o + 3
        # a short sleep stays as asked; the wake is only ever moved earlier
        assert sleep(SLOT - 841, 60) == SLOT - 841 + 60
        # in the open window, after buying: this slot's window is done -> the next slot's points (not a hot loop)
        assert sleep(o + 100, 3600) == SLOT + 1200 + 150
        assert sleep(o + 100, 3600) > NOW[0]
        # the next window known -> 3 s after it opens
        tb.call('later', {})
        assert sleep(o + 100, 3600) == o + 1210 + 3
        # a run of one customer (a copy of the mind with par_home) keeps the kit's own value
        w = ak.Mind()
        w.par_home = m
        assert sleep(o + 100, 3600, w) == o + 100 + 3600
        # a tool that raises still raises (the record never swallows it)
        try:
            tb.call('boom', {})
            raise AssertionError('no raise')
        except RuntimeError:
            pass
        # a broken clock or value never stops the kit: the kit's own wake stays
        rec.time_now = lambda: 'x'
        NOW[0] = SLOT
        m.asked = 3600
        ak.Mind.run_once(m, [])
        assert m.wake_at == SLOT + 3600
    print('ok')


if __name__ == '__main__':
    main()
