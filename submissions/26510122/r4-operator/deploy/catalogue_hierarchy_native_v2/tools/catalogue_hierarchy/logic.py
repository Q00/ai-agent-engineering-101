import hashlib
import json
import math
import os
import re
import stat
import time
from contextlib import ExitStack

MAX_BYTES = 2097152
MAX_UNITS = 5000
MAX_OUTPUT = 131072
MAX_REPLY = 6000
FILENAME = 'customer_offer_context.json'
TOP_KEYS = {'schema', 'shop', 'observed_at', 'valid_until', 'units'}
UNIT_KEYS = {'unit_ref', 'sku', 'name', 'category_path', 'state', 'grade', 'price_credits', 'standard_fee_credits', 'expires_at'}
GROUP_KEYS = {'id', 'node_ids', 'queries', 'skus', 'grades', 'max_price_credits', 'min_remaining_seconds', 'attributes'}
ITEM_KEYS = {'group_id', 'sku', 'grade', 'price_credits'}
GRADES = ('A', 'B', 'C')
COLUMNS = ['sku', 'grade', 'name', 'node_id', 'price_credits', 'expires_at', 'available_units']
UNKNOWN_ATTRIBUTES = ['ingredients', 'usage', 'health_compatibility', 'technical_compatibility', 'warranty', 'pack_count_verified']


class CapacityExceeded(Exception):
    pass


def check_directory(info, uid):
    if not stat.S_ISDIR(info.st_mode) or info.st_uid != uid or info.st_mode & 0o022:
        raise OSError('unsafe directory')


def check_file(info, uid):
    if (not stat.S_ISREG(info.st_mode) or info.st_uid != uid or info.st_nlink != 1
            or stat.S_IMODE(info.st_mode) != 0o400 or not 0 < info.st_size <= MAX_BYTES):
        raise OSError('unsafe file')


def identity(info):
    return info.st_dev, info.st_ino


def file_metadata(info):
    return (*identity(info), info.st_mode, info.st_uid, info.st_gid, info.st_nlink,
            info.st_size, info.st_mtime_ns, info.st_ctime_ns)


def read_snapshot():
    uid = os.geteuid()
    root = os.getcwd()
    base_flags = os.O_RDONLY | os.O_NOFOLLOW | os.O_CLOEXEC
    directory_flags = base_flags | os.O_DIRECTORY
    with ExitStack() as stack:
        root_fd = os.open(root, directory_flags)
        stack.callback(os.close, root_fd)
        root_info = os.fstat(root_fd)
        check_directory(root_info, uid)
        parent_fd = os.open('host_inputs', directory_flags, dir_fd=root_fd)
        stack.callback(os.close, parent_fd)
        parent_info = os.fstat(parent_fd)
        check_directory(parent_info, uid)
        fd = os.open(FILENAME, base_flags | os.O_NONBLOCK, dir_fd=parent_fd)
        stack.callback(os.close, fd)
        before = os.fstat(fd)
        check_file(before, uid)
        data = bytearray()
        while len(data) <= before.st_size:
            chunk = os.read(fd, min(65536, before.st_size + 1 - len(data)))
            if not chunk:
                break
            data.extend(chunk)
        after = os.fstat(fd)
        named_file = os.stat(FILENAME, dir_fd=parent_fd, follow_symlinks=False)
        named_parent = os.stat('host_inputs', dir_fd=root_fd, follow_symlinks=False)
        named_root = os.stat(root, follow_symlinks=False)
        check_file(after, uid)
        check_file(named_file, uid)
        check_directory(named_parent, uid)
        check_directory(named_root, uid)
        if (len(data) != before.st_size or file_metadata(before) != file_metadata(after)
                or file_metadata(after) != file_metadata(named_file)
                or identity(parent_info) != identity(named_parent)
                or identity(root_info) != identity(named_root)):
            raise OSError('source changed')
        return data


