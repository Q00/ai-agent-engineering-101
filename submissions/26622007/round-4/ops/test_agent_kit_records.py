"""python3 -I ops/test_agent_kit_records.py: the wrapper records messages and decisions without changing the kit."""
import json
import sys
import tempfile
import types
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import agent_kit_records as rec                             # noqa: E402


def fake_kit():
    class Mind:
        def __init__(self):
            self.pending = {}

        def deliver(self, ev):
            self.pending[ev.id] = ev
            return ev

        def reply(self, args):
            ev = self.pending.pop(str(args.get('to')), None)
            return 'sent' if ev else 'error: no message'

        def step_log(self, entry):
            steps.append(entry)

    class Toolbox:
        def __init__(self, tools, answers):
            self.tools, self.answers = tools, answers

        def call(self, name, args):
            if name == 'boom':
                raise RuntimeError('tool crashed')
            return self.answers[name]

    steps, lines = [], []
    return types.SimpleNamespace(Mind=Mind, Toolbox=Toolbox, mk=types.SimpleNamespace(LOG_MAX=20_000_000),
                                 log=lines.append, steps=steps, lines=lines)


def rows(p):
    return [json.loads(l) for l in p.read_text().splitlines()] if p.exists() else []


def contact_masking(ak, logs):
    """A contact a customer left for a restock notice (restock_shoutout op contact) is in waitlist.json only: the
    kit's trajectory, its log and the local records carry a mask instead (대표님 11/25 07:42; review af47eb54 I1 I2)."""
    m = ak.Mind()
    jin = "an agent that says it is '진주댁-1a2b' (unverified: anyone can claim a name), over A2A"
    said = '콩나물 없으면 포럼 우유사랑-9f3c 로 불러 주세요'
    m.deliver(types.SimpleNamespace(id='m7', kind='a2a', frm=jin, text=said, data=None, task='t7'))
    # what the kit and the tools had already written before anyone knew this was a contact
    react, kitlog, lost = logs / 'react.jsonl', logs / 'agent-kit.log', logs / 'lost_deals.jsonl'
    react.write_text(json.dumps({'thought': '손님이 우유사랑-9f3c 로 불러 달라고 했다', 'action': 'restock_shoutout',
                                 'args': {'op': 'want', 'sku': 'MILK', 'last_message': said}, 'observation': '{}'}, ensure_ascii=False) + '\n', encoding='utf-8')
    kitlog.write_text('07:59:14 [mind] restock_shoutout | 우유사랑-9f3c 로 불러 달라고 함\n07:59:15 [market] tick\n', encoding='utf-8')
    lost.write_text(json.dumps({'customer': '진주댁-1a2b', 'last_message': said}, ensure_ascii=False) + '\n', encoding='utf-8')
    sizes = [p.stat().st_size for p in (react, kitlog, lost, logs / 'messages.jsonl')]
    tb = ak.Toolbox({'restock_shoutout': {'perm': {}}, 'reply_helper': {'perm': {}}},
                    {'restock_shoutout': {'ok': True, 'result': {'ok': True, 'saved': True}}})
    args = {'op': 'contact', 'customer': jin, 'sku': 'MILK', 'contact': '@우유사랑-9f3c'}
    assert tb.call('restock_shoutout', args) == {'ok': True, 'result': {'ok': True, 'saved': True}}     # the tool gets it as given
    assert args['contact'] == '@우유사랑-9f3c'
    m.step_log({'thought': '손님이 우유사랑-9f3c 를 남겼다', 'action': 'restock_shoutout', 'args': args, 'observation': '{"ok": true}'})
    ak.log('[mind] restock_shoutout | 연락처 우유사랑-9f3c 저장')
    assert m.reply({'to': 'm7', 'text': '네, 우유사랑-9f3c 님으로 적어 두었어요'}) == 'sent'
    files = [p.read_text(encoding='utf-8') for p in (react, kitlog, lost, logs / 'messages.jsonl')]
    seen = json.dumps([ak.steps, ak.lines], ensure_ascii=False) + ''.join(files)
    assert '우유사랑' not in seen, seen
    assert ak.steps[-1]['args'] == {'op': 'contact', 'customer': jin, 'sku': 'MILK', 'contact': rec.MASK}   # the rest of the step is kept
    # the files were masked in place: same size, same lines, every row still JSON, nothing else touched
    assert [p.stat().st_size for p in (react, kitlog, lost)] == sizes[:3]
    assert files[1].endswith('07:59:15 [market] tick\n') and '진주댁-1a2b' in files[3] and '콩나물 없으면 포럼' in files[3]
    for text in (files[0], files[2], files[3]):
        for line in text.splitlines():
            json.loads(line)
    # a contact that is just the customer's own market name is not a new secret: only the argument is masked
    tb.call('restock_shoutout', {'op': 'contact', 'customer': jin, 'sku': 'RICE', 'contact': '진주댁-1a2b'})
    ak.log('[market] 진주댁-1a2b asked for rice')
    assert ak.lines[-1] == '[market] 진주댁-1a2b asked for rice'
    # a crafted "contact" cannot blank the records: words the records are made of, and non-names, mask nothing else
    before = [p.read_bytes() for p in (react, kitlog, lost, logs / 'messages.jsonl')]
    for crafted in ('text', 'restock_shoutout', 'reply_helper', '": "', 'a2a', 'x' * 400, '{"dir', '철'):
        tb.call('restock_shoutout', {'op': 'contact', 'customer': jin, 'sku': 'RICE', 'contact': crafted})
        m.step_log({'thought': 'text a2a restock_shoutout', 'action': 'restock_shoutout',
                    'args': {'op': 'contact', 'contact': crafted, 'sku': 'RICE'}, 'observation': 'text'})
        assert ak.steps[-1] == {'thought': 'text a2a restock_shoutout', 'action': 'restock_shoutout',
                                'args': {'op': 'contact', 'contact': rec.MASK, 'sku': 'RICE'}, 'observation': 'text'}, ak.steps[-1]
    assert [p.read_bytes() for p in (react, kitlog, lost, logs / 'messages.jsonl')] == before
    # re-review 41b2dfbd I-2: nothing is searched for before the tool has taken the value as a contact
    refused = ak.Toolbox({'restock_shoutout': {'perm': {}}}, {'restock_shoutout': {'ok': True, 'result': {'ok': False, 'saved': False}}})
    lost.write_text(lost.read_text(encoding='utf-8') + json.dumps({'reason': '재고없음', 'item': '콩나물', 'sku': 'G1a2b3c4d'}, ensure_ascii=False) + '\n', encoding='utf-8')
    before = [p.read_bytes() for p in (react, kitlog, lost, logs / 'messages.jsonl')]
    for word in ('재고없음', '콩나물'):
        refused.call('restock_shoutout', {'op': 'contact', 'customer': jin, 'sku': 'RICE', 'contact': word})
        ak.log('[mind] log_lost_deal | 재고없음 콩나물')
        assert ak.lines[-1] == '[mind] log_lost_deal | 재고없음 콩나물'
    tb.call('restock_shoutout', {'op': 'contact', 'customer': jin, 'sku': 'RICE', 'contact': 'G1a2b3c4d'})   # a SKU id is no name
    assert [p.read_bytes() for p in (react, kitlog, lost, logs / 'messages.jsonl')] == before
    # I-1, I-3: JSON escapes in the rows already written: a newline then "oah" is no "noah" (and its backslash
    # must stay), a newline then "yms979" is "yms979"
    m.deliver(types.SimpleNamespace(id='m8', kind='a2a', frm=jin, text='hi\noah 그리고 a\tom', data=None, task='t8'))
    m.deliver(types.SimpleNamespace(id='m9', kind='a2a', frm=jin, text='제 포럼 이름은\nyms979 입니다\tyms979 맞아요 yms979', data=None, task='t9'))
    for word in ('noah', 'tom', 'yms979'):
        tb.call('restock_shoutout', {'op': 'contact', 'customer': jin, 'sku': 'RICE', 'contact': word})
    rows = [json.loads(line) for line in (logs / 'messages.jsonl').read_text(encoding='utf-8').splitlines()]   # every row still JSON
    texts = [r.get('text') for r in rows]
    assert 'hi\noah 그리고 a\tom' in texts, texts                                     # a newline then 'oah': no 'noah' was written
    assert not any('yms979' in str(t) for t in texts), texts
    # a two-letter Korean name is a contact the tool takes: it is masked too
    tb.call('restock_shoutout', {'op': 'contact', 'customer': jin, 'sku': 'EGG', 'contact': '철수'})
    ak.log('[mind] reply | 철수 님 연락처로 적었다')
    assert '철수' not in ak.lines[-1], ak.lines[-1]
    # the mask is for that conversation's minutes, not for good
    clock = rec.time.time
    rec.time.time = lambda: clock() + rec.MASK_SECONDS + 1
    try:
        ak.log('[market] 철수 is a common word again')
        assert ak.lines[-1] == '[market] 철수 is a common word again'
    finally:
        rec.time.time = clock


