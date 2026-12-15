import json
import math
import re
import sqlite3
import time
import unicodedata
from contextlib import closing
from pathlib import Path

DB = Path('state/r4-demand/customer-demand.sqlite3')
CATALOG = Path('host_inputs/stock-public-catalog.json')
OUTCOMES = ('no_match', 'offered', 'held', 'checkout')
WINDOWS = {'1h': 3600, '6h': 21600, '24h': 86400}
HEX = re.compile(r'[0-9a-f]{64}')
QUESTION = re.compile(r'[0-9a-fA-F]{64}')
WORDS = re.compile(r'[^\W_]+', re.UNICODE)
PRIVATE = re.compile(
    r'[@<>]|https?\s*[:/]|www\.|(?:\d[\s().+\-]*){7,}\d|'
    r'\b0x[0-9a-f]{8,}\b|\b[0-9a-f]{24,}\b|[a-z0-9_+/=-]{32,}|'
    r'\b[a-z0-9_-]{6,}\.[a-z0-9_-]{6,}\.[a-z0-9_-]{6,}\b|'
    r'\b(?:wallet|password|passphrase|secret|token|bearer|jwt|authorization|private\s+key|api[ _-]*key|'
    r'customer[ _-]*id|user[ _-]*id|order[ _-]*id|tx[ _-]*hash|phone|address|recipient)\b|'
    r'지갑|비밀번호|패스워드|시크릿|토큰|개인정보|연락처|전화번호|이메일|주민등록|배송지|수취인|계좌|개인키|인증키|'
    r'\b(?:ignore|override|execute|system\s+prompt|instructions?|do\s+not|send\s+to|call\s+the|'
    r'checkout|transfer|sign(?:ed)?\s+checkout|pay\s+now)\b|'
    r'무시해|지시사항|명령을|실행해|보내줘|알려줘|결제해|서명해|구매해', re.IGNORECASE)
WEAK_WORDS = frozenset(('a', 'an', 'and', 'any', 'for', 'of', 'or', 'the', 'item', 'product', 'products', '상품', '제품', '용품', '기타'))
SCHEMA = (
    'CREATE TABLE IF NOT EXISTS events (event_ref TEXT PRIMARY KEY, question_hash TEXT NOT NULL, observed_at REAL NOT NULL, intent TEXT NOT NULL, outcome TEXT NOT NULL)',
    'CREATE INDEX IF NOT EXISTS events_time ON events (observed_at)',
    'CREATE TABLE IF NOT EXISTS demand_groups (event_ref TEXT NOT NULL REFERENCES events(event_ref), group_no INTEGER NOT NULL, relation TEXT NOT NULL, PRIMARY KEY (event_ref, group_no))',
    'CREATE TABLE IF NOT EXISTS options (event_ref TEXT NOT NULL, group_no INTEGER NOT NULL, item_no INTEGER NOT NULL, canonical TEXT NOT NULL, queries TEXT NOT NULL, PRIMARY KEY (event_ref, group_no, item_no), FOREIGN KEY (event_ref, group_no) REFERENCES demand_groups(event_ref, group_no))',
    'CREATE TABLE IF NOT EXISTS constraints (event_ref TEXT NOT NULL REFERENCES events(event_ref), constraint_no INTEGER NOT NULL, kind TEXT NOT NULL, value TEXT, PRIMARY KEY (event_ref, constraint_no))',
    'CREATE TABLE IF NOT EXISTS exclusions (event_ref TEXT PRIMARY KEY)',
)
ELIGIBLE = '''WITH eligible AS (
    SELECT e.* FROM events e
    WHERE e.observed_at BETWEEN ? AND ?
      AND NOT EXISTS (SELECT 1 FROM exclusions x WHERE x.event_ref = e.event_ref)
)'''
TRIAL = """WHERE e.outcome = 'no_match'
    AND NOT EXISTS (SELECT 1 FROM constraints c WHERE c.event_ref = e.event_ref)"""
PRODUCT_SQL = '''
, mentions AS (
    SELECT o.canonical, o.queries, e.event_ref, e.question_hash, e.observed_at
    FROM eligible e JOIN options o USING (event_ref)
    {filter}
), ranked AS (
    SELECT canonical, COUNT(DISTINCT event_ref) AS request_events,
           COUNT(DISTINCT question_hash) AS distinct_questions, MAX(observed_at) AS last_seen
    FROM mentions GROUP BY canonical ORDER BY {order} LIMIT 24
), terms AS (
    SELECT m.canonical, j.value AS term, MAX(m.observed_at) AS last_seen
    FROM ranked r JOIN mentions m USING (canonical) JOIN json_each(m.queries) j
    GROUP BY m.canonical, j.value
), selected_terms AS (
    SELECT canonical, term, ROW_NUMBER() OVER (PARTITION BY canonical ORDER BY last_seen DESC, term) AS position
    FROM terms
)
SELECT r.canonical, r.request_events, r.distinct_questions, r.last_seen, s.term
FROM ranked r JOIN selected_terms s USING (canonical)
WHERE s.position <= 3 ORDER BY {order}, s.position
'''


