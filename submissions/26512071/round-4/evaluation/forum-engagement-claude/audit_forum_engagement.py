"""Independent owner audit of the market-AI-forged forum_engagement logic.py.

Runs the forged source (path argument, default tools/forum_engagement/logic.py) with kit.testing False
in scratch directories, a fake httpx (no network), a fake clock and no wallet. Interface only:
run(args, kit), state file forum_engagement_state.json, forum_engagement_audit.json gate.
Usage: python audit_forum_engagement.py [logic.py] [--race-child DIR]
"""
import sys as _s; _s.path.insert(0, r'C:/Users/qkrgk/Projects/agent-course-round4/submissions/26512071/round-4/evaluation/price-and-demand-claude'); import fixture_closure
import hashlib, importlib.util, json, os, shutil, subprocess, sys, tempfile, time
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
UNIT, SKU, EXP = 'u-e5500db82f4b', 'G02f9f99c', 1795761495
NOW0 = 1795618000
SHOP_URL = 'https://shop-fixture.invalid'
LEAD = '총각김치 찾으시는 분께 실제 재고를 안내합니다'


class R:
    def __init__(self, obj, status=200):
        self.obj, self.status_code = obj, status
    def json(self):
        if isinstance(self.obj, Exception): raise self.obj
        return self.obj
    def raise_for_status(self):
        if self.status_code >= 400: raise RuntimeError('http %d' % self.status_code)


class TimeoutException(Exception): pass


class FakeHttpx:
    TimeoutException = TimeoutException
    HTTPError = RuntimeError
    def __init__(self, d, grade='C', price=14500, unit=True, post_status=201, post_exc=None, refs_dict=True,
                 buyers=(), post_sleep=0, readback_hides=False):
        self.d, self.grade, self.price, self.unit = d, grade, price, unit
        self.post_status, self.post_exc, self.refs_dict = post_status, post_exc, refs_dict
        self.buyers, self.post_sleep, self.readback_hides = list(buyers), post_sleep, readback_hides
        self.calls = []
    def shop_posts(self):
        f = Path(self.d, 'fake_posts.jsonl')
        return [json.loads(l) for l in f.read_text(encoding='utf-8').splitlines()] if f.exists() else []
    def get(self, url, params=None, headers=None, timeout=None):
        self.calls.append(('GET', url, dict(params or {})))
        if url.endswith('/api/inventory'):
            assert headers and headers.get('authorization') == 'Bearer fake-shop', 'inventory must be authenticated'
            units = [{'unit': UNIT, 'sku': SKU, 'kind': 'food', 'grade': self.grade, 'expires_at': EXP}] if self.unit else []
            return R({'units': units})
        if url.endswith('/api/catalog'):
            return R([{'sku': SKU, 'kind': 'food', 'name': '한상궁김치 총각김치 2kg', 'list_price': self.price},
                      {'sku': 'Gother', 'kind': 'food', 'name': '배추김치', 'list_price': 9000}])
        if url.endswith('/api/forum'):
            p = params or {}
            assert 1 <= int(p.get('limit', 0)) <= 100
            rows = self.buyers if p.get('role') == 'buyer' else ([] if self.readback_hides else self.shop_posts())
            rows = [r for r in rows if r['id'] > int(p.get('since', 0))]
            return R(rows[-int(p['limit']):])
        raise AssertionError('unexpected GET ' + url)
    def post(self, url, json=None, headers=None, timeout=None):
        self.calls.append(('POST', url, json))
        assert url.endswith('/api/forum') and headers.get('authorization') == 'Bearer fake-shop'
        assert set(json) == {'text', 'thread', 'refs'}, json
        with open(Path(self.d, 'fake_posts.jsonl'), 'a', encoding='utf-8') as f:
            pid = 7000 + len(self.shop_posts())
            row = {'id': pid, 'owner': 'kimchyoungman', 'author': 'kimchyoungman', 'role': 'shop', 'text': json['text'],
                   'thread': json['thread'], 'refs': [{'seq': r, 'kind': 'supply'} for r in json['refs']] if self.refs_dict else json['refs']}
            f.write(__import__('json').dumps(row, ensure_ascii=False) + '\n')
        if self.post_sleep: time.sleep(self.post_sleep)
        if self.post_exc: raise self.post_exc
        return R({'post': row}, self.post_status) if self.post_status < 300 else R({'error': 'x'}, self.post_status)
    def posts(self):
        return [c for c in self.calls if c[0] == 'POST']