def main():
    ak = fake_kit()
    with tempfile.TemporaryDirectory() as d:
        logs = Path(d) / 'logs'
        names = rec.install(ak, logs)
        assert names == ['LOG_MAX', 'Mind.deliver', 'Mind.reply', 'Toolbox.call', 'Mind.step_log', 'log'], names
        assert ak.mk.LOG_MAX == rec.NO_ROLLOVER
        m = ak.Mind()
        ev = types.SimpleNamespace(id='m1', kind='human', frm='a person in your app (u1)', text='쌀 있어요? 9만이면 살게요',
                                   data=None, task=None)
        assert m.deliver(ev) is ev                                        # the kit's own result passes through
        assert m.reply({'to': 'm1', 'text': '네, 있어요', 'state': 'completed'}) == 'sent'
        assert m.reply({'to': 'm9', 'text': 'x'}).startswith('error')     # failed replies are not recorded
        tb = ak.Toolbox({'hello': {'perm': {'handles': ['a2a']}}, 'buy_food_lot': {'perm': {}}},
                        {'hello': {'ok': True, 'result': {'reply': '안녕하세요', 'state': 'completed'}},
                         'buy_food_lot': {'ok': True, 'result': {'ok': False, 'error': 'quote exceeds conservative break-even ceiling',
                                                                  'total': 130000, 'max_total': 119000, 'units': [{'storage': 12}]}},
                         'market_info': {'ok': True, 'result': {'x': 1}}})
        out = tb.call('hello', {'text': '두부 있나요', 'claimed_from': 'shop-z', 'task_id': 't1', 'data': {'offer': 5000}})
        assert out['result']['reply'] == '안녕하세요'
        tb.call('buy_food_lot', {'sku': 'G1', 'qty': 2})
        tb.call('market_info', {})                                        # not a decision tool: no record
        msgs = rows(logs / 'messages.jsonl')
        assert [(r['dir'], r.get('via'), r['text']) for r in msgs] == [
            ('in', None, '쌀 있어요? 9만이면 살게요'), ('out', None, '네, 있어요'),
            ('in', 'hello', '두부 있나요'), ('out', 'hello', '안녕하세요')], msgs
        assert msgs[0]['kind'] == 'human' and msgs[1]['state'] == 'completed' and msgs[2]['data'] == {'offer': 5000}
        dec = rows(logs / 'decisions.jsonl')
        assert len(dec) == 1 and dec[0]['tool'] == 'buy_food_lot' and dec[0]['ok'] is False and dec[0]['quote_refused'] is True
        assert dec[0]['result']['total'] == 130000 and dec[0]['result']['units'] == [{'storage': 12}]
        paid = ak.Toolbox({'buy_food_lot': {'perm': {}}},             # paid, then the finalize step failed: not a refusal
                          {'buy_food_lot': {'ok': True, 'result': {'ok': False, 'error': 'finalize failed', 'total': 9000,
                                                                   'tx_hash': '0x' + 'b' * 64}}})
        paid.call('buy_food_lot', {'sku': 'G2', 'qty': 2})
        dec = rows(logs / 'decisions.jsonl')
        assert len(dec) == 2 and dec[1]['quote_refused'] is False and dec[1]['result']['tx_hash'].startswith('0xb')
        contact_masking(ak, logs)
        # a record that cannot be written never stops the kit
        (logs / 'messages.jsonl').unlink()
        (logs / 'messages.jsonl').mkdir()
        assert m.deliver(types.SimpleNamespace(id='m2', kind='a2a', frm='x', text='y', data=None, task=None)).id == 'm2'
        try:
            tb.call('boom', {})
        except RuntimeError:
            pass
        else:
            raise AssertionError('the tool error must reach the kit unchanged')
        assert rec._dir_arg(['--market', 'm', '--dir', d]) == Path(d).resolve()
        assert rec._clip('가' * 9000) == '가' * rec.TEXT_MAX
    missed_messages()
    assert rec.held_result({'ok': False, 'code': 'no_quote', 'error': 'RAW TOOL OUTPUT'})['code'] == 'no_quote'
    assert 'RAW' not in str(rec.held_result({'ok': False, 'code': 'no_quote', 'error': 'RAW TOOL OUTPUT'}))
    info = {'checkouts': [{'order': 't-1', 'unit': 'u-370e4b80770a', 'price': 2392, 'age_s': 44, 'digest_hex': 'ab' * 32,
                           'paid': True, 'tx_hash': '0x' + '5' * 64, 'settle_pending': True, 'resendable': False,
                           'secret': 'RAW'},
                          {'order': 't-1; drop', 'unit': '<b>', 'price': '9', 'digest_hex': 'zz', 'paid': 'yes'}],
            'open_market_orders': [{'market_order': 'o-kk', 'age_s': 22, 'until': 1796095751, 'buyer': 'RAW'}],
            'chain_read': 'ok', 'market_read': 'weird', 'note': 'RAW'}
    pi = rec.pay_info(info)
    assert 'RAW' not in str(pi) and pi['market_read'] is None and pi['chain_read'] == 'ok', pi
    assert pi['earlier_checkouts'][0]['paid'] is True and pi['earlier_checkouts'][0]['tx_hash'] == '0x' + '5' * 64, pi
    assert rec.pay_info(dict(info, chain_read='partial'))['chain_read'] == 'partial'
    # owner-1555 (12/1 15:14 강원영-9994): a checkout the same customer got in another task is told as such
    assert pi['earlier_checkouts'][0]['same_inquiry'] is True, pi                    # not said: this inquiry (older tool)
    oth = rec.pay_info({'checkouts': [dict(info['checkouts'][0], same_inquiry=False)]})
    assert oth['earlier_checkouts'][0]['same_inquiry'] is False, oth
    hown = rec.held_result({'ok': False, 'code': 'unit_held', 'alternatives': [], 'held_until': 1796095751,
                            'own_other': True, 'own_order': 't-1'})
    assert hown['own_other'] is True and hown['own_order'] == 't-1' and '다른 대화' in hown['error'], hown
    hno = rec.held_result({'ok': False, 'code': 'unit_held', 'alternatives': [], 'held_until': 1796095751,
                           'own_other': 'yes', 'own_order': 't-1; drop'})
    assert hno['own_other'] is False and hno['own_order'] is None and '다른 대화' not in hno['error'], hno
    po = rec.held_result({'ok': False, 'code': 'already_paid', 'order': 't-1', 'refund_owed': True})
    assert '환불이 필요한 송금' in po['error'] and rec.PAY_LINE in po['error'], po
    refund = '0x' + '9' * 64
    paid_tx = '0x' + '5' * 64
    data = {'tx_hash': paid_tx, 'refund_owed': True, 'refund_tx_hashes': [refund, 'not a hash', refund]}
    row = rec.pay_info({'checkouts': [data]})['earlier_checkouts'][0]
    held = rec.held_result(dict(data, code='already_paid', order='t-1'))
    for result in (row, held):
        assert result['tx_hash'] == paid_tx and result['refund_tx_hashes'] == [refund], result
    bad = pi['earlier_checkouts'][1]
    assert bad['order'] is None and bad['unit'] is None and bad['price'] is None and bad['digest_hex'] is None, bad
    assert bad['paid'] is False and pi['open_market_orders'][0]['until_kst'], pi
    assert rec.pay_info('x') is None
    many = rec.pay_info({'checkouts': [{'order': 'paid-old', 'paid': True, 'same_inquiry': True}] +
                                      [{'order': f'new-{i}', 'paid': False, 'same_inquiry': True} for i in range(8)]})
    assert many['earlier_checkouts_omitted'] == 3 and len(many['earlier_checkouts']) == 6, many
    assert many['earlier_checkouts'][0]['order'] == 'paid-old' and many['earlier_checkouts'][0]['paid'], many
    pp = rec.held_result({'ok': False, 'code': 'already_paid', 'order': 't-1', 'tx_hash': '0x' + '5' * 64, 'error': 'RAW',
                          'payment_info': info})
    assert pp['code'] == 'already_paid' and 'RAW' not in str(pp) and rec.PAY_LINE in pp['error'], pp
    assert pp['order'] == 't-1' and pp['payment_info']['earlier_checkouts'][0]['paid'], pp
    hold = rec.held_result({'ok': False, 'code': 'resend_unavailable', 'reason': 'payment_unattributed',
                            'error': 'RAW', 'payment_info': {'checkouts': [{'payment_unattributed': True}]}})
    assert hold['reason'] == 'payment_unattributed', hold['reason']
    assert hold['payment_info']['earlier_checkouts'][0]['payment_unattributed'] is True
    crowded = rec.pay_info({'checkouts': [{'order': 'old-hold', 'payment_unattributed': True}]
                             + [{'order': f'later-{i}', 'resendable': True} for i in range(8)]})
    assert any(c['order'] == 'old-hold' for c in crowded['earlier_checkouts']), 'hold missing from capped list'

    paid_rows = [{'order': f'confirmed-{i}', 'paid': True, 'same_inquiry': True} for i in range(7)]
    own_hold = {'order': 'own-hold', 'payment_unattributed': True, 'same_inquiry': True}
    capped = rec.pay_info({'checkouts': [own_hold] + paid_rows})
    assert len(capped['earlier_checkouts']) == 6 and all(c['paid'] for c in capped['earlier_checkouts']), capped
    assert capped.get('current_inquiry_payment_unattributed') is True, 'current hold lost behind paid rows'
    other = rec.pay_info({'checkouts': [dict(own_hold, same_inquiry=False)] + paid_rows})
    assert other.get('current_inquiry_payment_unattributed') is False, 'another inquiry must not set the hold flag'
    assert 'RAW' not in hold['error'] and '다시 결제하지' in hold['error']
    # Neon B1 I1: unpaid_checkout_open with payment_unattributed must NEVER suggest replace_unpaid
    uo_unattr = rec.held_result({'ok': False, 'code': 'unpaid_checkout_open', 'payment_unattributed': True,
                                 'open_checkout': {'order': 'o-u1', 'sku': 'G1', 'price': 5000}, 'error': 'RAW'})
    assert uo_unattr['payment_unattributed'] is True and 'RAW' not in str(uo_unattr), uo_unattr
    assert 'replace_unpaid' not in uo_unattr['error'] and '다시 결제하지' in uo_unattr['error'], uo_unattr
    pu = rec.held_result({'ok': False, 'code': 'resend_unavailable', 'error': 'RAW'})
    assert pu['code'] == 'resend_unavailable' and 'RAW' not in str(pu) and pu['payment_info'] is None, pu
    assert '새 결제서를 발급하거나 보내지 않았습니다' in pu['error'] and 'unit·claim·warranty_hours' in pu['error'], pu   # resend-1202
    # resend-1202 r1 M2: two SKUs of the inquiry live, so which checkout to resend is not known: pass the unit
    pa = rec.held_result({'ok': False, 'code': 'resend_unavailable', 'reason': 'ambiguous', 'error': 'RAW'})
    assert pa['reason'] == 'ambiguous' and '품목이 둘 이상' in pa['error'] and 'RAW' not in str(pa), pa
    assert '어느 결제서인지 먼저 확인' in pa['error'], pa
    assert rec.held_result({'ok': False, 'code': 'resend_unavailable', 'reason': 'x; RAW'})['reason'] is None
    # r3 M3: the inquiry's latest checkout of the SKU is dead (refused, unsettled ...): no earlier one is resent
    pd = rec.held_result({'ok': False, 'code': 'resend_unavailable', 'reason': 'dead', 'error': 'RAW'})
    assert pd['reason'] == 'dead' and 'RAW' not in str(pd), pd
    # r4 M2: a dead latest is mostly a paid one (settle refused, refund owed, undelivered): neutral, status first, the
    # pay line if money came in, a new one without resend only if not
    assert '더는 쓸 수 없어' in pd['error'] and '닫혀' not in pd['error'] and '거절·미정산' not in pd['error'], pd
    assert 'private_checkout status' in pd['error'] and rec.PAY_LINE in pd['error'], pd
    assert '이 호출로 새 결제서를 발급하거나 보내지 않았습니다' in pd['error'], pd
    assert '빈 목록이나 다른 결제서의 정보는 미결제 확인이 아닙니다' in pd['error'], pd
    assert '해당 결제의 미결제가 확인되기 전에는' in pd['error'] and '대체 단위도' in pd['error'], pd
    # r5 I1: the latest checkout's unit sold: the same neutral status-first text, reason sold
    ps = rec.held_result({'ok': False, 'code': 'resend_unavailable', 'reason': 'sold', 'error': 'RAW'})
    assert ps['reason'] == 'sold' and ps['error'] == pd['error'] and 'RAW' not in str(ps), ps
    assert rec.held_result({'ok': False, 'code': 'already_paid', 'order': 'o-1; drop', 'tx_hash': 'x'})['order'] is None
    assert rec.held_result({'ok': False, 'code': 'already_paid', 'order': 'o-1', 'tx_hash': 'x'})['tx_hash'] is None
    assert rec.pay_error_line('Maroo에서 오류가 나고 아무것도 사지 못했소', '결제서 다시 보냅니다.') == rec.PAY_LINE + '\n'
    for yes in ('결제가 안 돼요', '결제가 안 됩니다', '결제했는데 안 넘어가요', '결제 오류', '결제했는데 반영이 안 됐어요',
                '결제 막혔어요', '결제가 안 먹혀요', 'payment failed', 'Maroo에서 오류가 나고 못 샀어요'):
        assert rec.PAY_ERR.search(yes), yes
    for no in ('오류 없이 잘 받았어요', '에러 없죠?', '두부 있나요'):
        assert not rec.PAY_ERR.search(no), no
    assert rec.pay_error_line('결제 에러가 났어요', '확인 중입니다. ' + rec.PAY_LINE) == ''   # once
    assert rec.pay_error_line('두부 있나요', '네') == ''
    held_longest()
    held_chain()
    historical_payment_status()
    print('records tests ok')