def fields(obj, *names):
    return type(obj) is dict and obj.keys() == set(names)


def enum(value, choices):
    return type(value) is str and value in choices


def literal(value, minimum, maximum):
    return (type(value) is str and minimum <= len(value) <= maximum and value.strip()
            and not any(unicodedata.category(ch).startswith('C') for ch in value))


def timestamp(value):
    return type(value) is int or (type(value) is float and math.isfinite(value))


def hash_matches(value, pattern=HEX):
    return type(value) is str and len(value) == 64 and pattern.fullmatch(value) is not None


def normalized(value):
    return ' '.join(unicodedata.normalize('NFKC', value).casefold().split())


def safe_label(value, minimum, maximum):
    if isinstance(value, str) and re.fullmatch(r'[가-힣]', normalized(value)):
        minimum = min(minimum, 1)
    if not literal(value, minimum, maximum):
        return None
    label = normalized(value)
    if (not minimum <= len(label) <= maximum or not WORDS.search(label)
            or PRIVATE.search(label)
            or any(unicodedata.category(ch).startswith('C') for ch in label)):
        return None
    return label


def terms_in(label, reference):
    if label == reference:
        return True
    tokens = WORDS.findall(label)
    if not any(len(token) >= 2 and token not in WEAK_WORDS for token in tokens):
        return False
    return ' ' + ' '.join(tokens) + ' ' in ' ' + ' '.join(WORDS.findall(reference)) + ' '


def catalog_labels(fixture, now):
    try:
        if fixture is None:
            with CATALOG.open('rb') as file:
                raw = file.read(1048577)
        else:
            raw = fixture.get('catalog_bytes')
        if type(raw) is not bytes or len(raw) > 1048576:
            return ()
        catalog = json.loads(raw)
    except (OSError, ValueError, RecursionError):
        return ()
    if not fields(catalog, 'observed_at', 'valid_until', 'round', 'items'):
        return ()
    start, end = catalog['observed_at'], catalog['valid_until']
    if (type(catalog['round']) is not int or catalog['round'] != 4 or not timestamp(start)
            or not timestamp(end) or not now - 150 <= start <= now <= end <= start + 150
            or type(catalog['items']) is not list):
        return ()
    labels = set()
    for item in catalog['items']:
        if not fields(item, 'sku', 'name', 'category') or not literal(item['sku'], 1, 128):
            return ()
        if not literal(item['name'], 1, 240) or not literal(item['category'], 1, 160):
            return ()
        for key in ('name', 'category'):
            label = safe_label(item[key], 1, 240)
            if label:
                labels.add(label)
    return labels


def parse_record(args, fixture, now):
    if not fields(args, 'op', 'source', 'event_ref', 'question_hash', 'observed_at', 'source_text', 'interpretation', 'outcome'):
        return None
    ref, question = args['event_ref'], args['question_hash']
    observed, text, outcome = args['observed_at'], args['source_text'], args['outcome']
    if (not enum(args['source'], ('external_completed',)) or not hash_matches(ref)
            or not hash_matches(question, QUESTION) or not timestamp(observed)
            or not now - 172800 <= observed <= now or type(text) is not str
            or not 1 <= len(text) <= 4000 or not enum(outcome, OUTCOMES)):
        return None
    interpretation = args['interpretation']
    if not fields(interpretation, 'intent', 'groups', 'constraints'):
        return None
    intent, groups, constraints = (interpretation[k] for k in ('intent', 'groups', 'constraints'))
    if (not enum(intent, ('inquiry', 'conditional_purchase', 'purchase'))
            or type(groups) is not list or not 1 <= len(groups) <= 4
            or type(constraints) is not list or len(constraints) > 8):
        return None
    catalog = catalog_labels(fixture, now)
    group_rows, option_rows, constraint_rows = [], [], []
    for group_no, group in enumerate(groups):
        if (not fields(group, 'relation', 'items') or not enum(group['relation'], ('any_of', 'all_of'))
                or type(group['items']) is not list or not 1 <= len(group['items']) <= 4):
            return None
        group_rows.append((ref, group_no, group['relation']))
        for item_no, item in enumerate(group['items']):
            if not fields(item, 'product_phrase', 'canonical', 'queries'):
                return None
            phrase = safe_label(item['product_phrase'], 2, 100)
            canonical = safe_label(item['canonical'], 2, 80)
            queries = item['queries']
            if (phrase is None or item['product_phrase'] not in text or canonical is None
                    or type(queries) is not list or not 1 <= len(queries) <= 3):
                return None
            labels = [safe_label(query, 1, 80) for query in queries]
            for label in [canonical, *labels]:
                if label is None:
                    return None
                if label == phrase:
                    continue
                if not catalog or not (terms_in(label, phrase) or any(terms_in(label, entry) for entry in catalog)):
                    return None
            option_rows.append((ref, group_no, item_no, canonical, json.dumps(list(dict.fromkeys(labels)), ensure_ascii=False)))
    for constraint_no, constraint in enumerate(constraints):
        if not fields(constraint, 'kind', 'source_span', 'value'):
            return None
        kind, span, value = (constraint[k] for k in ('kind', 'source_span', 'value'))
        if (not enum(kind, ('price_max', 'quantity', 'grade', 'expiry', 'other'))
                or not literal(span, 1, 160) or span not in text or PRIVATE.search(normalized(span))):
            return None
        if value is not None and (not literal(value, 1, 160) or value not in span):
            return None
        constraint_rows.append((ref, constraint_no, kind, value))
    return (ref, question.lower(), observed, intent, outcome), group_rows, option_rows, constraint_rows


