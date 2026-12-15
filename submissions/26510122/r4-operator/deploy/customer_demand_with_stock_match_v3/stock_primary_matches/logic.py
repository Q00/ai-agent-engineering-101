"""OpenAI Codex gpt-6.2-sol. Inherited R4 Stock schema retains its original authorship."""
from contextlib import closing, contextmanager
import fcntl
import hashlib
import json
import math
import os
import re
import secrets
import sqlite3
import stat
import time
import unicodedata

DB = 'file:state/r4-benefits/benefits.sqlite3?mode=ro'
DIRECTORIES = ('state', 'r4-demand')
CACHE = 'stock-primary-matches.json'
SCHEMA = 'r4-stock-primary-matches.v1'
LABELS = ('primary', 'different_use', 'unknown')
HEX = re.compile('[0-9a-f]{64}')
SKU = re.compile('[A-Za-z0-9_-]{1,64}')
MAX_CACHE = 16384


def canonical(value):
    return json.dumps(value, sort_keys=True, ensure_ascii=False, separators=(',', ':'), allow_nan=False).encode('utf-8')


def digest(value):
    return hashlib.sha256(canonical(value)).hexdigest()


def unique_keys(pairs):
    obj = {}
    for key, value in pairs:
        if key in obj:
            raise ValueError('duplicate JSON key')
        obj[key] = value
    return obj


def bad_constant(value):
    raise ValueError('nonfinite JSON constant')


def decode(data):
    return json.loads(data, object_pairs_hook=unique_keys, parse_constant=bad_constant)


def safe_text(value, limit):
    return (type(value) is str and 0 < len(value) <= limit and bool(value.strip())
            and all(unicodedata.category(c) not in ('Cc', 'Cf', 'Cs', 'Zl', 'Zp') for c in value))


def build_scope(plan_id, expires, lexical_choices, now):
    """Derive the public descriptor from a private plan, or return idle."""
    idle = {'status': 'idle'}
    if (not safe_text(plan_id, 128) or type(expires) not in (int, float)
            or not 0 < expires <= 10**11 or type(now) not in (int, float)
            or not 0 <= now < math.floor(expires) or type(lexical_choices) is not list
            or not 1 <= len(lexical_choices) <= 24):
        return idle
    public = []
    identities = []
    seen = set()
    for row in lexical_choices:
        if type(row) is not dict:
            return idle
        sku, name, category, kind = (row.get(key) for key in ('sku', 'name', 'category', 'kind'))
        price, queries = row.get('list_price'), row.get('requested_terms')
        if (type(sku) is not str or not SKU.fullmatch(sku) or sku in seen
                or not safe_text(name, 512) or not safe_text(category, 512) or kind not in ('food', 'goods')
                or type(price) is not int or not 1 <= price <= 10**12 or type(queries) is not list
                or not 1 <= len(queries) <= 3 or not all(safe_text(q, 100) for q in queries)):
            return idle
        seen.add(sku)
        pair = dict(queries=list(queries), sku=sku, name=name, category=category, kind=kind)
        public.append(pair)
        identities.append(dict(pair, list_price=price))
    scope = digest([plan_id, expires, identities])
    pairs = [dict(pair, id=digest([scope, pair])) for pair in public]
    return dict(status='prepared', scope=scope, valid_until=math.floor(expires), pairs=pairs)


def ordered_results(prepared, results):
    expected = [pair['id'] for pair in prepared['pairs']]
    if type(results) is not list or len(results) != len(expected):
        return None
    labels = {}
    for row in results:
        if type(row) is not dict or row.keys() != {'id', 'match'}:
            return None
        ident, label = row['id'], row['match']
        if type(ident) is not str or ident not in expected or ident in labels or label not in LABELS:
            return None
        labels[ident] = label
    return [dict(id=ident, match=labels[ident]) for ident in expected]


def cached_primary(prepared, cache, now):
    """Return primary pair IDs from a complete current cache, or None."""
    if (not isinstance(prepared, dict) or prepared.get('status') != 'prepared'
            or type(cache) is not dict or cache.keys() != {'schema', 'scope', 'valid_until', 'results'}
            or cache['schema'] != SCHEMA or cache['scope'] != prepared['scope']
            or type(cache['valid_until']) is not int or cache['valid_until'] != prepared['valid_until']
            or not 0 <= now < cache['valid_until']):
        return None
    rows = ordered_results(prepared, cache['results'])
    return None if rows is None else {row['id'] for row in rows if row['match'] == 'primary'}


