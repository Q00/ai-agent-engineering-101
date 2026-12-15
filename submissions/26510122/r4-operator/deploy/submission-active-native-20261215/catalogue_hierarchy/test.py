import hashlib
import json
import os
import stat
from types import SimpleNamespace
from unittest.mock import patch

NOW = 1800000000
SOURCE = 'customer_offer_context.json'
STOCK = 'stock-state.json'


class FixtureFilesystem:
    O_RDONLY = os.O_RDONLY
    O_NOFOLLOW = os.O_NOFOLLOW
    O_CLOEXEC = os.O_CLOEXEC
    O_DIRECTORY = os.O_DIRECTORY
    O_NONBLOCK = os.O_NONBLOCK
    root = '/synthetic-tool-root'
    uid = 1001

    def __init__(self):
        self.paths = {(None, self.root): 11, (11, 'host_inputs'): 12, (12, SOURCE): 13, (12, STOCK): 14}
        self.entries = {11: self.metadata(11, stat.S_IFDIR | 0o700),
                        12: self.metadata(12, stat.S_IFDIR | 0o700)}
        self.opened = set()
        self.offsets = {}
        self.contents = {}
        self.opens = {}
        self.replacements = {}
        self.before_open = None

    def metadata(self, inode, mode, size=0):
        return SimpleNamespace(st_dev=1, st_ino=inode, st_mode=mode, st_uid=self.uid, st_gid=1,
                               st_nlink=1, st_size=size, st_mtime_ns=1, st_ctime_ns=1)

    def replace(self, name, raw):
        fd = self.paths[(12, name)]
        assert fd not in self.opened
        self.entries[fd] = self.metadata(fd, stat.S_IFREG | 0o400, len(raw))
        self.contents[fd] = raw

    def install(self, source_raw, stock_raw):
        assert not self.opened
        self.replace(SOURCE, source_raw)
        self.replace(STOCK, stock_raw)
        self.opens.clear()
        self.replacements.clear()
        self.before_open = None

    def geteuid(self):
        return self.uid

    def getcwd(self):
        return self.root

    def open(self, path, flags, *, dir_fd=None):
        fd = self.paths[(dir_fd, path)]
        is_file = fd in (13, 14)
        expected = self.O_RDONLY | self.O_CLOEXEC | self.O_NOFOLLOW
        expected |= self.O_NONBLOCK if is_file else self.O_DIRECTORY
        assert flags == expected
        assert dir_fd is None or dir_fd in self.opened
        assert fd not in self.opened
        self.opens[fd] = self.opens.get(fd, 0) + 1
        if self.before_open:
            self.before_open(path, self.opens[fd])
        if fd not in self.entries:
            raise FileNotFoundError(path)
        mode = self.entries[fd].st_mode
        if stat.S_ISLNK(mode) or (not is_file and not stat.S_ISDIR(mode)):
            raise OSError('synthetic unsafe path')
        self.offsets[fd] = 0
        self.opened.add(fd)
        return fd

    def close(self, fd):
        self.opened.remove(fd)

    def fstat(self, fd):
        assert fd in self.opened
        return self.entries[fd]

    def stat(self, path, *, dir_fd=None, follow_symlinks=True):
        assert not follow_symlinks
        assert dir_fd is None or dir_fd in self.opened
        fd = self.paths[(dir_fd, path)]
        return self.replacements.get(fd, self.entries[fd])

    def read(self, fd, count):
        assert fd in (13, 14) and fd in self.opened
        assert stat.S_ISREG(self.entries[fd].st_mode) and 0 < count <= 65536
        offset = self.offsets[fd]
        chunk = self.contents[fd][offset:offset + count]
        self.offsets[fd] += len(chunk)
        return chunk


def unit(index, **changes):
    return {'unit_ref': f'fixture-private-{index}', 'sku': f'FX-{index:04d}',
            'name': f'합성 달빛 상자 {index} (6입)',
            'category_path': ['합성표본', '달빛', f'분류 {index % 3}'],
            'state': 'available', 'grade': 'A', 'price_credits': 19,
            'standard_fee_credits': None, 'expires_at': NOW + 40, **changes}


def source(units, **changes):
    return {'schema': 'outseop-r4.customer-offers.v1', 'shop': 'outseop-r4',
            'observed_at': NOW - 10, 'valid_until': NOW + 100, 'units': units, **changes}