def held_chain():
    """11/27 21:40 (1cf95a03 20:54, 8c3ecf3f 21:18): 7 C units were cheaper than a free 66 h B, the tool listed 6 C and
    held_result said there was no unit without C·임박. The tool's alternatives now carry that B in the 6th place."""
    import importlib.util
    import time
    src = Path(__file__).resolve().parent / 'tools_src' / 'private_checkout' / 'logic.py'
    spec = importlib.util.spec_from_file_location('pc_logic_chain', src)
    pc = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(pc)
    assert pc.GOOD_MIN == rec.LONG_MIN                       # one 12 h rule for the tool and the wrapper
    kit, now = types.SimpleNamespace(testing=True), time.time()
    def u(i, g, cost, h):
        return {'unit': i, 'sku': 'G7', 'name': '계란 20구', 'kind': 'food', 'cost': cost, 'grade': g,
                'expires_at': None if h is None else now + h * 3600, 'cert': {'unit': i, 'grade': g}}
    held = u('u-a0', 'A', 9000, 80)
    inv = {'units': [held] + [u(f'u-c{i}', 'C', 1000 + i, 30) for i in range(7)] + [u('u-b66', 'B', 9000, 66)]}
    alts = pc.free_alternatives(kit, inv, held, 'o-chain', now, 'h-chain', False, [])
    r = rec.held_result({'ok': False, 'code': 'unit_held', 'held_until': int(now) + 200, 'alternatives': alts}, now=now)
    assert len(r['alternatives']) == 6 and r['longest'] and r['longest']['unit'] == 'u-b66', r
    assert r['longest']['grade'] == 'B' and 'C·임박을 뺀 단위가 없습니다' not in r['error'], r
    conly = {'units': [held] + [u(f'u-c{i}', 'C', 1000 + i, 30) for i in range(7)]}
    r0 = rec.held_result({'ok': False, 'code': 'unit_held', 'held_until': int(now) + 200,
                          'alternatives': pc.free_alternatives(kit, conly, held, 'o-chain', now, 'h-chain', False, [])}, now=now)
    assert r0['longest'] is None and [x['unit'] for x in r0['alternatives']] == [f'u-c{i}' for i in range(6)], r0