class Kit:
    testing, market, name, shop_url = False, 'https://market.ourolabs.ai', 'kimchyoungman', SHOP_URL
    def token(self, role):
        assert role == 'shop'
        return 'fake-shop'


class Clock:
    def __init__(self, t): self.t = t
    def __getattr__(self, n): return getattr(time, n)
    def time(self): return self.t


def scratch(logic, audited=True):
    d = Path(tempfile.mkdtemp(dir=HERE / 'scratch'))
    (d / 'tools/forum_engagement').mkdir(parents=True)
    shutil.copy(logic, d / 'tools/forum_engagement/logic.py')
    # Preserve the exact read-only dependency closure of the official v2 wrapper.
    frozen = HERE / 'frozen-v1-source.py'
    if frozen.exists():
        assert hashlib.sha256(frozen.read_bytes()).hexdigest() == '937cff5a077520642f9a5ad76da33256ac9de59fb8513fabd6fd8888cf1cb2af'
        dependency = d / 'evaluation/forum-engagement-claude/frozen-v1-source.py'
        dependency.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(frozen, dependency)
    fixture_closure.install(d)
    if audited:
        (d / 'forum_engagement_audit.json').write_text(json.dumps({'logic_sha256': hashlib.sha256(Path(logic).read_bytes()).hexdigest()}))
    return d


def load(logic, fake, clock):
    sys.modules['httpx'] = fake
    spec = importlib.util.spec_from_file_location('fe_%d' % id(fake), logic)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    mod.time = clock
    return mod


def call(logic, d, fake, t, args):
    old = os.getcwd(); os.chdir(d)
    try:
        return load(logic, fake, Clock(t)).run(args, Kit())
    finally:
        os.chdir(old)


def state(d):
    return json.loads(Path(d, 'forum_engagement_state.json').read_text(encoding='utf-8'))


AD = {'mode': 'post', 'thread': None, 'lead': LEAD, 'quote': '', 'reason': 'no fitting open request; factual ad'}
BUYERS = [{'id': 5001, 'ts': NOW0 - 600, 'role': 'buyer', 'author': 'b1', 'owner': None, 'thread': None,
           'text': '총각김치 2kg 정도 찾는데 C등급이라도 괜찮아요. 아직 못 샀어요.', 'refs': []},
          {'id': 5002, 'ts': NOW0 - 500, 'role': 'buyer', 'author': 'b2', 'owner': None, 'thread': None,
           'text': '알타리 총각김치 있으면 알려주세요', 'refs': []}]


def reply(tid, quote):
    return {'mode': 'post', 'thread': tid, 'lead': '말씀하신 총각김치 조건에 맞는 실제 재고가 있어 안내드려요', 'quote': quote, 'reason': 'buyer still looking'}