@contextmanager
def directory(create=False):
    flags = os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW
    fd = os.open('.', flags)
    uid = os.geteuid()
    try:
        for index, part in enumerate(DIRECTORIES):
            if create:
                try:
                    os.mkdir(part, mode=0o700, dir_fd=fd)
                except FileExistsError:
                    pass
            child = os.open(part, flags, dir_fd=fd)
            os.close(fd)
            fd = child
            info = os.fstat(fd)
            if info.st_mode & 0o022 or info.st_uid not in ({uid, 0} if index == 0 else {uid}):
                raise PermissionError('unsafe cache directory')
        yield fd
    finally:
        os.close(fd)


def read_at(directory_fd):
    flags = os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK
    try:
        fd = os.open(CACHE, flags, dir_fd=directory_fd)
    except FileNotFoundError:
        return None
    with os.fdopen(fd, 'rb') as stream:
        info = os.fstat(stream.fileno())
        if (not stat.S_ISREG(info.st_mode) or info.st_uid != os.geteuid()
                or info.st_nlink != 1 or info.st_mode & 0o077):
            raise PermissionError('unsafe cache file')
        data = stream.read(MAX_CACHE + 1)
    try:
        return decode(data.decode('utf-8')) if len(data) <= MAX_CACHE else None
    except (ValueError, RecursionError):
        return None


def read_cache():
    """Read the fixed private cache. Missing, unsafe or malformed data returns None."""
    try:
        with directory() as fd:
            return read_at(fd)
    except OSError:
        return None


def store_at(fd, entry):
    temp = '.stock-primary-' + secrets.token_hex(16)
    file_fd = os.open(temp, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW, 0o600, dir_fd=fd)
    try:
        with os.fdopen(file_fd, 'wb') as stream:
            stream.write(canonical(entry))
            stream.flush()
            os.fsync(stream.fileno())
        os.replace(temp, CACHE, src_dir_fd=fd, dst_dir_fd=fd)
    finally:
        try:
            os.unlink(temp, dir_fd=fd)
        except FileNotFoundError:
            pass


def current(now):
    with closing(sqlite3.connect(DB, uri=True, timeout=0.25)) as db:
        db.execute('PRAGMA query_only=ON')
        rows = db.execute('''SELECT p.id,p.expires,p.choices FROM stock_plan p
                             WHERE p.status='draft' AND p.expires>?
                               AND EXISTS (SELECT 1 FROM stock_audit a WHERE a.reference=p.id
                                           AND a.event='liquidity_draft_policy')
                             ORDER BY p.planned DESC,p.id DESC''', (now,))
        for ident, expires, source in rows:
            if not isinstance(source, str) or len(source) > 524288:
                return {'status': 'idle'}
            settings = decode(source)
            if not isinstance(settings, dict):
                return {'status': 'idle'}
            if 'lexical_choices' in settings:
                return build_scope(ident, expires, settings['lexical_choices'], time.time())
    return {'status': 'idle'}


def record(args):
    ignored = {'status': 'ignored'}
    if (args.keys() != {'op', 'scope', 'results'} or type(args['scope']) is not str
            or not HEX.fullmatch(args['scope'])):
        return ignored
    prepared = current(time.time())
    if prepared.get('scope') != args['scope'] or ordered_results(prepared, args['results']) is None:
        return ignored
    with directory(create=True) as fd:
        fcntl.flock(fd, fcntl.LOCK_EX)
        # A waiting writer must validate against the draft it sees under the lock.
        prepared = current(time.time())
        if prepared.get('scope') != args['scope']:
            return ignored
        results = ordered_results(prepared, args['results'])
        if results is None:
            return ignored
        existing = read_at(fd)
        now = time.time()
        if now >= prepared['valid_until']:
            return ignored
        if cached_primary(prepared, existing, now) is not None:
            prior = ordered_results(prepared, existing['results'])
            return {'status': 'duplicate'} if prior == results else ignored
        store_at(fd, dict(schema=SCHEMA, scope=prepared['scope'], valid_until=prepared['valid_until'], results=results))
    return {'status': 'recorded'}


def run(args, kit):
    if not isinstance(args, dict):
        return {'status': 'ignored'}
    prepare = args == {'op': 'prepare'}
    try:
        if prepare:
            prepared = current(time.time())
            if prepared['status'] == 'prepared':
                cache = read_cache()
                now = time.time()
                if now >= prepared['valid_until'] or cached_primary(prepared, cache, now) is not None:
                    return {'status': 'idle'}
            return prepared
        if args.get('op') == 'record':
            return record(args)
    except (OSError, sqlite3.Error, ValueError, RecursionError):
        if prepare:
            return {'status': 'idle'}
    return {'status': 'ignored'}