def historical_payment_status():
    """Status retains a non-resendable historical hold when a current checkout also exists."""
    import importlib.util
    import time
    from unittest.mock import patch
    src = Path(__file__).resolve().parent / 'tools_src' / 'private_checkout' / 'logic.py'
    spec = importlib.util.spec_from_file_location('pc_logic_history', src)
    pc = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(pc)
    kit = types.SimpleNamespace(testing=True, address=lambda _: 'wallet')
    now = int(time.time())
    def issued(unit, order, digest, holder, age):
        return {'event': 'issued', 'unit': unit, 'sku': 'G7', 'order': order, 'price': 4000,
                'digest_hex': digest, 'holder': holder, 'ts': now - age}
    older, other, live = (
        issued('u-a0', 'legacy-order', 'a' * 64, 'this-task', 90),
        issued('u-b0', 'legacy-order', 'b' * 64, 'other-task', 80),
        issued('u-c0', 'current', 'c' * 64, 'this-task', 10),
    )
    entries = [older, other, live, {'event': 'paid_seen', 'digest_hex': live['digest_hex'],
                                     'tx_hash': '0x' + '1' * 64}]
    args = {'inquiry_task': 'this-task', '_inventory': {'wallet': 'wallet', 'units': [live]},
            '_payments': [{'kind': 'paid_unsettled', 'checkout_order': 'legacy-order'}]}
    with patch.object(pc, '_lines', return_value=entries):
        result = pc.status(args, kit)
    assert result['ok'] is True, result
    info = result['payment_info']
    by_digest = {row['digest_hex']: row for row in info['checkouts']}
    assert older['digest_hex'] in by_digest, 'historical hold lost when live status exists'
    hold = by_digest[older['digest_hex']]
    assert hold['payment_unattributed'] and not hold['paid'] and not hold['resendable'], hold
    assert other['digest_hex'] not in by_digest and by_digest[live['digest_hex']]['paid'], info
    assert rec.pay_info(info)['current_inquiry_payment_unattributed'] is True, info