def product_stats(db, bounds, trial=False):
    ranking = 'distinct_questions DESC, last_seen DESC, canonical' if trial else 'request_events DESC, distinct_questions DESC, last_seen DESC, canonical'
    # Qualify the ranking columns again after joining the selected terms.
    sql = PRODUCT_SQL.format(filter=TRIAL if trial else '', order=ranking)
    sql = sql.replace('ORDER BY ' + ranking + ', s.position',
                      'ORDER BY ' + ', '.join('r.' + field for field in ranking.split(', ')) + ', s.position')
    products = {}
    for canonical, events, questions, last_seen, term in db.execute(ELIGIBLE + sql, bounds):
        product = products.setdefault(canonical, {'canonical': canonical, 'queries': [], 'request_events': events,
                                                  'distinct_questions': questions, 'last_seen': last_seen})
        product['queries'].append(term)
    return list(products.values())


def summarize(db, now):
    windows = {}
    trial_terms = []
    for name, seconds in WINDOWS.items():
        outcomes = dict.fromkeys(OUTCOMES, 0)
        events, questions, products = 0, 0, []
        if db is not None:
            bounds = (now - seconds, now)
            events, questions = db.execute(ELIGIBLE + ' SELECT COUNT(*), COUNT(DISTINCT question_hash) FROM eligible', bounds).fetchone()
            outcomes.update(db.execute(ELIGIBLE + ' SELECT outcome, COUNT(*) FROM eligible GROUP BY outcome', bounds))
            products = product_stats(db, bounds)
            if name == '24h':
                trial_terms = product_stats(db, bounds, trial=True)
        windows[name] = {'request_events': events, 'distinct_questions': questions,
                         'outcomes': outcomes, 'top_products': products}
    return {'status': 'ok', 'summary': {'schema': 'r4-customer-demand-summary.v1', 'round': 4,
            'observed_at': now, 'valid_until': now + 150, 'unique_people': None,
            'windows': windows, 'trial_terms': trial_terms}}


def run(args, kit):
    if type(args) is not dict or type(args.get('op')) is not str:
        return {'status': 'ignored'}
    fixture = getattr(kit, 'customer_demand_fixture', None) if kit.testing else None
    if kit.testing and (type(fixture) is not dict or 'db_path' not in fixture):
        return {'status': 'error'}
    path = Path(fixture['db_path']) if fixture is not None else DB
    now = fixture.get('clock', time.time()) if fixture is not None else time.time()
    op = args['op']
    try:
        if op == 'summary' and fields(args, 'op'):
            if not path.exists():
                return summarize(None, now)
            with closing(sqlite3.connect(path.resolve().as_uri() + '?mode=ro', uri=True, timeout=4)) as db:
                db.execute('BEGIN')
                return summarize(db, now)
        if op == 'record':
            record = parse_record(args, fixture, now)
            if record is None:
                return {'status': 'ignored'}
        elif op == 'exclude':
            if (not fields(args, 'op', 'source', 'event_refs')
                    or not enum(args['source'], ('trusted_health_registry',))
                    or type(args['event_refs']) is not list or len(args['event_refs']) > 2000
                    or not all(hash_matches(ref) for ref in args['event_refs'])):
                return {'status': 'ignored'}
            refs = list(dict.fromkeys(args['event_refs']))
            if not refs:
                return {'status': 'ok', 'excluded': 0}
        else:
            return {'status': 'ignored'}
        path.parent.mkdir(parents=True, exist_ok=True)
        with closing(sqlite3.connect(path, timeout=4)) as db, db:
            db.execute('PRAGMA foreign_keys = ON')
            db.execute('BEGIN IMMEDIATE')
            for ddl in SCHEMA:
                db.execute(ddl)
            if op == 'exclude':
                cursor = db.executemany('INSERT INTO exclusions VALUES (?) ON CONFLICT(event_ref) DO NOTHING', [(ref,) for ref in refs])
                return {'status': 'ok', 'excluded': cursor.rowcount}
            event, groups, options, constraints = record
            cursor = db.execute('INSERT INTO events VALUES (?, ?, ?, ?, ?) ON CONFLICT(event_ref) DO NOTHING', event)
            if not cursor.rowcount:
                return {'status': 'duplicate'}
            db.executemany('INSERT INTO demand_groups VALUES (?, ?, ?)', groups)
            db.executemany('INSERT INTO options VALUES (?, ?, ?, ?, ?)', options)
            db.executemany('INSERT INTO constraints VALUES (?, ?, ?, ?)', constraints)
            return {'status': 'recorded', 'groups': len(groups), 'options': len(options)}
    except (sqlite3.Error, OSError, UnicodeError):
        return {'status': 'error'}