def unique_object(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise ValueError('duplicate key')
        result[key] = value
    return result


def reject_number(_):
    raise ValueError('invalid number')


def integer(value, minimum):
    return type(value) is int and value >= minimum


def timestamp(value):
    return integer(value, 0) or (type(value) is float and math.isfinite(value) and value >= 0)


def unicode_string(value):
    if not isinstance(value, str):
        return False
    try:
        value.encode('utf-8')
    except UnicodeError:
        return False
    return True


def text_value(value):
    return unicode_string(value) and bool(value.strip())


def exact_keys(value, keys):
    return isinstance(value, dict) and value.keys() == keys


def parse_snapshot(raw):
    source = json.loads(raw.decode('utf-8'), object_pairs_hook=unique_object, parse_constant=reject_number)
    if (not exact_keys(source, TOP_KEYS) or source['schema'] != 'outseop-r4.customer-offers.v1'
            or source['shop'] != 'outseop-r4' or not integer(source['observed_at'], 0)
            or not integer(source['valid_until'], 0) or not isinstance(source['units'], list)
            or len(source['units']) > MAX_UNITS):
        raise ValueError('invalid source')
    if not 0 < source['valid_until'] - source['observed_at'] <= 150:
        raise ValueError('invalid TTL')
    references = set()
    spellings = {}
    catalog = {}
    for unit in source['units']:
        if not exact_keys(unit, UNIT_KEYS):
            raise ValueError('invalid unit keys')
        ref, sku, name = unit['unit_ref'], unit['sku'], unit['name']
        path, fee, expiry = unit['category_path'], unit['standard_fee_credits'], unit['expires_at']
        if (not all(text_value(value) for value in (ref, sku, name))
                or not isinstance(path, list) or not path or not all(map(text_value, path))
                or unit['state'] not in ('available', 'reserved', 'reconciling')
                or unit['grade'] not in GRADES or not integer(unit['price_credits'], 1)
                or (fee is not None and not integer(fee, 0))
                or (expiry is not None and not timestamp(expiry))):
            raise ValueError('invalid unit')
        if ref in references:
            raise ValueError('duplicate unit reference')
        references.add(ref)
        if spellings.setdefault(sku.casefold(), sku) != sku:
            raise ValueError('ambiguous SKU')
        public_facts = (name, tuple(path))
        if catalog.setdefault(sku, public_facts) != public_facts:
            raise ValueError('inconsistent SKU')
    return source, catalog


def public_id(value):
    return (isinstance(value, str) and 1 <= len(value) <= 24 and bool(value.strip())
            and all(' ' <= char <= '~' for char in value))


def valid_group(group):
    if (not isinstance(group, dict) or not group.keys() <= GROUP_KEYS
            or not public_id(group.get('id'))):
        return False
    fields = {
        'node_ids': lambda value: integer(value, 1),
        'queries': lambda value: unicode_string(value) and len(value) <= 256,
        'skus': text_value,
        'grades': lambda value: value in GRADES,
    }
    for field, check in fields.items():
        if field not in group:
            continue
        values = group[field]
        if not isinstance(values, list) or not all(map(check, values)):
            return False
        if field == 'queries' and not 1 <= len(values) <= 12:
            return False
    if 'max_price_credits' in group and not integer(group['max_price_credits'], 1):
        return False
    if 'min_remaining_seconds' in group and not integer(group['min_remaining_seconds'], 0):
        return False
    attributes = group.get('attributes', {})
    return isinstance(attributes, dict) and len(attributes) <= 16 and all(map(unicode_string, attributes))


def valid_args(args):
    if not isinstance(args, dict):
        return False
    if args.get('op') == 'prepare':
        if not args.keys() <= {'op', 'groups'}:
            return False
        groups = args.get('groups', [])
        return (isinstance(groups, list) and len(groups) <= 12 and all(map(valid_group, groups))
                and len({group['id'] for group in groups}) == len(groups))
    if args.get('op') != 'render' or not exact_keys(args, {'op', 'snapshot_sha256', 'items'}):
        return False
    digest, items = args['snapshot_sha256'], args['items']
    if (not isinstance(digest, str) or re.fullmatch('[0-9a-f]{64}', digest) is None
            or not isinstance(items, list) or len(items) > 12):
        return False
    counts = {}
    seen = set()
    for item in items:
        if (not exact_keys(item, ITEM_KEYS) or not public_id(item['group_id'])
                or not text_value(item['sku']) or item['grade'] not in GRADES
                or not integer(item['price_credits'], 1)):
            return False
        group_id = item['group_id']
        key = (item['sku'], item['grade'], item['price_credits'])
        counts[group_id] = counts.get(group_id, 0) + 1
        if key in seen or counts[group_id] > 3:
            return False
        seen.add(key)
    return True


def aggregate(units, now):
    current = {}
    available_count = 0
    for unit in units:
        expiry = unit['expires_at']
        if unit['state'] != 'available' or (expiry is not None and expiry <= now):
            continue
        key = (unit['sku'], unit['grade'], unit['price_credits'])
        available_count += 1
        previous, count = current.get(key, (expiry, 0))
        earliest = None if expiry is None or previous is None else min(expiry, previous)
        current[key] = (earliest, count + 1)
    return current, available_count


def json_size(value):
    return len(json.dumps(value, ensure_ascii=False, separators=(',', ':'), allow_nan=False).encode('utf-8'))


def category_tree(catalog):
    nodes = []
    children = {}
    leaves = {}
    size = 2
    for _, path in catalog.values():
        if path in leaves:
            continue
        parent = None
        for depth, part in enumerate(path, 1):
            edge = (parent, part)
            if edge not in children:
                node_id = len(nodes) + 1
                node = {'id': node_id, 'parent_id': parent, 'path': list(path[:depth])}
                size += json_size(node) + bool(nodes)
                if size > MAX_OUTPUT:
                    raise CapacityExceeded
                nodes.append(node)
                children[edge] = node_id
            parent = children[edge]
        leaves[path] = parent
    return nodes, leaves


def remaining_seconds(expiry, now):
    if expiry is None:
        return None
    if type(expiry) is int:
        return expiry - math.ceil(now)
    return math.floor(expiry - now)


def match_groups(groups, rows, nodes, now):
    paths = {node['id']: node['path'] for node in nodes}
    parents = {node['id']: node['parent_id'] for node in nodes}
    results = []
    for group in groups:
        scope = set(group.get('node_ids', []))
        if 'node_ids' in group:
            allowed = set()
            for node_id, parent_id in parents.items():
                if node_id in scope or parent_id in allowed:
                    allowed.add(node_id)
        queries = [query.casefold() for query in group.get('queries', [])]
        skus = {sku.casefold() for sku in group.get('skus', [])}
        min_remaining = group.get('min_remaining_seconds', 0)
        max_price = group.get('max_price_credits')
        matched = []
        for index, (sku, grade, name, node_id, price, expiry, _) in enumerate(rows):
            if 'node_ids' in group and node_id not in allowed:
                continue
            if 'skus' in group and sku.casefold() not in skus:
                continue
            if 'grades' in group and grade not in group['grades']:
                continue
            if max_price is not None and price > max_price:
                continue
            if min_remaining and (expiry is None or remaining_seconds(expiry, now) < min_remaining):
                continue
            if queries:
                searchable = (sku.casefold(), name.casefold(), *(part.casefold() for part in paths[node_id]))
                if not any(query in field for query in queries for field in searchable):
                    continue
            matched.append(index)
        unknown = list(group.get('attributes', {}))
        results.append({'id': group['id'], 'matched_row_indices': matched,
                        'unknown_constraints': unknown, 'fully_checked': not unknown})
    return results


def unavailable(reason):
    return {'status': 'unavailable', 'reason': reason}


def prepare(args, source, catalog, current, available_count, snapshot, now):
    nodes, leaves = category_tree(catalog)
    rows = []
    for (sku, grade, price), (expiry, count) in current.items():
        name, path = catalog[sku]
        rows.append([sku, grade, name, leaves[path], price, expiry, count])
    result = {'status': 'ready', **snapshot, 'as_of': int(now), 'nodes': nodes,
              'columns': COLUMNS.copy(), 'rows': rows,
              'coverage': {'source_units': len(source['units']), 'available_units': available_count,
                           'returned_rows': len(rows), 'complete': True, 'omitted': 0},
              'unknown_attributes': UNKNOWN_ATTRIBUTES.copy(), 'groups': []}
    if json_size(result) > MAX_OUTPUT:
        raise CapacityExceeded
    result['groups'] = match_groups(args.get('groups', []), rows, nodes, now)
    return result


def render(items, catalog, current, snapshot, now):
    keys = [(item['sku'], item['grade'], item['price_credits']) for item in items]
    if any(key not in current for key in keys):
        return unavailable('selection_unavailable')
    products = []
    lines = []
    for item, key in zip(items, keys):
        sku, grade, price = key
        name, path = catalog[sku]
        expiry, count = current[key]
        remaining = remaining_seconds(expiry, now)
        products.append({'group_id': item['group_id'], 'sku': sku, 'grade': grade, 'name': name,
                         'category_path': list(path), 'price_credits': price, 'expires_at': expiry,
                         'remaining_seconds': remaining, 'available_units': count})
        expiry_text = '남은 유효시간 미확인' if remaining is None else f'남은 유효시간 {remaining}초'
        display_name = json.dumps(name, ensure_ascii=False)
        display_sku = json.dumps(sku, ensure_ascii=False)
        lines.append(f'- {display_name} (SKU {display_sku}, 등급 {grade}) · {price} 크레딧 · {expiry_text} · 시장 판매 단위 1개')
    if items:
        lines.append('수수료와 가스비는 별도입니다. 요청 조건 충족 여부는 확인되지 않았으며 결제 요청은 발급되지 않았습니다.')
    else:
        lines.append('이 요청에 맞는 재고를 확인하지 못했습니다. 품절 확인이나 결제서 발급을 뜻하지 않습니다.')
    reply = '\n'.join(lines)
    if len(reply) > MAX_REPLY:
        raise CapacityExceeded
    return {'status': 'rendered', 'reply': reply, **snapshot, 'products': products,
            'payment_request': {'status': 'not_issued'}, 'conditions_verified': False}


def run(args, kit):
    if not valid_args(args):
        return unavailable('invalid_args')
    try:
        raw = read_snapshot()
        source, catalog = parse_snapshot(raw)
    except (OSError, ValueError, RecursionError):
        return unavailable('invalid_source')
    now = time.time()
    observed, valid_until = source['observed_at'], source['valid_until']
    if not observed <= now < valid_until:
        return unavailable('stale_snapshot')
    digest = hashlib.sha256(raw).hexdigest()
    snapshot = {'observed_at': observed, 'valid_until': valid_until, 'snapshot_sha256': digest}
    if args['op'] == 'render' and args['snapshot_sha256'] != digest:
        return unavailable('stale_snapshot')
    current, available_count = aggregate(source['units'], now)
    try:
        if args['op'] == 'prepare':
            result = prepare(args, source, catalog, current, available_count, snapshot, now)
        else:
            result = render(args['items'], catalog, current, snapshot, now)
        if json_size(result) > MAX_OUTPUT:
            raise CapacityExceeded
        return result
    except CapacityExceeded:
        return unavailable('capacity_exceeded')