def held_longest():
    """메인 11/27 18:10 (7f2b4297): A held, C offered, the customer left C out and was told only to ask again. unit_held
    now names the unit with the most time left and when the held checkout ends (KST); alternatives as before."""
    until = 1795768200                                   # 11/27 17:30 KST
    r = rec.held_result({'ok': False, 'code': 'unit_held', 'error': 'RAW', 'held_until': until, 'alternatives': [
        {'unit': 'u-c1', 'grade': 'C', 'floor': 2000, 'hours_left': 6.5},
        {'unit': 'u-b1', 'grade': 'B', 'floor': 3000, 'hours_left': 40.0},
        {'unit': 'u-b2', 'grade': 'B', 'floor': 3100, 'hours_left': 30.0}]})
    assert r['held_until'] == until and r['held_until_kst'] == '11/27 17:30 KST', r
    assert r['longest']['unit'] == 'u-b1', r
    assert [x['unit'] for x in r['alternatives']] == ['u-c1', 'u-b1', 'u-b2']   # order unchanged
    assert '11/27 17:30 KST까지 예약돼' in r['error'] and 'longest' in r['error'] and 'RAW' not in str(r)
    assert 'held_until_kst' not in r['error'] and '다른 손님 이야기는 하지 않음' in r['error']
    undated = rec.held_result({'ok': False, 'code': 'unit_held', 'held_until': until, 'alternatives': [
        {'unit': 'u-b1', 'grade': 'B', 'floor': 3000, 'hours_left': 40.0},
        {'unit': 'u-n1', 'grade': 'B', 'floor': 3000, 'hours_left': None}]})
    assert undated['longest']['unit'] == 'u-n1'           # no date reads as the longest
    # review C1/I1/M4: longest is never C or under LONG_MIN; a tie goes to A; up to the minute, never earlier
    def longest(alts):
        return rec.held_result({'ok': False, 'code': 'unit_held', 'held_until': until, 'alternatives': alts})
    cb = longest([{'unit': 'u-c1', 'grade': 'C', 'floor': 2000, 'hours_left': None},
                  {'unit': 'u-b1', 'grade': 'B', 'floor': 3000, 'hours_left': 40.0}])
    assert cb['longest']['unit'] == 'u-b1', cb
    conly = longest([{'unit': 'u-c1', 'grade': 'C', 'floor': 2000, 'hours_left': 6.0}])   # 33647847
    assert conly['longest'] is None and 'C·임박을 뺀 단위가 없습니다' in conly['error'], conly
    assert [x['unit'] for x in conly['alternatives']] == ['u-c1']                    # still offered when asked
    short = longest([{'unit': 'u-b1', 'grade': 'B', 'floor': 3000, 'hours_left': 11.9}])
    assert short['longest'] is None
    tie = longest([{'unit': 'u-b1', 'grade': 'B', 'floor': 3000, 'hours_left': 30.0},
                   {'unit': 'u-a1', 'grade': 'A', 'floor': 3500, 'hours_left': 30.0}])
    assert tie['longest']['unit'] == 'u-a1'
    assert rec.held_kst(until + 59, now=until) == '11/27 17:31 KST' and rec.held_kst(True) is None and rec.held_kst(None) is None
    # r2 C1: a unit on clearance (떨이, up to 24 h left) is never longest; the flag and the expiry reach the model
    now = 1795767000.0                                   # 11/27 17:10 KST
    cl = rec.held_result({'ok': False, 'code': 'unit_held', 'held_until': until, 'alternatives': [
        {'unit': 'u-b1', 'grade': 'B', 'floor': 2500, 'hours_left': 18.0, 'clearance': {'price': 2600, 'floor': 2500}},
        {'unit': 'u-b2', 'grade': 'B', 'floor': 3000, 'hours_left': 14.0}]}, now=now)
    assert cl['longest']['unit'] == 'u-b2', cl
    assert cl['alternatives'][0]['clearance'] is True and cl['alternatives'][1]['clearance'] is False
    assert cl['alternatives'][0]['until_kst'] == '11/28 11시 KST'          # hour only, as with_until (r3 I1)
    assert all('clearance_price' not in x for x in cl['alternatives'])   # r5 I-2: the price is the look-up's
    # r3 I1: 39.96 h shows as 40.0 h; the hour is never later than the real expiry (11/29 09:07 -> 09시)
    assert rec.alt_until(40.0, now) == '11/29 09시 KST' and rec.alt_until(0.04, now) is None
    only_cl = rec.held_result({'ok': False, 'code': 'unit_held', 'held_until': until, 'alternatives': [
        {'unit': 'u-b1', 'grade': 'B', 'floor': 2500, 'hours_left': 18.0, 'clearance': {'price': 2600}}]}, now=now)
    assert only_cl['longest'] is None and '떨이 단위(clearance true)' in only_cl['error']
    assert 'check_item_inventory {sku}의 until' in only_cl['error']   # r3 I2: the 6 are the cheapest
    six = rec.held_result({'ok': False, 'code': 'unit_held', 'held_until': until, 'alternatives': [
        {'unit': f'u-c{i}', 'grade': 'C', 'floor': 2000 + i, 'hours_left': 5.0} for i in range(6)] + [
        {'unit': 'u-a1', 'grade': 'A', 'floor': 4000, 'hours_left': 100.0}]}, now=now)
    assert len(six['alternatives']) == 6 and six['longest'] is None          # the A unit past the 6th is not listed:
    assert 'check_item_inventory {sku}의 until' in six['error']   # the model looks before saying none
    # r4 I-A/I-C: longest among the 6 cheapest: the look-up sentence and the 떨이 price rule come with HELD_LONG too
    past = rec.held_result({'ok': False, 'code': 'unit_held', 'held_until': until, 'alternatives': [
        {'unit': f'u-l{i}', 'grade': 'B', 'floor': 2000 + i, 'hours_left': 15.0, 'clearance': {'price': 2500}}
        for i in range(5)] + [{'unit': 'u-b9', 'grade': 'B', 'floor': 3000, 'hours_left': 20.0},
                              {'unit': 'u-a1', 'grade': 'A', 'floor': 4000, 'hours_left': 100.0}]}, now=now)
    assert past['longest']['unit'] == 'u-b9' and 'longest보다 긴 단위' in past['error']
    assert 'clearance.price(price 없이 낼 때 결제서에 찍히는 값)' in past['error']
    # r5 I-1: the held unit is named so the look-up's copy of it is not offered again; odd ids are dropped
    named = rec.held_result({'ok': False, 'code': 'unit_held', 'held_until': until, 'alternatives': []}, wanted='u-a77')
    assert named['held_unit'] == 'u-a77' and past['held_unit'] is None
    assert rec.held_result({'ok': False, 'code': 'unit_held', 'held_until': until, 'alternatives': []},
                           wanted='RAW TEXT')['held_unit'] is None
    assert 'held_unit은 다시 내밀지 않고' in past['error']
    plain = rec.held_result({'ok': False, 'code': 'unit_held', 'held_until': until, 'alternatives': [
        {'unit': 'u-b1', 'grade': 'B', 'floor': 3000, 'hours_left': 40.0}]}, now=now)
    assert '떨이 단위' not in plain['error']
    # r4 I-B: an expiry on the hour (11/29 10:00) reads one hour early in until_kst (a reference); the text names the until minute
    assert rec.alt_until(40.0, 1795770000.0) == '11/29 09시 KST' and '분 단위 값' in plain['error']
    # r2 M3: an expired or odd hours_left has no until_kst; alternatives keep their order for every customer
    odd = rec.held_result({'ok': False, 'code': 'unit_held', 'held_until': until, 'alternatives': [
        {'unit': 'u-c1', 'grade': 'C', 'floor': 2000, 'hours_left': -1.0},
        {'unit': 'u-b1', 'grade': 'B', 'floor': 3000, 'hours_left': 40.0}]}, now=now)
    assert odd['alternatives'][0]['until_kst'] is None and [x['unit'] for x in odd['alternatives']] == ['u-c1', 'u-b1']
    assert odd['alternatives'][1]['until_kst'] == '11/29 09시 KST'
    none = rec.held_result({'ok': False, 'code': 'unit_held', 'held_until': until, 'alternatives': []})
    assert none['longest'] is None and none['held_until_kst'] == '11/27 17:30 KST' and 'longest' not in none['error']
    bad = rec.held_result({'ok': False, 'code': 'unit_held', 'held_until': 'x', 'alternatives': []})
    assert bad['held_until'] is None and bad['held_until_kst'] is None
    assert '예약돼' not in bad['error'] and 'None' not in bad['error']   # r2 I1: no time, no time sentence
    rw = rec.held_result({'ok': False, 'code': 'reissue_wait', 'held_until': until})
    assert rw['held_until_kst'] == '11/27 17:30 KST'