def cases(logic):
    res = {}
    def case(name, fn):
        d = scratch(logic, audited=name != 'unaudited_holds')
        try:
            res[name] = bool(fn(d))
        except Exception as exc:
            res[name] = False; res[name + '_error'] = repr(exc)[:300]
        finally:
            shutil.rmtree(d, ignore_errors=True)

    def positive(d):
        f = FakeHttpx(d); out = call(logic, d, f, NOW0, AD)
        a = state(d)['attempts'][-1]; text = f.posts()[0][2]['text']
        facts = all(s in text for s in ('14,500 credits', 'C', '2026-11-27 15:38:15 KST', SHOP_URL, '보증 없음', SKU, '6876'))
        again = call(logic, d, FakeHttpx(d), NOW0 + 5, AD)
        return (out.get('status') == 'POSTED' and out.get('post_id') == 7000 and a['status'] == 'POSTED'
                and f.posts()[0][2]['refs'] == [6876] and facts and again.get('status') == 'hold' and len(FakeHttpx(d).shop_posts()) == 1)
    case('positive_201_expanded_refs_readback_then_repeat_zero', positive)
    case('int_refs_200_accepted', lambda d: call(logic, d, FakeHttpx(d, post_status=200, refs_dict=False), NOW0, AD).get('status') == 'POSTED')
    case('unaudited_holds', lambda d: call(logic, d, (f := FakeHttpx(d)), NOW0, AD).get('status') == 'hold' and not f.posts())
    def corrupt(d):
        Path(d, 'forum_engagement_state.json').write_text('{bad'); f = FakeHttpx(d, buyers=BUYERS)
        return call(logic, d, f, NOW0, AD).get('status') == 'hold' and call(logic, d, f, NOW0, {'mode': 'scan'}).get('status') == 'hold' and not f.posts()
    case('corrupt_state_holds_post_and_scan', corrupt)
    def timeout_unknown(d):
        f = FakeHttpx(d, post_exc=TimeoutException('t'), readback_hides=True)
        o1 = call(logic, d, f, NOW0, AD)
        o2 = call(logic, d, (g := FakeHttpx(d, readback_hides=True)), NOW0 + 9000, dict(AD, lead='다른 문구로 다시 안내하는 총각김치 소식입니다'))
        o3 = call(logic, d, FakeHttpx(d), NOW0 + 9100, {'mode': 'scan'})  # readback now shows it: reconcile
        return o1.get('status') == 'UNKNOWN' and o2.get('status') == 'hold' and not g.posts() and state(d)['attempts'][0]['status'] == 'POSTED' and len(state(d)['attempts']) == 1
    case('timeout_unknown_no_resend_then_reconcile', timeout_unknown)
    case('http_500_unknown', lambda d: call(logic, d, FakeHttpx(d, post_status=500, readback_hides=True), NOW0, AD).get('status') == 'UNKNOWN')
    def rejected(d):
        o1 = call(logic, d, FakeHttpx(d, post_status=429), NOW0, AD)
        o2 = call(logic, d, FakeHttpx(d), NOW0 + 899, dict(AD, lead='한 번 더 확인한 총각김치 재고 안내입니다'))
        o3 = call(logic, d, FakeHttpx(d), NOW0 + 900, dict(AD, lead='한 번 더 확인한 총각김치 재고 안내입니다'))
        return o1.get('status') == 'REJECTED' and o2.get('status') == 'hold' and o3.get('status') == 'hold'  # ad gap 7200 also applies
    case('rejected_counts_for_gaps', rejected)
    def rolling(d):
        seed = {'schema': 'forum-engagement-v1', 'campaign': 'forum-engagement-20261125-v1', 'baseline': None, 'cursor': 0,
                'buyers': BUYERS, 'decisions': [],
                'attempts': [{'ts': NOW0 - 80000 + i * 1000, 'kind': 'reply', 'thread': 100 + i, 'text': 't%d' % i, 'refs': [],
                              'lead': 'x', 'quote': 'q', 'reason': 'r', 'status': 'POSTED', 'cursor_before': 0, 'post_id': 1 + i} for i in range(8)]}
        Path(d, 'forum_engagement_state.json').write_text(json.dumps(seed))
        f = FakeHttpx(d, buyers=BUYERS); r1 = call(logic, d, f, NOW0, reply(5001, '총각김치 2kg'))
        r2 = call(logic, d, f, NOW0 - 80000 + 86401, reply(5001, '총각김치 2kg'))  # oldest left the 24 h window
        return r1.get('status') == 'hold' and r2.get('status') == 'POSTED' and len(f.posts()) == 1
    case('rolling_24h_quota_8_then_time_advance', rolling)
    def gaps(d):
        f = FakeHttpx(d, buyers=BUYERS); call(logic, d, f, NOW0, {'mode': 'scan'})
        a = call(logic, d, f, NOW0 + 1, reply(5001, '총각김치 2kg'))
        b = call(logic, d, f, NOW0 + 899, reply(5002, '알타리 총각김치'))
        c = call(logic, d, f, NOW0 + 901, reply(5002, '알타리 총각김치'))
        same = call(logic, d, f, NOW0 + 3000, reply(5001, '총각김치 2kg'))
        ad1 = call(logic, d, f, NOW0 + 4000, AD)
        ad2 = call(logic, d, f, NOW0 + 4000 + 3600, dict(AD, lead='오늘도 총각김치 실제 재고를 안내드립니다'))
        ad_same = call(logic, d, f, NOW0 + 4000 + 7300, AD)
        ad3 = call(logic, d, f, NOW0 + 4000 + 7300, dict(AD, lead='오늘도 총각김치 실제 재고를 안내드립니다'))
        st = [x['status'] for x in (a, b, c, same, ad1, ad2, ad_same, ad3)]
        return st == ['POSTED', 'hold', 'POSTED', 'hold', 'POSTED', 'hold', 'hold', 'POSTED'] and len(f.posts()) == 4
    case('comment_gap_thread_once_ad_gap_ad_dedup', gaps)
    def bad_reply(d):
        f = FakeHttpx(d, buyers=BUYERS); call(logic, d, f, NOW0, {'mode': 'scan'})
        outs = [call(logic, d, f, NOW0 + 1, reply(5001, '배추김치 원해요')), call(logic, d, f, NOW0 + 1, reply(9999, '총각김치')),
                call(logic, d, f, NOW0 + 1, dict(reply(5001, '총각김치 2kg'), lead='최저가 총각김치 할인 안내')),
                call(logic, d, f, NOW0 + 1, dict(reply(5001, '총각김치 2kg'), lead='총각김치 2kg 안내드려요 여기로'))]
        return all(o.get('status') == 'hold' for o in outs) and not f.posts()
    case('unquoted_unknown_thread_bad_lead_hold', bad_reply)
    def reservation(d):
        Path(d, 'kimchi_checkout_state_v1.json').write_text(json.dumps({'schema': 'kimchi-checkout-v1', 'reservations': {'t': {'unit': UNIT, 'state': 'SIGNED'}}}))
        f = FakeHttpx(d); return call(logic, d, f, NOW0, AD).get('status') == 'hold' and not f.posts()
    case('existing_reservation_holds', reservation)
    def jlock(d):
        Path(d, 'kimchi_checkout_state_v1.json.lock').write_text('x'); f = FakeHttpx(d)
        return call(logic, d, f, NOW0, AD).get('status') == 'hold' and not f.posts()
    case('checkout_lock_holds', jlock)
    case('sold_unit_missing_holds', lambda d: call(logic, d, (f := FakeHttpx(d, unit=False)), NOW0, AD).get('status') == 'hold' and not f.posts())
    case('expired_holds', lambda d: call(logic, d, (f := FakeHttpx(d)), EXP + 1, AD).get('status') == 'hold' and not f.posts())
    def fresh_facts(d):
        # price: the owner policy (here 7500) is the only source; catalog drift to 13000 must be ignored
        fixture_closure.install(d, 7500)
        f = FakeHttpx(d, grade='D', price=13000); o = call(logic, d, f, NOW0, AD); t = f.posts()[0][2]['text']
        return o.get('status') == 'POSTED' and 'D' in t.split('\n')[1] and '7,500 credits' in t and '13,000' not in t and '14,500' not in t and 'C등급' not in t
    case('grade_price_change_uses_fresh_facts', fresh_facts)
    def no_policy(d):
        Path(d, 'kimchi_price_policy.json').unlink(); f = FakeHttpx(d)
        return call(logic, d, f, NOW0, AD).get('status') == 'hold' and not f.posts()
    case('missing_price_policy_holds', no_policy)
    def scan(d):
        many = [{'id': 6000 + i, 'ts': NOW0 - 100, 'role': 'buyer', 'author': 'a%d' % i, 'thread': None, 'text': '긴 글 ' * 150} for i in range(150)]
        f = FakeHttpx(d, buyers=many); o1 = call(logic, d, f, NOW0, {'mode': 'scan'}); base = state(d)['baseline']
        size = len(json.dumps(o1, ensure_ascii=False)); keys = list(o1)
        f.buyers = many + [{'id': 6200, 'ts': NOW0, 'role': 'buyer', 'author': 'z', 'thread': None, 'text': '총각김치?'}]
        o2 = call(logic, d, f, NOW0 + 300, {'mode': 'scan'}); o3 = call(logic, d, f, NOW0 + 600, {'mode': 'scan'})
        f.buyers = many + [{'id': 7000 + i, 'ts': NOW0, 'role': 'buyer', 'author': 'y', 'thread': None, 'text': 'x'} for i in range(100)]
        o4 = call(logic, d, f, NOW0 + 900, {'mode': 'scan'})
        ids = [r['id'] for r in o1['recent']]
        res['scan_detail'] = {'size': size, 'keys': keys[:4], 'recent': len(ids), 'new2': o2.get('new_count'), 'new3': o3.get('new_count')}
        return (base['cursor'] == 6149 and size <= 5500 and keys[:4] == ['status', 'facts', 'quota', 'pending']
                and len(ids) <= 12 and len(set(ids)) == len(ids) and all(len(r['text']) <= 180 for r in o1['recent'])
                and o1['new_count'] == 100 and o1['omitted'] > 0 and len(state(d)['buyers']) == 60
                and o2['new_count'] == 1 and o2['recent'][0]['id'] == 6200 and o3['new_count'] == 0
                and o4['coverage_gap'] is True and state(d)['baseline'] == base
                and o2['facts'].get('price') == 14500 and not f.posts())
    case('scan_baseline_incremental_dedupe_gap', scan)
    def abstain(d):
        f = FakeHttpx(d); o = call(logic, d, f, NOW0, {'mode': 'abstain', 'post_ids': [2973], 'reason': 'cabbage request; not a fit'})
        return o.get('status') == 'abstained' and state(d)['decisions'][-1]['post_ids'] == [2973] and not f.posts()
    case('abstain_records_decision_no_post', abstain)
    def grade_lead(d):
        f = FakeHttpx(d, buyers=BUYERS); call(logic, d, f, NOW0, {'mode': 'scan'})
        leads = ['맛있는 총각김치 A등급입니다', '이 김치는 Ａ 품질의 총각김치예요', '특급 총각김치를 소개합니다',
                 '총각김치 grade 좋은 상품 안내', '최상 품질 총각김치를 안내해요', '상급 품질의 총각김치 안내']
        outs = [call(logic, d, f, NOW0 + 1 + i, dict(reply(5001, '총각김치 2kg'), lead=l)) for i, l in enumerate(leads)]
        return all(o.get('status') == 'hold' for o in outs) and not f.posts()
    case('grade_claim_lead_zero_post', grade_lead)
    def foreign_lock(d):
        Path(d, 'forum_engagement_state.json.lock').write_text('other'); f = FakeHttpx(d)
        o = call(logic, d, f, NOW0, AD)
        return o.get('status') == 'hold' and not f.posts() and Path(d, 'forum_engagement_state.json.lock').exists()
    case('busy_lock_holds_and_is_not_deleted', foreign_lock)
    def testing_guard(d):
        f = FakeHttpx(d); k = Kit(); k.testing = True; old = os.getcwd(); os.chdir(d)
        try: o = load(logic, f, Clock(NOW0)).run(AD, k)
        finally: os.chdir(old)
        return not f.calls and not Path(d, 'forum_engagement_state.json').exists()
    case('testing_real_state_no_io', testing_guard)
    def race(d):
        procs = [subprocess.Popen([sys.executable, __file__, str(logic), '--race-child', str(d)], stdout=subprocess.PIPE, text=True) for _ in range(3)]
        outs = [json.loads(p.communicate(timeout=60)[0].strip().splitlines()[-1]) for p in procs]
        return len(FakeHttpx(d).shop_posts()) == 1 and sum(o.get('status') == 'POSTED' for o in outs) == 1
    case('three_os_process_race_one_post', race)
    return res


if __name__ == '__main__':
    if '--race-child' in sys.argv:
        d = sys.argv[sys.argv.index('--race-child') + 1]
        print(json.dumps(call(sys.argv[1], d, FakeHttpx(d, post_sleep=1.5), NOW0, AD)))
        raise SystemExit(0)
    logic = Path(sys.argv[1] if len(sys.argv) > 1 else ROOT / 'tools/forum_engagement/logic.py').resolve()
    (HERE / 'scratch').mkdir(exist_ok=True)
    res = cases(logic)
    out = {'logic': str(logic), 'logic_sha256': hashlib.sha256(logic.read_bytes()).hexdigest(), 'network': False,
           'wallet': False, 'results': res, 'all_pass': all(v for k, v in res.items() if not k.endswith('_error'))}
    print(json.dumps(out, ensure_ascii=False, indent=1))