def stock_row(item, **changes):
    states = {'available': 'available', 'reserved': 'reserved_pending', 'reconciling': 'reconciling'}
    return {'sku': item['sku'], 'grade': item['grade'], 'stock_status': states[item['state']],
            'expires_at': item['expires_at'], 'preferred_price': item['price_credits'], **changes}


def stock_document(document, raw, rows):
    return {'schema': 'outseop-r4.public-stock-state.v1', 'snapshot': hashlib.sha256(raw).hexdigest(),
            'observed_at': document['observed_at'], 'valid_until': document['valid_until'], 'rows': rows}


def encoded(value):
    return json.dumps(value, ensure_ascii=False, separators=(',', ':')).encode('utf-8')


def checked_failure(result, reason):
    assert result == {'status': 'unavailable', 'reason': reason}, result


def selection(index, **changes):
    return {'group_id': f'g{index // 3}', 'sku': f'FX-{index:04d}', 'grade': 'A', 'price_credits': 19, **changes}


def test(run, kit):
    fs = FixtureFilesystem()
    with patch.dict(run.__globals__, {'os': fs}), patch('time.time', return_value=NOW) as clock:
        validate(run, kit, fs, clock)
    assert not fs.opened


def validate(run, kit, fs, clock):
    units = [unit(index) for index in range(142)]
    units[0]['name'] = '합성 달빛 상자 0 (6입) / α!'
    units[0]['expires_at'] = None
    units[1]['expires_at'] = NOW + 15
    units += [dict(units[0], unit_ref='fixture-private-same-null'),
              dict(units[0], unit_ref='fixture-private-known', expires_at=NOW + 45),
              dict(units[1], unit_ref='fixture-private-later', expires_at=NOW + 60),
              dict(units[1], unit_ref='fixture-private-other-price', price_credits=17),
              dict(units[1], unit_ref='fixture-private-held', state='reserved'),
              unit(145, state='reserved', category_path=['합성표본', '보관 분류']),
              unit(146, state='reconciling'), unit(147, expires_at=NOW)]
    fixture = source(units)
    raw = encoded(fixture)
    baseline_rows = [stock_row(item) for item in units[:142]]
    baseline_rows[0]['sku'] = 'fx-0000'
    baseline_rows += [stock_row(item) for item in units[-3:]]
    baseline_stock = stock_document(fixture, raw, baseline_rows)
    oracle = encoded(baseline_stock)
    digest = baseline_stock['snapshot']
    fs.install(raw, oracle)

    def call(args):
        result = run(args, kit)
        assert not fs.opened
        return result

    def prep(**args):
        return call({'op': 'prepare', **args})

    def render(selected, snapshot=digest):
        return call({'op': 'render', 'snapshot_sha256': snapshot, 'items': selected})

    def invalid_pair(snapshot=digest):
        checked_failure(prep(), 'invalid_source')
        checked_failure(render([], snapshot), 'invalid_source')

    ready = prep()
    assert fs.opens[13] == fs.opens[14] == 2
    assert set(ready) == {'status', 'observed_at', 'valid_until', 'as_of', 'snapshot_sha256', 'nodes', 'columns', 'rows', 'coverage', 'unknown_attributes', 'groups'}, ready
    assert ready['status'] == 'ready' and ready['as_of'] == NOW and ready['snapshot_sha256'] == digest
    assert ready['columns'] == ['sku', 'grade', 'name', 'node_id', 'price_credits', 'expires_at', 'available_units']
    assert ready['coverage'] == {'source_units': len(units), 'available_units': 143, 'returned_rows': 142, 'complete': True, 'omitted': 0}
    assert ready['groups'] == [] and len(ready['nodes']) == 6
    assert ready['unknown_attributes'] == ['ingredients', 'usage', 'health_compatibility', 'technical_compatibility', 'warranty', 'pack_count_verified']
    paths = {tuple(node['path']): node for node in ready['nodes']}
    root = paths[('합성표본',)]
    shared = paths[('합성표본', '달빛')]
    assert root['parent_id'] is None and shared['parent_id'] == root['id']
    assert paths[('합성표본', '보관 분류')]['parent_id'] == root['id']
    for index, row in enumerate(ready['rows']):
        assert row[:3] == [units[index]['sku'], 'A', units[index]['name']]
        node = paths[tuple(units[index]['category_path'])]
        assert row[3] == node['id'] and node['parent_id'] == shared['id'] < node['id']
    assert ready['rows'][0][-2:] == [None, 2]
    assert ready['rows'][1][-2:] == [NOW + 15, 1]
    assert b'fixture-private' not in encoded(ready)

    groups = [{'id': 'typed', 'node_ids': [shared['id']], 'queries': ['α!', '없는 별칭?'],
               'skus': ['fx-0000', 'fx-0001'], 'grades': ['A'], 'max_price_credits': 19,
               'min_remaining_seconds': 0, 'attributes': {'ingredients': '합성 값', 'pack_count_verified': 6}},
              {'id': 'clock', 'skus': ['FX-0000', 'FX-0001'], 'min_remaining_seconds': 15},
              {'id': 'alias', 'queries': ['알려지지 않은 별칭: (∞) / ?!']},
              {'id': 'price', 'max_price_credits': 18}, {'id': 'grade', 'grades': ['B']},
              {'id': 'scope', 'node_ids': [paths[('합성표본', '달빛', '분류 2')]['id']]}]
    filtered = prep(groups=groups)
    assert filtered['rows'] == ready['rows'] and filtered['nodes'] == ready['nodes']
    assert filtered['groups'] == [
        {'id': 'typed', 'matched_row_indices': [0], 'unknown_constraints': ['ingredients', 'pack_count_verified'], 'fully_checked': False},
        {'id': 'clock', 'matched_row_indices': [1], 'unknown_constraints': [], 'fully_checked': True},
        {'id': 'alias', 'matched_row_indices': [], 'unknown_constraints': [], 'fully_checked': True},
        {'id': 'price', 'matched_row_indices': [], 'unknown_constraints': [], 'fully_checked': True},
        {'id': 'grade', 'matched_row_indices': [], 'unknown_constraints': [], 'fully_checked': True},
        {'id': 'scope', 'matched_row_indices': list(range(2, 142, 3)), 'unknown_constraints': [], 'fully_checked': True}]

    items = [selection(index) for index in range(12)]
    rendered = render(items)
    assert set(rendered) == {'status', 'reply', 'observed_at', 'valid_until', 'snapshot_sha256', 'products', 'payment_request', 'conditions_verified'}, rendered
    assert rendered['status'] == 'rendered' and len(rendered['products']) == 12
    assert rendered['payment_request'] == {'status': 'not_issued'} and rendered['conditions_verified'] is False
    assert len(rendered['reply']) <= 6000 and rendered['reply'].count('시장 판매 단위 1개') == 12
    assert '남은 유효시간 미확인' in rendered['reply']
    for index, product in enumerate(rendered['products']):
        row = ready['rows'][index]
        remaining = None if row[5] is None else row[5] - NOW
        assert product == {**items[index], 'name': row[2], 'category_path': units[index]['category_path'],
                           'expires_at': row[5], 'remaining_seconds': remaining, 'available_units': row[6]}
        assert product['sku'] in rendered['reply'] and product['name'] in rendered['reply']
    assert b'fixture-private' not in encoded(rendered) and b'standard_fee_credits' not in encoded(rendered)
    assert render([]) == {'status': 'rendered', 'reply': '이 요청에 맞는 재고를 확인하지 못했습니다. 품절 확인이나 결제서 발급을 뜻하지 않습니다.',
                          'observed_at': ready['observed_at'], 'valid_until': ready['valid_until'],
                          'snapshot_sha256': digest, 'products': [], 'payment_request': {'status': 'not_issued'},
                          'conditions_verified': False}

    for missing in (selection(1, price_credits=17), selection(2, price_credits=20), selection(2, grade='B'),
                    selection(2, sku='fx-0002'), selection(145), selection(146), selection(147)):
        checked_failure(render([items[0], missing]), 'selection_unavailable')
    checked_failure(render([], '0' * 64), 'stale_snapshot')
    checked_failure(render([items[0], selection(0, group_id='other')]), 'invalid_args')
    checked_failure(render([selection(i, group_id='same') for i in range(4)]), 'invalid_args')
    checked_failure(render(items + [selection(12)]), 'invalid_args')
    checked_failure(render([selection(0, price_credits=True)]), 'invalid_args')
    checked_failure(render([selection(0, name='대체 이름')]), 'invalid_args')
    checked_failure(prep(as_of=NOW), 'invalid_args')
    checked_failure(prep(text='자연어 조건'), 'invalid_args')
    checked_failure(prep(path=STOCK), 'invalid_args')
    checked_failure(prep(groups=[{'id': 'x', 'min_remaining_seconds': True}]), 'invalid_args')
    checked_failure(prep(groups=[{'id': 'x'}, {'id': 'x'}]), 'invalid_args')

    for changes in ({'stock_status': 'reserved_pending'}, {'stock_status': 'reconciling'},
                    {'preferred_price': None}, {'preferred_price': 20}, {'expires_at': NOW + 41},
                    {'expires_at': None}):
        amended_rows = [dict(row, **changes) if i == 2 else row for i, row in enumerate(baseline_rows)]
        fs.install(raw, encoded(dict(baseline_stock, rows=amended_rows)))
        held = prep()
        assert held['status'] == 'ready' and held['coverage']['available_units'] == 142
        assert [r[0] for r in held['rows']] == [r[0] for i, r in enumerate(ready['rows']) if i != 2]
        checked_failure(render([items[0], items[2]]), 'selection_unavailable')
    fs.install(raw, encoded(dict(baseline_stock, rows=baseline_rows[:2] + baseline_rows[3:])))
    assert prep()['coverage']['returned_rows'] == 141
    checked_failure(render([items[2]]), 'selection_unavailable')

    cross_rows = list(baseline_rows)
    cross_rows[1] = dict(cross_rows[1], preferred_price=17, expires_at=NOW + 60)
    fs.install(raw, encoded(dict(baseline_stock, rows=cross_rows)))
    assert all(row[0] != 'FX-0001' for row in prep()['rows'])
    checked_failure(render([items[1]]), 'selection_unavailable')
    checked_failure(render([selection(1, price_credits=17)]), 'selection_unavailable')

    # Version 3 returned invalid_source for prepare and unrelated render on this valid producer grouping.
    first = unit(1, sku='G00000001', price_credits=1000)
    second = unit(2, sku='G00000002', price_credits=2000)
    mixed_source = source([first, second])
    mixed_raw = encoded(mixed_source)
    available = stock_row(first)
    reserved = stock_row(first, sku='g00000001', stock_status='reserved_pending')
    reconciling = stock_row(first, stock_status='reconciling')
    unrelated = stock_row(second)
    mixed_stock = stock_document(mixed_source, mixed_raw, [available, reserved, unrelated])
    mixed_digest = mixed_stock['snapshot']
    mixed_item = selection(1, sku=first['sku'], price_credits=1000)
    unrelated_item = selection(2, group_id='unrelated', sku=second['sku'], price_credits=2000)
    for rows in ([available, reserved, unrelated], [reserved, available, unrelated],
                 [available, reserved, reconciling, unrelated]):
        fs.install(mixed_raw, encoded(dict(mixed_stock, rows=rows)))
        mixed_ready = prep()
        assert mixed_ready['status'] == 'ready' and mixed_ready['snapshot_sha256'] == mixed_digest
        assert mixed_ready['coverage'] == {'source_units': 2, 'available_units': 1,
                                           'returned_rows': 1, 'complete': True, 'omitted': 0}
        second_node = next(node['id'] for node in mixed_ready['nodes'] if node['path'] == second['category_path'])
        assert mixed_ready['rows'] == [[second['sku'], 'A', second['name'], second_node, 2000, NOW + 40, 1]]
        unrelated_render = render([unrelated_item], mixed_digest)
        assert unrelated_render['status'] == 'rendered'
        assert unrelated_render['products'] == [{**unrelated_item, 'name': second['name'],
                                                 'category_path': second['category_path'], 'expires_at': NOW + 40,
                                                 'remaining_seconds': 40, 'available_units': 1}]
        assert unrelated_render['payment_request'] == {'status': 'not_issued'}
        checked_failure(render([mixed_item], mixed_digest), 'selection_unavailable')
        empty = render([], mixed_digest)
        assert empty == {**unrelated_render, 'products': [],
                         'reply': '이 요청에 맞는 재고를 확인하지 못했습니다. 품절 확인이나 결제서 발급을 뜻하지 않습니다.'}
    for invalid_row in (dict(reserved, sku='G00000001', preferred_price=1001, expires_at=NOW + 41),
                        dict(reconciling, preferred_price=True)):
        rows = [available, reserved, unrelated, invalid_row]
        if invalid_row['stock_status'] == 'reserved_pending':
            rows.append(reconciling)
        fs.install(mixed_raw, encoded(dict(mixed_stock, rows=rows)))
        invalid_pair(mixed_digest)
        checked_failure(render([unrelated_item], mixed_digest), 'invalid_source')

    # A previously prepared result cannot carry an offer through a reservation.
    fs.install(raw, oracle)
    before_hold = prep()
    reserved_rows = [dict(row, stock_status='reserved_pending') if i == 2 else row for i, row in enumerate(baseline_rows)]
    held_oracle = encoded(dict(baseline_stock, rows=reserved_rows))
    fs.replace(STOCK, held_oracle)
    checked_failure(render([items[2]], before_hold['snapshot_sha256']), 'selection_unavailable')
    assert render([])['status'] == 'rendered'

    for changed_name, changed_raw in ((SOURCE, raw + b' '), (STOCK, held_oracle)):
        for operation in (prep, lambda: render([]), lambda: render([items[2]])):
            fs.install(raw, oracle)

            def change_at_finish(name, count):
                if name == changed_name and count == 2:
                    fs.replace(name, changed_raw)

            fs.before_open = change_at_finish
            checked_failure(operation(), 'stale_snapshot')
            assert fs.opens[13] == fs.opens[14] == 2

    fs.install(raw, oracle)
    clock.return_value = NOW + 0.25
    assert render([items[1]])['products'][0]['remaining_seconds'] == 14
    clock.return_value = NOW + 40
    checked_failure(render([items[0], items[2]]), 'selection_unavailable')
    clock.return_value = NOW + 100
    checked_failure(render(items), 'stale_snapshot')
    checked_failure(render([]), 'stale_snapshot')
    clock.return_value = NOW - 11
    checked_failure(prep(), 'stale_snapshot')
    clock.return_value = NOW
    for operation, final_time, reason in ((prep, NOW + 15, 'stale_snapshot'),
                                          (lambda: render([items[1]]), NOW + 15, 'selection_unavailable'),
                                          (lambda: render([]), NOW + 100, 'stale_snapshot')):
        clock.side_effect = [NOW, final_time]
        checked_failure(operation(), reason)
    clock.side_effect = [NOW, NOW + 0.25, NOW + 0.25]
    assert render([items[1]])['products'][0]['remaining_seconds'] == 14
    clock.side_effect = None

    rewritten = raw + b' '
    rewritten_stock = stock_document(fixture, rewritten, baseline_rows)
    fs.install(rewritten, encoded(rewritten_stock))
    checked_failure(render([]), 'stale_snapshot')
    assert render([], rewritten_stock['snapshot'])['status'] == 'rendered'

    invalid_stock = [dict(baseline_stock, schema='other'), dict(baseline_stock, snapshot='0' * 64),
                     dict(baseline_stock, observed_at=NOW - 11), dict(baseline_stock, valid_until=NOW + 101),
                     dict(baseline_stock, observed_at=float(NOW - 10)), dict(baseline_stock, observed_at=True),
                     dict(baseline_stock, valid_until=NOW + 151), dict(baseline_stock, extra=1),
                     dict(baseline_stock, rows={}), dict(baseline_stock, rows=[{}] * 5001)]
    wrong_key = dict(baseline_stock)
    wrong_key['snapshot_sha256'] = wrong_key.pop('snapshot')
    invalid_stock.append(wrong_key)
    invalid_stock.append(dict(baseline_stock, rows=baseline_rows + [dict(baseline_rows[0], sku='FX-0000', stock_status='available')]))
    for changes in ({'preferred_price': True}, {'preferred_price': 0}, {'preferred_price': 19.0},
                    {'expires_at': True}, {'expires_at': NOW - 10}, {'expires_at': NOW + 40.5},
                    {'stock_status': 'reserved'}, {'grade': 'D'}, {'sku': ' '}, {'extra': 1}):
        invalid_stock.append(dict(baseline_stock, rows=[dict(baseline_rows[2], **changes)]))
    missing_key = dict(baseline_rows[2])
    del missing_key['preferred_price']
    invalid_stock.append(dict(baseline_stock, rows=[missing_key]))
    bad_stock_bytes = [encoded(doc) for doc in invalid_stock] + [
        b'{', b'\xff', b' ' * 524289,
        oracle.replace(b'"snapshot":', b'"snapshot":"duplicate","snapshot":', 1),
        oracle.replace(b'"stock_status":"available"', b'"stock_status":"available","stock_status":"reserved_pending"', 1)]
    for bad in bad_stock_bytes:
        fs.install(raw, bad)
        invalid_pair()
    fs.install(raw, oracle)
    del fs.entries[14]
    invalid_pair()

    invalid_sources = [dict(fixture, valid_until=NOW + 141), dict(fixture, observed_at=True),
                       source([unit(0, expires_at=True)]), source([unit(0, expires_at=float('inf'))]),
                       source([unit(0, price_credits=True)]), source([unit(0, standard_fee_credits=True)]),
                       source([unit(0), unit(0, sku='different')]), source([unit(0), unit(1, sku='fx-0000')]),
                       source([unit(0), unit(1, sku='FX-0000')]),
                       source([unit(0), unit(1, sku='FX-0000', name=unit(0)['name'], category_path=['다른 분류'])]),
                       source([unit(0, state='unknown')]), dict(fixture, extra='unexpected')]
    for document in invalid_sources:
        bad = encoded(document)
        sidecar = stock_document(document, bad, [])
        fs.install(bad, encoded(sidecar))
        invalid_pair(sidecar['snapshot'])
    for bad in (raw.replace(b'"shop":', b'"shop":"outseop-r4","shop":', 1),
                raw.replace(b'"grade":"A"', b'"grade":"A","grade":"B"', 1),
                raw.replace(str(NOW + 40).encode(), b'1e999', 1), b' ' * 2097153):
        sidecar = stock_document(fixture, bad, [])
        fs.install(bad, encoded(sidecar))
        invalid_pair(sidecar['snapshot'])

    for fd in (13, 14):
        for unsafe_mode in (stat.S_IFREG | 0o600, stat.S_IFLNK | 0o400, stat.S_IFIFO | 0o400):
            fs.install(raw, oracle)
            fs.entries[fd].st_mode = unsafe_mode
            invalid_pair()
        fs.install(raw, oracle)
        fs.entries[fd].st_uid += 1
        invalid_pair()
        fs.install(raw, oracle)
        fs.entries[fd].st_nlink = 2
        invalid_pair()
        fs.install(raw, oracle)
        fs.replacements[fd] = fs.metadata(99, stat.S_IFREG | 0o400, fs.entries[fd].st_size)
        invalid_pair()
    for fd, unsafe_mode in ((11, stat.S_IFLNK | 0o700), (12, stat.S_IFLNK | 0o700),
                            (12, stat.S_IFDIR | 0o770), (12, stat.S_IFDIR | 0o755)):
        fs.install(raw, oracle)
        fs.entries[fd].st_mode = unsafe_mode
        invalid_pair()
        fs.entries[fd].st_mode = stat.S_IFDIR | 0o700

    def install_document(document, rows):
        document_raw = encoded(document)
        sidecar = stock_document(document, document_raw, rows)
        sidecar_raw = encoded(sidecar)
        assert len(document_raw) <= 2097152 and len(sidecar_raw) <= 524288
        fs.install(document_raw, sidecar_raw)
        return sidecar['snapshot']

    large_units = [unit(index, name=f'Fixture {index} ' + 'x' * 45) for index in range(5000)]
    large_digest = install_document(source(large_units), [stock_row(item) for item in large_units[:3000]])
    checked_failure(prep(), 'capacity_exceeded')
    assert render([items[0]], large_digest)['status'] == 'rendered'
    oversized_digest = install_document(source(large_units + [unit(5000)]), [])
    invalid_pair(oversized_digest)
    long_unit = unit(0, name='합성' * 3100)
    long_digest = install_document(source([long_unit]), [stock_row(long_unit)])
    assert prep()['status'] == 'ready'
    checked_failure(render([items[0]], long_digest), 'capacity_exceeded')