def missed_messages():
    """11/26 10:01·11:24: a message taken by fresh() after a long tool result was cut off at OBS_LIMIT and never seen."""
    import threading, time
    ak = fake_kit()
    seen_by_model = []

    class Model:
        def complete(self, messages, max_tokens=4000):
            seen_by_model.append(messages[-1]['content'])
            return 'raw'

    class Ev:
        def __init__(self, i, task):
            self.id, self.task, self.done = i, task, threading.Event()

        def view(self):
            return {'id': self.id, 'text': '쌀 5kg 찾습니다', 'task_id': self.task}

    def fresh(self):
        out, self.inbox = self.inbox, []
        return out

    def run_once(self, events):                 # the kit's order: tool text + new messages, then cut at OBS_LIMIT
        messages = [{'role': 'user', 'content': 'context'}]
        self.model.complete(messages)
        text = 'x' * 5920                       # the cut lands inside the message: its id is seen, its text is not
        new = self.fresh()
        if new:
            text += '\n\nNew messages waiting for you (answer with reply):\n' + json.dumps([e.view() for e in new], ensure_ascii=False)
        messages.append({'role': 'user', 'content': 'Observation: ' + text[:6000]})
        self.model.complete(messages)
        short = self.fresh()
        messages.append({'role': 'user', 'content': 'Observation: ok\n\nNew messages waiting for you (answer with reply):\n'
                                                    + json.dumps([e.view() for e in short], ensure_ascii=False)})
        self.model.complete(messages)

    ak.Mind.fresh, ak.Mind.run_once, ak.Model = fresh, run_once, Model
    with tempfile.TemporaryDirectory() as d:
        logs = Path(d) / 'logs'
        names = rec.install(ak, logs)
        assert names[-3:] == ['Mind.fresh', 'Mind.run_once', 'Model.complete'] or 'Model.complete' in names, names
        m = ak.Mind()
        m.model = Model()
        lost, fine = Ev('mlost1', 'ea45d5f0'), Ev('mfine2', 't2')
        m.inbox = [lost]
        orig = ak.Mind.fresh
        calls = [0]

        def fresh_twice(self):                  # first step: the lost one; second step: one that fits
            calls[0] += 1
            if calls[0] == 2:
                self.inbox = [fine]
            return orig(self)
        ak.Mind.fresh = fresh_twice
        m.run_once([])
        assert 'mlost1' not in seen_by_model[0]
        assert '"id": "mlost1"' in seen_by_model[1][:6013]                       # the id survived the cut (r3 I2)
        assert seen_by_model[1].count('쌀 5kg 찾습니다') == 1, seen_by_model[1][-300:]   # the whole view, once
        assert seen_by_model[2].count('mfine2') == 1 and 'mlost1' not in seen_by_model[2]   # shown once, not again
        r = rows(logs / 'missed-messages.jsonl')
        assert r == [dict(r[0], kind='readded_after_cut', ids=['mlost1'], tasks=['ea45d5f0'])], r
        done = Ev('mdone3', 't3')
        done.done.set()
        m.inbox = [done]
        ak.Mind.fresh = orig
        m.run_once([])
        assert seen_by_model[4].count('mdone3') <= 1 and len(rows(logs / 'missed-messages.jsonl')) == 1   # answered: no re-add
        # r2 I-4: taken in the run's last step with no model call after it: back to the queue for the next run
        import queue
        q = queue.Queue()
        late = Ev('mlate4', 't4')

        def fresh_q(self):
            out = []
            while not q.empty():
                out.append(q.get_nowait())
            return out

        def run_last(self, events):
            q.put(late)
            self.fresh()                        # the kit's last step: fresh(), observation appended, loop ends

        ak.Mind.fresh, m.inbox = fresh_q, q
        rec_run = ak.Mind.run_once
        assert rec_run is not run_once
        # re-install over these two so the wrapper sees them
        ak.Mind.run_once = run_last
        rec.install(ak, logs)
        m.run_once([])
        assert q.qsize() == 1 and q.get_nowait() is late, q.qsize()


