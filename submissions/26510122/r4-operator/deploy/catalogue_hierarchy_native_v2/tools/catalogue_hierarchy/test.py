import hashlib
import json
import os
import stat
from types import SimpleNamespace
from unittest.mock import patch

NOW = 1800000000


class FixtureFilesystem:
    O_RDONLY = os.O_RDONLY
    O_NOFOLLOW = os.O_NOFOLLOW
    O_CLOEXEC = os.O_CLOEXEC
    O_DIRECTORY = os.O_DIRECTORY
    O_NONBLOCK = os.O_NONBLOCK
    root = '/synthetic-tool-root'
    filename = 'customer_offer_context.json'
    uid = 1001

    def __init__(self):
        self.paths = {(None, self.root): 11, (11, 'host_inputs'): 12, (12, self.filename): 13}
        self.entries = {11: self.metadata(11, stat.S_IFDIR | 0o700),
                        12: self.metadata(12, stat.S_IFDIR | 0o700)}
        self.opened = set()
        self.replacement = None
        self.install(b'')

    def metadata(self, inode, mode, size=0):
        return SimpleNamespace(st_dev=1, st_ino=inode, st_mode=mode, st_uid=self.uid, st_gid=1,
                               st_nlink=1, st_size=size, st_mtime_ns=1, st_ctime_ns=1)

    def install(self, raw):
        assert not self.opened
        self.raw = raw
        self.entries[13] = self.metadata(13, stat.S_IFREG | 0o400, len(raw))
        self.replacement = None

    def geteuid(self):
        return self.uid

    def getcwd(self):
        return self.root

    def open(self, path, flags, *, dir_fd=None):
        fd = self.paths[(dir_fd, path)]
        expected = self.O_RDONLY | self.O_CLOEXEC | self.O_NOFOLLOW
        expected |= self.O_NONBLOCK if fd == 13 else self.O_DIRECTORY
        assert flags == expected
        assert dir_fd is None or dir_fd in self.opened
        mode = self.entries[fd].st_mode
        if stat.S_ISLNK(mode) or (fd != 13 and not stat.S_ISDIR(mode)):
            raise OSError('synthetic unsafe path')
        if fd == 13:
            self.offset = 0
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
        if fd == 13 and self.replacement is not None:
            return self.replacement
        return self.entries[fd]

    def read(self, fd, count):
        assert fd == 13 and fd in self.opened
        assert stat.S_ISREG(self.entries[fd].st_mode) and 0 < count <= 65536
        chunk = self.raw[self.offset:self.offset + count]
        self.offset += len(chunk)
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
    units[1]['expires_at'] = NOW + 15
    units += [dict(units[0], unit_ref='fixture-private-unknown', expires_at=None),
              dict(units[1], unit_ref='fixture-private-later', expires_at=NOW + 60),
              dict(units[1], unit_ref='fixture-private-earlier', expires_at=NOW + 10),
              dict(units[1], unit_ref='fixture-private-held', state='reserved', expires_at=NOW + 1),
              dict(units[1], unit_ref='fixture-private-expired', expires_at=NOW),
              unit(145, state='reserved', category_path=['합성표본', '보관 분류']),
              unit(146, state='reconciling'), unit(147, expires_at=NOW)]
    fixture = source(units)
    raw = encoded(fixture)
    fs.install(raw)

    def call(args):
        result = run(args, kit)
        assert not fs.opened
        return result

    def prep():
        return call({'op': 'prepare'})

    ready = prep()
    assert set(ready) == {'status', 'observed_at', 'valid_until', 'as_of', 'snapshot_sha256', 'nodes', 'columns', 'rows', 'coverage', 'unknown_attributes', 'groups'}, ready
    assert ready['status'] == 'ready' and ready['as_of'] == NOW
    assert ready['snapshot_sha256'] == hashlib.sha256(raw).hexdigest()
    assert ready['columns'] == ['sku', 'grade', 'name', 'node_id', 'price_credits', 'expires_at', 'available_units']
    assert ready['coverage'] == {'source_units': 150, 'available_units': 145, 'returned_rows': 142, 'complete': True, 'omitted': 0}
    assert ready['groups'] == [] and len(ready['nodes']) == 6
    assert ready['unknown_attributes'] == ['ingredients', 'usage', 'health_compatibility', 'technical_compatibility', 'warranty', 'pack_count_verified']
    paths = {tuple(node['path']): node for node in ready['nodes']}
    root_node = paths[('합성표본',)]
    shared = paths[('합성표본', '달빛')]
    assert root_node['parent_id'] is None and shared['parent_id'] == root_node['id']
    assert paths[('합성표본', '보관 분류')]['parent_id'] == root_node['id']
    for index, row in enumerate(ready['rows']):
        assert row[:3] == [units[index]['sku'], 'A', units[index]['name']]
        node = paths[tuple(units[index]['category_path'])]
        assert row[3] == node['id'] and node['parent_id'] == shared['id'] < node['id']
    assert ready['rows'][0][-2:] == [None, 2]
    assert ready['rows'][1][-2:] == [NOW + 10, 3]
    assert b'fixture-private' not in encoded(ready)

    groups = [{'id': 'typed', 'node_ids': [shared['id']], 'queries': ['α!', '없는 별칭?'],
               'skus': ['fx-0000', 'fx-0001'], 'grades': ['A'], 'max_price_credits': 19,
               'min_remaining_seconds': 0, 'attributes': {'ingredients': '합성 값', 'pack_count_verified': 6}},
              {'id': 'clock', 'skus': ['FX-0000', 'FX-0001'], 'min_remaining_seconds': 10},
              {'id': 'alias', 'queries': ['알려지지 않은 별칭: (∞) / ?!']},
              {'id': 'price', 'max_price_credits': 18},
              {'id': 'grade', 'grades': ['B']},
              {'id': 'scope', 'node_ids': [paths[('합성표본', '달빛', '분류 2')]['id']]}]
    filtered = call({'op': 'prepare', 'groups': groups})
    assert filtered['rows'] == ready['rows'] and filtered['nodes'] == ready['nodes']
    assert filtered['groups'] == [
        {'id': 'typed', 'matched_row_indices': [0], 'unknown_constraints': ['ingredients', 'pack_count_verified'], 'fully_checked': False},
        {'id': 'clock', 'matched_row_indices': [1], 'unknown_constraints': [], 'fully_checked': True},
        {'id': 'alias', 'matched_row_indices': [], 'unknown_constraints': [], 'fully_checked': True},
        {'id': 'price', 'matched_row_indices': [], 'unknown_constraints': [], 'fully_checked': True},
        {'id': 'grade', 'matched_row_indices': [], 'unknown_constraints': [], 'fully_checked': True},
        {'id': 'scope', 'matched_row_indices': list(range(2, 142, 3)), 'unknown_constraints': [], 'fully_checked': True}]

    items = [selection(index) for index in range(12)]

    def render(selected, digest=ready['snapshot_sha256']):
        return call({'op': 'render', 'snapshot_sha256': digest, 'items': selected})

    rendered = render(items)
    assert set(rendered) == {'status', 'reply', 'observed_at', 'valid_until', 'snapshot_sha256', 'products', 'payment_request', 'conditions_verified'}, rendered
    assert rendered['status'] == 'rendered' and len(rendered['products']) == 12
    assert rendered['payment_request'] == {'status': 'not_issued'} and rendered['conditions_verified'] is False
    assert len(rendered['reply']) <= 6000 and rendered['reply'].count('시장 판매 단위 1개') == 12
    assert '남은 유효시간 미확인' in rendered['reply'] and '수수료와 가스비는 별도' in rendered['reply']
    for index, product in enumerate(rendered['products']):
        row = ready['rows'][index]
        remaining = None if row[5] is None else row[5] - NOW
        assert product == {**items[index], 'name': row[2], 'category_path': units[index]['category_path'],
                           'expires_at': row[5], 'remaining_seconds': remaining, 'available_units': row[6]}
        assert product['sku'] in rendered['reply'] and product['name'] in rendered['reply']
    assert b'fixture-private' not in encoded(rendered) and b'standard_fee_credits' not in encoded(rendered)

    empty = render([])
    assert empty == {
        'status': 'rendered',
        'reply': '이 요청에 맞는 재고를 확인하지 못했습니다. 품절 확인이나 결제서 발급을 뜻하지 않습니다.',
        'observed_at': ready['observed_at'],
        'valid_until': ready['valid_until'],
        'snapshot_sha256': ready['snapshot_sha256'],
        'products': [],
        'payment_request': {'status': 'not_issued'},
        'conditions_verified': False,
    }, empty
    assert empty['conditions_verified'] is False

    for missing in (selection(2, price_credits=20), selection(2, grade='B'), selection(2, sku='fx-0002'), selection(145), selection(146), selection(147)):
        checked_failure(render([items[1], missing]), 'selection_unavailable')
    checked_failure(render(items, '0' * 64), 'stale_snapshot')
    checked_failure(render([items[0], selection(0, group_id='other')]), 'invalid_args')
    checked_failure(render([selection(i, group_id='same') for i in range(4)]), 'invalid_args')
    checked_failure(render(items + [selection(12)]), 'invalid_args')
    checked_failure(render([selection(0, price_credits=True)]), 'invalid_args')
    checked_failure(render([selection(0, name='대체 이름')]), 'invalid_args')
    checked_failure(call({'op': 'prepare', 'as_of': NOW}), 'invalid_args')
    checked_failure(call({'op': 'prepare', 'groups': [{'id': 'x', 'min_remaining_seconds': True}]}), 'invalid_args')
    checked_failure(call({'op': 'prepare', 'groups': [{'id': 'x'}, {'id': 'x'}]}), 'invalid_args')

    clock.return_value = NOW + 0.25
    assert render([items[1]])['products'][0]['remaining_seconds'] == 9
    clock.return_value = NOW + 40
    checked_failure(render([items[0], items[2]]), 'selection_unavailable')
    clock.return_value = NOW + 100
    checked_failure(render(items), 'stale_snapshot')
    checked_failure(render([]), 'stale_snapshot')
    clock.return_value = NOW - 11
    checked_failure(prep(), 'stale_snapshot')
    clock.return_value = NOW
    changed = source([dict(units[2], state='reserved'), units[3]])
    fs.install(encoded(changed))
    checked_failure(render([items[2]]), 'stale_snapshot')
    checked_failure(render([items[2]], prep()['snapshot_sha256']), 'selection_unavailable')
    fs.install(raw + b' ')
    checked_failure(render(items), 'stale_snapshot')
    checked_failure(render([]), 'stale_snapshot')

    invalid_sources = [dict(fixture, valid_until=NOW + 141), dict(fixture, observed_at=True),
                       source([unit(0, expires_at=True)]), source([unit(0, expires_at=float('inf'))]),
                       source([unit(0, price_credits=True)]), source([unit(0, standard_fee_credits=True)]),
                       source([unit(0), unit(0, sku='different')]),
                       source([unit(0), unit(1, sku='fx-0000')]),
                       source([unit(0), unit(1, sku='FX-0000')]),
                       source([unit(0), unit(1, sku='FX-0000', name=unit(0)['name'], category_path=['다른 분류'])]),
                       source([unit(0, state='unknown')]), dict(fixture, extra='unexpected')]
    for invalid in invalid_sources:
        invalid_raw = encoded(invalid)
        fs.install(invalid_raw)
        checked_failure(prep(), 'invalid_source')
        checked_failure(render([], hashlib.sha256(invalid_raw).hexdigest()), 'invalid_source')
    for bad_json in (raw.replace(b'"shop":', b'"shop":"outseop-r4","shop":', 1),
                     raw.replace(b'"grade":"A"', b'"grade":"A","grade":"B"', 1),
                     raw.replace(str(NOW + 40).encode(), b'1e999', 1)):
        fs.install(bad_json)
        checked_failure(prep(), 'invalid_source')
        checked_failure(render([], hashlib.sha256(bad_json).hexdigest()), 'invalid_source')

    for unsafe_mode in (stat.S_IFREG | 0o600, stat.S_IFLNK | 0o400, stat.S_IFIFO | 0o400):
        fs.install(raw)
        fs.entries[13].st_mode = unsafe_mode
        checked_failure(prep(), 'invalid_source')
    fs.install(raw)
    fs.entries[13].st_uid += 1
    checked_failure(prep(), 'invalid_source')
    fs.install(raw)
    fs.entries[13].st_nlink = 2
    checked_failure(prep(), 'invalid_source')
    fs.install(raw)
    fs.entries[12].st_mode = stat.S_IFLNK | 0o700
    checked_failure(prep(), 'invalid_source')
    fs.entries[12].st_mode = stat.S_IFDIR | 0o770
    checked_failure(prep(), 'invalid_source')
    fs.entries[12].st_mode = stat.S_IFDIR | 0o700
    fs.replacement = fs.metadata(14, stat.S_IFREG | 0o400, len(raw))
    checked_failure(prep(), 'invalid_source')

    large_units = [unit(index, name=f'Fixture {index} ' + 'x' * 45) for index in range(5000)]
    large_raw = encoded(source(large_units))
    assert len(large_raw) <= 2097152
    fs.install(large_raw)
    checked_failure(prep(), 'capacity_exceeded')
    assert render([items[0]], hashlib.sha256(large_raw).hexdigest())['status'] == 'rendered'
    fs.install(encoded(source(large_units + [unit(5000)])))
    checked_failure(prep(), 'invalid_source')
    fs.install(b' ' * 2097153)
    checked_failure(prep(), 'invalid_source')
    long_reply = encoded(source([unit(0, name='합성' * 3100)]))
    fs.install(long_reply)
    assert prep()['status'] == 'ready'
    checked_failure(render([items[0]], hashlib.sha256(long_reply).hexdigest()), 'capacity_exceeded')
