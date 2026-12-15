import hashlib
import json
import math
from pathlib import Path
import re
import unicodedata

PARENT = Path('host_inputs/legacy-stock8.py')
PARENT_SHA = '675bdaa2942f7bdf3d119d10c6e1176f790ae0bacbb22a32cf77ae82de0628c6'
SUMMARY = Path('host_inputs/customer-demand-summary.json')
WORD = re.compile(r'[^\W_]+')


def _words(text):
    return frozenset(WORD.findall(unicodedata.normalize('NFKC', text).casefold()))


def _text(value):
    return (type(value) is str and 1 <= len(value) <= 200 and bool(value.strip())
            and all(unicodedata.category(c) not in {'Cc', 'Cf', 'Cs'} for c in value))


def _number(value):
    return type(value) is int or (type(value) is float and math.isfinite(value))


def _queries(raw, now):
    if not isinstance(raw, dict) or raw.get('schema') != 'r4-customer-demand-summary.v1':
        return ()
    if (type(raw.get('round')) is not int or raw['round'] != 4
            or 'unique_people' not in raw or raw['unique_people'] is not None
            or not isinstance(raw.get('windows'), dict)):
        return ()
    observed, until = raw.get('observed_at'), raw.get('valid_until')
    if not (_number(observed) and _number(until) and observed <= now < until <= observed + 150):
        return ()
    terms = raw.get('trial_terms')
    if not isinstance(terms, list) or len(terms) > 24:
        return ()
    queries = []
    for term in terms:
        if not isinstance(term, dict) or not _text(term.get('canonical')):
            return ()
        if any(type(term.get(key)) is not int or term[key] <= 0
               for key in ('request_events', 'distinct_questions')):
            return ()
        seen = term.get('last_seen')
        if not (_number(seen) and now - 86400 <= seen <= observed):
            return ()
        alternatives = term.get('queries')
        if not isinstance(alternatives, list) or not 1 <= len(alternatives) <= 3:
            return ()
        for query in alternatives:
            if not _text(query) or not (tokens := _words(query)):
                return ()
            queries.append(tokens)
    return queries


def _read_summary():
    with SUMMARY.open('rb') as source:
        data = source.read(131073)
    return json.loads(data.decode('utf-8')) if len(data) <= 131072 else None


class _RequestedCatalog(dict):
    def __init__(self, matches, full):
        super().__init__(matches)
        self.full = full

    def get(self, sku, default=None):
        if sku in self:
            return self[sku]
        # V8 also uses get() to count pending units by category. A category-only
        # lookup preserves that count and cannot pass v8's candidate kind check.
        if sku in self.full:
            return {'category': self.full[sku].get('category')}
        return default


def _prioritize(original, read_summary):
    def candidates(db, inv, catalog, chain, limits, now):
        base = original(db, inv, catalog, chain, limits, now)
        try:
            queries = _queries(read_summary(), now)
        except (OSError, ValueError, RecursionError):
            return base
        if not queries:
            return base
        matches = {}
        for sku, item in catalog.items():
            tokens = frozenset().union(*(_words(item[key]) for key in ('name', 'category')
                                        if isinstance(item.get(key), str)))
            if any(query <= tokens for query in queries):
                matches[sku] = item
        if not matches:
            return base
        requested = original(db, inv, _RequestedCatalog(matches, catalog), chain, limits, now)
        priority = {}
        for row in requested:
            if row['sku'] in matches:
                priority.setdefault(row['sku'], row)
                if len(priority) == 8:
                    break
        if not priority:
            return base
        for row in base:
            priority.setdefault(row['sku'], row)
            if len(priority) == 24:
                break
        return list(priority.values())
    return candidates


def _bind_parent(namespace, read_summary):
    namespace['candidates'] = _prioritize(namespace['candidates'], read_summary)
    return namespace['run']


def _load_parent():
    path = PARENT.absolute()
    source = path.read_bytes()
    if hashlib.sha256(source).hexdigest() != PARENT_SHA:
        raise RuntimeError('v8 parent digest mismatch')
    # V8 enables its existing dependency hash checks under this module name.
    namespace = {'__name__': 'logic', '__file__': str(path)}
    exec(compile(source, str(path), 'exec'), namespace)
    return namespace


def run(args, kit):
    return _bind_parent(_load_parent(), _read_summary)(args, kit)