def talk_masking():
    """Kit v5.2+ writes each A2A message and answer to logs/talk.jsonl and posts it to the market (talk_seen): a
    contact the customer just left for a restock notice goes there masked too; the rest of the talk is unchanged."""
    ak = fake_kit()
    talks = []
    ak.talk_seen = lambda root, ctx, claim, text, reply, by: talks.append((root, ctx, claim, text, reply, by))
    with tempfile.TemporaryDirectory() as d:
        logs = Path(d) / 'logs'
        names = rec.install(ak, logs)
        assert 'talk_seen' in names, names
        jin = "an agent that says it is '진주댁-1a2b' (unverified: anyone can claim a name), over A2A"
        tb = ak.Toolbox({'restock_shoutout': {'perm': {}}}, {'restock_shoutout': {'ok': True, 'result': {'ok': True, 'saved': True}}})
        logs.mkdir(parents=True, exist_ok=True)
        talk = logs / 'talk.jsonl'                                     # an earlier turn the kit wrote before the contact was known
        talk.write_text(json.dumps({'from': '진주댁-1a2b', 'text': '제 포럼 이름은 우유사랑-9f3c', 'reply': '네'}, ensure_ascii=False) + '\n', encoding='utf-8')
        size = talk.stat().st_size
        ak.talk_seen('R', {'k': 1}, '진주댁-1a2b', '콩나물 있어요?', '지금은 없어요', 'mind')
        assert talks[-1] == ('R', {'k': 1}, '진주댁-1a2b', '콩나물 있어요?', '지금은 없어요', 'mind')
        tb.call('restock_shoutout', {'op': 'contact', 'customer': jin, 'sku': 'MILK', 'contact': '@우유사랑-9f3c'})
        ak.talk_seen('R', {}, '진주댁-1a2b', '포럼 우유사랑-9f3c 로 불러 주세요', '네, 우유사랑-9f3c 님으로 적었어요', 'mind')
        assert '우유사랑' not in repr(talks[-1]), talks[-1]
        assert '우유사랑' not in talk.read_text(encoding='utf-8') and talk.stat().st_size == size
        json.loads(talk.read_text(encoding='utf-8').splitlines()[0])
        assert talks[-1][2] == '진주댁-1a2b' and talks[-1][5] == 'mind' and '로 불러 주세요' in talks[-1][3]
        ak.talk_seen('R', {}, None, None, '', 'tool')                    # odd values pass through unchanged
        assert talks[-1] == ('R', {}, None, None, '', 'tool')
    print('talk masking ok')


def unit_gone_whitelisted():
    # 12/05 Candidate #3 (5b3c34aa): missing/sold unit returns structured unit_gone guidance, not opaque error.
    import threading
    saved = {k: sys.modules.get(k) for k in ('a2a', 'a2a.server', 'a2a.helpers', 'a2a.types')}
    if 'a2a' not in sys.modules:
        m_a2a = types.ModuleType('a2a')
        m_srv = types.ModuleType('a2a.server')
        m_srv.request_handlers = types.SimpleNamespace(
            DefaultRequestHandler=type('DefaultRequestHandler', (), {'on_message_send': lambda *a, **kw: None})
        )
        m_srv.tasks = types.SimpleNamespace(
            ResultAggregator=types.SimpleNamespace(consume_and_break_on_interrupt=lambda *a, **kw: None),
            TaskUpdater=type('TaskUpdater', (), {'update_status': lambda *a, **kw: None, 'complete': lambda *a, **kw: None}),
        )
        m_hlp = types.ModuleType('a2a.helpers')
        m_hlp.get_message_text = lambda m: ''
        m_hlp.new_task_from_user_message = lambda *a, **kw: None
        m_hlp.new_text_part = lambda t: t
        m_typ = types.ModuleType('a2a.types')
        m_typ.Task = type('Task', (), {})
        sys.modules['a2a'] = m_a2a
        sys.modules['a2a.server'] = m_srv
        sys.modules['a2a.helpers'] = m_hlp
        sys.modules['a2a.types'] = m_typ
    try:
        with tempfile.TemporaryDirectory() as d:
            logs = Path(d) / 'logs'
            logs.mkdir()
            ak = fake_kit()
            ak.Mind.run_once = lambda self, events: [fn() for fn in events]
            ak.agent_app = lambda *a, **kw: None
            ak.FORMAT = ''
            rec.install(ak, logs, checkout=True)
            m = ak.Mind()
            tb = ak.Toolbox(
                {'private_checkout': {'perm': {}}},
                {'private_checkout': {'ok': True, 'result': {'ok': False, 'code': 'unit_gone',
                                                             'error': 'raw tool text must not leak'}}},
            )
            ev = types.SimpleNamespace(
                id='m-ug1', kind='a2a', task='t-ug1', frm='홍길동-1234', text='단팥빵 결제서 주세요',
                data=None, done=threading.Event(),
                checkout_request=types.SimpleNamespace(open=True), checkout_issued=[],
            )
            m.deliver(ev)
            ev.checkout_request = types.SimpleNamespace(open=True)
            out_box = []
            m.run_once([lambda: out_box.append(tb.call('private_checkout', {
                'op': 'create', 'reply_to': 'm-ug1', 'unit': 'u-gone', 'claim': 'B',
            }))])
            out = out_box[0]
            assert out.get('ok') is False and out.get('code') == 'unit_gone', out
            assert 'no longer in stock' in out.get('error', ''), out
            assert 'raw tool text' not in out.get('error', ''), out
    finally:
        for k, v in saved.items():
            if v is None:
                sys.modules.pop(k, None)
            else:
                sys.modules[k] = v
    print('unit_gone ok')


def a2a_budget_low_skips_router():
    import threading, time
    saved_tr = rec.tool_router
    called = []
    fake_tr = types.SimpleNamespace(
        route=lambda *a, **kw: (called.append('route') or None),
        route_rich=lambda *a, **kw: (called.append('route_rich') or {'hint': None, 'intent': None, 'skus': [], 'live': []}),
    )
    rec.tool_router = fake_tr
    try:
        with tempfile.TemporaryDirectory() as d:
            logs = Path(d) / 'logs'
            logs.mkdir()
            ak = fake_kit()
            ak.A2A_WAIT = 80
            ak.agent_app = lambda *a, **kw: None
            ak.FORMAT = ''
            class Model:
                def complete(self, messages, *a, **k):
                    return '{"thought":"ok","action":"sleep","args":{"seconds":10}}'
            ak.Model = Model
            ak.Mind.fresh = lambda self, *a, **k: None
            ak.Mind.run_once = lambda self, events: self.model.complete([{'role': 'user', 'content': '배추김치 있어요?'}])
            rec.install(ak, logs, checkout=True)
            m = ak.Mind()
            m.model = ak.Model()
            ev_low = types.SimpleNamespace(
                id='m-low', kind='a2a', task='t-low', frm='손님-1', text='배추김치 있어요?',
                data=None, done=threading.Event(), at=time.time() - 60.0,
            )
            m.run_once([ev_low])
            assert called == [], f'tool_router must be skipped when <25s left: {called}'
            # Control: ample budget DOES invoke tool_router
            ev_ok = types.SimpleNamespace(
                id='m-ok', kind='a2a', task='t-ok', frm='손님-1', text='배추김치 있어요?',
                data=None, done=threading.Event(), at=time.time() - 5.0,
            )
            m.run_once([ev_ok])
            assert len(called) == 1, f'tool_router should run with ample budget: {called}'
    finally:
        rec.tool_router = saved_tr
    print('a2a_budget_low ok')


def survey_fix_1208():
    """P5 (a date in another KST year shows the year), P9 (the original name reaches Checkout) and D2-A (the reason
    when the signed price differs from the price heard before)."""
    n26, e27 = 1_796_000_000, 1_798_834_920            # 2026/11/30 09:53 KST, 2027/01/02 05:22 KST
    assert rec.held_kst(e27 - 30, now=n26) == '2027/01/02 05:22 KST', rec.held_kst(e27 - 30, now=n26)
    assert rec.held_kst(e27 - 30, now=e27 - 600) == '01/02 05:22 KST'
    assert rec.alt_until(2.05, e27 - 2 * 3600) == '01/02 05시 KST', rec.alt_until(2.05, e27 - 2 * 3600)
    assert rec.alt_until(2.05, n26) == '11/30 11시 KST', rec.alt_until(2.05, n26)
    assert rec.alt_until(24 * 40, n26).startswith('2027/'), rec.alt_until(24 * 40, n26)
    t = rec.issued_terms({'price': 8727}, {'expires_at': e27}, n26)
    assert t['until'] == '2027/01/02 05:22 KST' and '소비기한 2027/01/02 05:22까지' in t['reply_note'], t
    assert rec.issued_terms({'price': 8727}, {'expires_at': e27}, e27 - 600)['until'] == '01/02 05:22 KST'
    out = rec.with_until({'ok': True, 'result': {'items': [{'until': '2027/01/02 05:22 KST'}, {'hours_left': 24 * 40}]}},
                         n26)
    items = out['result']['items']
    assert items[0]['until'] == '2027/01/02 05:22 KST' and items[1]['until'].startswith('2027/'), items
    # P9: check_item_inventory's full_names are kept for the checkout reply
    pork = '[2세트 구매 시 증정이벤트][마녀바스켓] 양념 LA 돼지갈비 1kg'
    rec.told_from({'ok': True, 'skus': [{'sku': 'Gpork', 'name': '양념돼지갈비1kg', 'grades': {}}],
                   'full_names': {'Gpork': pork, 7: 'x', 'Gbad': '  '}})
    assert rec.FULL_NAMES.get('Gpork') == pork and 'Gbad' not in rec.FULL_NAMES and 7 not in rec.FULL_NAMES
    # D2-A: the price the customer wrote, else the shop's 안내가; the reason from the tool's own evidence
    assert rec.said_price('8,997크레딧에 주세요') == 8997 and rec.said_price('9000원') == 9000
    assert rec.said_price('1kg 두 개') is None and rec.said_price('8,997 아니면 9,100') is None
    rd = {'rate': 0.03, 'price': 8727, 'base_price': 8997, 'saved': 270, 'buys': 3}
    q = rec.quoted_terms({'regular_discount': rd, 'quote': 8997}, {'price': 8727}, '양념 돼지갈비 결제서 주세요')
    assert q == {'quoted': 8997, 'quoted_label': '안내가', 'why': '단골 3% 할인 자동 적용(정가 8,997크레딧)'}, q
    q_mv = rec.quoted_terms({'regular_discount': rd, 'unit_floor': {'unit': 'u-hi', 'floor': 9500}, 'quote': 8997},
                            {'price': 8727}, '양념 돼지갈비 결제서 주세요')
    assert q_mv == {'quoted': 8997, 'quoted_label': '안내가', 'why': '단골 3% 할인 자동 적용(정가 8,997크레딧)'}, q_mv
    q_uf = rec.quoted_terms({'unit_floor': {'unit': 'u-hi', 'floor': 9500}, 'quote': 8997},
                            {'price': 8997}, '9,500크레딧으로 주세요')
    assert '요청하신 재고 단위 대신' in q_uf.get('why', ''), q_uf
    q = rec.quoted_terms({'regular_discount': rd}, {'price': 8727}, '8,997크레딧에 주세요')
    assert q['quoted'] == 8997 and q['quoted_label'] == '말씀하신 가격', q
    assert rec.quoted_terms({'quote': 8727}, {'price': 8727}, '') == {}                    # the same: nothing
    assert rec.quoted_terms({'quote': 9000, 'clearance': {}}, {'price': 8000}, '') == {}   # clearance moves with time
    q = rec.quoted_terms({'clearance': {}}, {'price': 8000}, '9,000크레딧이라면서요')
    assert '떨이' in q['why'], q
    assert rec.quoted_terms(None, None, None) == {} and rec.quoted_terms({}, {'price': True}, '9,000원') == {}
    # review r1 #1: haggling / other items / lengths are not 'the price you said'
    for t in ('1,000원만 더 싸게 해주세요', '김치는 5,870이었죠, 쌀 결제서 주세요', '2,000자 넘어요', '8,000원으로 깎아 주세요'):
        q = rec.quoted_terms({'quote': 8727}, {'price': 8727}, t)
        assert q == {}, (t, q)
        q = rec.quoted_terms({'quote': 8997}, {'price': 8727}, t)
        assert q.get('quoted') == 8997 and q.get('quoted_label') == '안내가', (t, q)
    q = rec.quoted_terms({}, {'price': 8727}, '1,000원만 더 싸게 해주세요')
    assert q == {}, q
    print('survey_fix_1208 ok')


if __name__ == '__main__':
    main()
    talk_masking()
    unit_gone_whitelisted()
    a2a_budget_low_skips_router()
    survey_fix_1208()
