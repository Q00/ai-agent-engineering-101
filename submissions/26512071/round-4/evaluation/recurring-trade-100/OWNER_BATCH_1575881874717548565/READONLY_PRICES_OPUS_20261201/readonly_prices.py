"""READONLY_PRICES_OPUS_20261201: fixed no-parameter read-only MarketAI price proposal stage.

POST /api/owned-decision/prices (empty body, no query; same loopback + app-key boundary) -> DecisionService.prices ->
run(): the server alone collects ALL current inventory units (authenticated SDK Market.call GET /api/inventory as
'shop'), the public catalog rows of those SKUs, the latest buyer forum texts (ORIGINAL, with id + sha256), and the
cost evidence joined from the read-only bounds receipt + read-only ledger. Certs are verified cryptographically by
sale_native.verify_cert (no caller inventory/cert is ever accepted). Exactly ONE self.model.complete(messages,
max_tokens, timeout) with system WORLD+'\\n\\n'+FORMAT. The reply is parsed, never dispatched: only a completed
action=reply frame (or the bare completed result object) is accepted; every other action/move frame is rejected.
Output: a PRIVATE HMAC-sealed proposal file (raw reply unchanged). No price/card/ledger/publication mutation."""
import hashlib
import hmac
import json
import math
import os
import re
import secrets
import sqlite3
import sys
import threading
from pathlib import Path

HERE = Path(__file__).resolve().parent
OB = HERE.parent
R4 = OB.parents[2]
KIT = R4.parents[2] / 'scripts' / 'round4'
for _p in (str(KIT), str(OB / 'SALE_NATIVE_OPUS_20261201')):
    if _p not in sys.path:
        sys.path.insert(0, _p)
import sale_native  # noqa: E402  read-only crypto helper (verify_cert only; no floor/reader policy is loaded)

SCHEMA = 'readonly-price-proposal-v1'
FACTS_SCHEMA = 'readonly-price-facts-v1'
FACTS_MARK = '\nFACTS_JSON='
MODEL_DEADLINE_S = 170
MAX_TOKENS = 4000
MAX_BUYER_SOURCES = 40
RESULT_KEYS = {'nonce', 'input_digest', 'prices'}
ROW_KEYS = {'unit', 'sku', 'price_credits', 'qty', 'basis_source_ids'}
CATALOG_KEYS = ('sku', 'name', 'category', 'list_price', 'kind', 'shelf_hours')
INSTRUCTIONS = (
    'Owner read-only price request. Propose a sale price for EVERY unit below, exactly once each, from the buyer '
    'texts, catalog rows and cost evidence. Do not use any tool; nothing is published or sold. A cost with status '
    '"unknown" means no floor is known: do not invent one. Answer with one JSON object and nothing else: '
    '{"thought": "...", "action": "reply", "args": {"to": <nonce>, "text": "<short>", "state": "completed", '
    '"data": {"nonce": <nonce>, "input_digest": <input_digest>, "prices": [{"unit": ..., "sku": ..., '
    '"price_credits": <positive integer>, "qty": <positive integer <= unit qty>, '
    '"basis_source_ids": [<buyer source ids used>]}]}}}')
PRIVATE = Path('C:/Users/qkrgk/AppData/Local/hermes/cache/scratch/readonly-prices-private')
ROW_GATES = {'publication': False, 'releasable': False, 'sale_ready': False}
_TOKENISH = re.compile(rb'(?i)(bearer\s+[A-Za-z0-9._-]{8,}|eyJ[A-Za-z0-9_-]{8,}\.[A-Za-z0-9_-]{8,}\.)')
_LOCK = threading.Lock()


class Config:
    def __init__(self, price_root, db_path, out_dir, key_path, evidence_dir=None):
        self.price_root, self.db_path = Path(price_root), Path(db_path)
        self.out_dir, self.key_path = Path(out_dir), Path(key_path)
        self.evidence_dir = Path(evidence_dir) if evidence_dir else self.out_dir / 'evidence'


def default_config():
    # proposal, raw evidence and HMAC secret all live in private Hermes scratch OUTSIDE the repo
    return Config(R4, R4 / '.kit' / 'recurring_trade_100_v1.sqlite3', PRIVATE / 'proposals',
                  PRIVATE / 'keys' / 'hmac.key', PRIVATE / 'evidence')


class Refuse(Exception):
    def __init__(self, code, error):
        super().__init__(error)
        self.code, self.error = code, error


class Reject(ValueError):
    pass


def sha256(b):
    return hashlib.sha256(b).hexdigest()


def canon(x):
    return json.dumps(x, sort_keys=True, separators=(',', ':'), ensure_ascii=False).encode('utf-8')


def _key(cfg):
    cfg.key_path.parent.mkdir(parents=True, exist_ok=True)
    if not cfg.key_path.exists():
        try:
            fd = os.open(str(cfg.key_path), os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
            with os.fdopen(fd, 'wb') as f:
                f.write(secrets.token_bytes(32))
        except FileExistsError:
            pass
    k = cfg.key_path.read_bytes()
    if len(k) != 32:
        raise Refuse(500, 'hmac_key_malformed')
    return k


def _num(v):
    return isinstance(v, (int, float)) and not isinstance(v, bool) and math.isfinite(v) and v > 0


def _credential_bearing(raw, tokens):
    return bool(_TOKENISH.search(raw)) or any(isinstance(t, str) and t and t.encode('utf-8') in raw
                                              for t in tokens.values())


# ---- server-fixed collectors

def _market(svc):
    mk = getattr(svc.kit, 'mk', None)
    if mk is None or Path(mk.__file__).resolve() != (KIT / 'market_kit.py').resolve():
        raise Refuse(503, 'sdk_market_not_official')
    ctx = svc.ctx
    if not (isinstance(ctx, dict) and isinstance(ctx.get('market'), str) and isinstance(ctx.get('tokens'), dict)
            and ctx['tokens'].get('shop') and isinstance(ctx.get('name'), str) and ctx['name']
            and isinstance((ctx.get('addresses') or {}).get('shop'), str)):
        raise Refuse(503, 'actor_ctx_unavailable')
    m = mk.Market(ctx['market'])
    m.token = ctx['tokens']                       # same dict by reference; never copied, returned or logged
    # Market certificates bind the SDK actor nickname (ctx.name), not its wallet address.
    return m, ctx['name']


def _get_json(fn):
    r = fn()
    if r.status_code != 200:
        raise Refuse(502, 'market_status_%d' % r.status_code)
    return r.content, r.json()


def collect_market(svc):
    m, shop = _market(svc)
    try:
        inv_raw, inv = _get_json(lambda: m.call('GET', '/api/inventory', 'shop'))
        cat_raw, cat = _get_json(lambda: m.c.get(f'{m.base}/api/catalog'))
        forum_raw, forum = _get_json(lambda: m.c.get(f'{m.base}/api/forum', params={'limit': 100}))
        if any(_credential_bearing(b, m.token) for b in (inv_raw, cat_raw, forum_raw)):
            raise Refuse(502, 'credential_bearing_body')  # rejected: never stored, never sanitized-and-called-original
    except Refuse:
        raise
    except Exception as e:                        # class only: a message may carry secrets
        raise Refuse(502, 'market_read_failed:' + type(e).__name__)
    finally:
        m.c.close()
    return shop, (inv_raw, inv), (cat_raw, cat), (forum_raw, forum)


def ledger_tx(cfg):
    """Read-only (mode=ro) confirmed tx hashes per SKU from the local ledger (single + batch hold receipts)."""
    out, rows = {}, []
    if not cfg.db_path.exists():
        return out, sha256(canon(rows)), rows
    c = sqlite3.connect('file:%s?mode=ro' % cfg.db_path.as_posix(), uri=True)
    try:
        rows += [list(r) for r in c.execute("select i.sku, i.quote_id, o.tx_hash from intents i join outcomes o "
                                            "on o.intent_id = i.id where o.status = 'confirmed' order by i.id")]
        try:
            rows += [list(r) for r in c.execute('select sku, quote_id, tx_hash from batch_hold_receipts order by id')]
        except sqlite3.OperationalError:
            pass
    finally:
        c.close()
    for sku, _, tx in rows:
        out.setdefault(sku, set()).add(tx)
    return out, sha256(canon(rows)), rows


def cost_evidence(units, bounds, txs):
    """No independently verified unit+SKU+tx+amount+mandatory-fee source exists here, so cost is a FACTUAL unknown
    for every unit: all numeric cost fields null, no floor policy/calculation. A ledger-confirmed tx plus mutable bounds
    amounts is NOT cost proof; those amounts are kept only as untrusted private evidence (never shown to the model)."""
    ev, untrusted = [], []
    for u in units:
        s = (bounds.get('skus') or {}).get(u['sku'])
        s = s if isinstance(s, dict) else {}
        aw = s.get('acquisition_wei')
        tx = aw.get('tx_hash') if isinstance(aw, dict) else None
        ev.append({'unit': u['unit'], 'sku': u['sku'], 'status': 'unknown', 'all_in_cost_credits': None,
                   'cost_upper_bound_credits': None, 'floor_credits': None, 'cost_verified': False,
                   'reason': 'no_independent_cost_verification_source',
                   'bounds_unit_matches': s.get('unit') == u['unit'],
                   'ledger_tx_seen': bool(tx) and tx in txs.get(u['sku'], ())})
        untrusted.append({'unit': u['unit'], 'sku': u['sku'], 'bounds_entry_untrusted': s or None})
    return ev, untrusted


def build_facts(svc, cfg, now, nonce):
    shop, (inv_raw, inv), (cat_raw, cat), (forum_raw, forum) = collect_market(svc)
    units = [u for u in (inv.get('units') if isinstance(inv, dict) else None) or [] if isinstance(u, dict)]
    if not units:
        raise Refuse(409, 'inventory_empty')
    rows = cat if isinstance(cat, list) else (cat.get('catalog') or cat.get('items') or []) if isinstance(cat, dict) else []
    by_sku = {}
    for r in rows:
        if isinstance(r, dict) and isinstance(r.get('sku'), str):
            by_sku.setdefault(r['sku'], []).append(r)
    for u in units:
        if not (isinstance(u.get('unit'), str) and isinstance(u.get('sku'), str)):
            raise Refuse(409, 'inventory_unit_malformed')
        if not sale_native.verify_cert(u, u['sku'], shop):
            raise Refuse(409, 'cert_crypto_rejected')
        if len(by_sku.get(u['sku'], [])) != 1:
            raise Refuse(409, 'catalog_exact_binding_missing')
        kind, cb = by_sku[u['sku']][0].get('kind'), u['cert']['cert']
        if cb.get('kind') != kind or kind not in ('goods', 'food'):
            raise Refuse(409, 'catalog_kind_binding_mismatch')
        e = u.get('expires_at')
        if e is None:
            if kind != 'goods' or cb.get('expires_at') is not None:
                raise Refuse(409, 'none_expiry_only_for_catalog_goods')
        elif not (_num(e) and e > now):
            raise Refuse(409, 'unit_expired')
        elif not (_num(cb.get('expires_at')) and cb['expires_at'] == e):
            raise Refuse(409, 'cert_expiry_binding_mismatch')
    if len({u['unit'] for u in units}) != len(units):
        raise Refuse(409, 'duplicate_inventory_unit')
    bounds_raw = (cfg.price_root / 'adaptive_price_bounds.json').read_bytes()
    bounds = json.loads(bounds_raw)
    cap = bounds.get('max_policy_age_seconds')
    if not (isinstance(cap, int) and not isinstance(cap, bool) and cap > 0):
        raise Refuse(409, 'native_ttl_cap_unavailable')
    txs, ledger_sha, ledger_rows = ledger_tx(cfg)
    costs, untrusted = cost_evidence(units, bounds, txs)
    skus = {u['sku'] for u in units}
    catalog = sorted(({k: r.get(k) for k in CATALOG_KEYS} for r in rows if isinstance(r, dict) and r.get('sku') in skus),
                     key=lambda r: r['sku'])
    posts = forum if isinstance(forum, list) else (forum.get('posts') or []) if isinstance(forum, dict) else []
    buyers = sorted((p for p in posts if isinstance(p, dict) and p.get('role') == 'buyer'
                     and isinstance(p.get('id'), int) and isinstance(p.get('text'), str)), key=lambda p: -p['id'])
    sources = [{'id': p['id'], 'ts': p.get('ts'), 'sha256': sha256(p['text'].encode('utf-8')), 'text': p['text']}
               for p in buyers[:MAX_BUYER_SOURCES]]
    try:
        orig = json.loads((cfg.price_root / 'adaptive_price_proposal.json').read_bytes())
        t = orig.get('generated_at')
        original = {'generated_at': t, 'age_s': now - t if _num(t) else None,
                    'ttl_expired': not _num(t) or now - t > cap, 'prices_sha256': sha256(canon(orig.get('prices'))),
                    'used': False}
    except (OSError, ValueError, AttributeError):
        original = {'generated_at': None, 'ttl_expired': True, 'used': False}
    cost_by = {c['unit']: c for c in costs}
    facts = {'schema': FACTS_SCHEMA, 'nonce': nonce, 'issued_at': now,
             'units': [{'unit': u['unit'], 'sku': u['sku'], 'grade': u.get('grade'),
                        'cert_issued_grade': u['cert']['cert'].get('grade'),  # immutable; may differ (degradation)
                        'kind': u['cert']['cert'].get('kind'), 'category': u.get('category'),
                        'expires_at': u.get('expires_at'), 'qty': u.get('qty', 1),
                        'cert_sha256': sha256(canon(u['cert'])),
                        'cost': {k: cost_by[u['unit']][k] for k in ('status', 'all_in_cost_credits', 'floor_credits')}}
                       for u in units],
             'catalog': catalog, 'buyer_sources': sources}
    facts['input_digest'] = sha256(canon(facts))
    snaps = {'inventory_raw_sha256': sha256(inv_raw), 'catalog_raw_sha256': sha256(cat_raw),
             'forum_raw_sha256': sha256(forum_raw), 'bounds_sha256': sha256(bounds_raw), 'ledger_rows_sha256': ledger_sha,
             'buyer_sources': [{'id': s['id'], 'sha256': s['sha256']} for s in sources]}
    private = {'inventory_body': inv_raw, 'catalog_body': cat_raw, 'forum_body': forum_raw, 'bounds_body': bounds_raw,
               'ledger_rows': canon(ledger_rows), 'cost_untrusted': canon(untrusted)}
    return facts, costs, cap, original, snaps, private


def save_private_evidence(cfg, nonce, private):
    """Exact original response BODY bytes (no headers/tokens; ctx never snapshotted) + hashes, write-once."""
    d = cfg.evidence_dir / nonce
    d.mkdir(parents=True, exist_ok=False)
    out = {}
    for name, raw in private.items():
        path = d / (name + '.bin')
        fd = os.open(str(path), os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
        with os.fdopen(fd, 'wb') as f:
            f.write(raw)
        out[name] = {'file': str(path), 'sha256': sha256(raw), 'bytes': len(raw)}
    return out


# ---- strict reply contract (parse only; nothing named in the reply is ever executed)

def strict_loads(text):
    def pairs(ps):
        d = {}
        for k, v in ps:
            if k in d:
                raise Reject('duplicate_key:' + k)
            d[k] = v
        return d

    def const(c):
        raise Reject('non_finite_number')
    s = text.strip() if isinstance(text, str) else ''
    if not s.startswith('{'):
        raise Reject('not_strict_json')
    try:
        return json.loads(s, object_pairs_hook=pairs, parse_constant=const)
    except Reject:
        raise
    except ValueError:
        raise Reject('not_strict_json')


def extract_result(obj, nonce):
    """Only an exact completed reply addressed to the issued server nonce: action frame {thought?, action:'reply',
    args:{to, text?, data, state:'completed'}} or the standard completed reply result envelope {to, text?, data,
    state:'completed'}. move aliases, missing action, bare data, other actions, wrong/missing to/state are rejected."""
    if not isinstance(obj, dict):
        raise Reject('not_object')
    if 'move' in obj:
        raise Reject('non_reply_move:alias_not_supported:' + str(obj['move'])[:40])
    if 'action' in obj:
        if obj['action'] != 'reply':
            raise Reject('action_not_reply:' + str(obj['action'])[:40])
        if set(obj) - {'thought', 'action', 'args'} or not isinstance(obj.get('args'), dict):
            raise Reject('reply_frame_malformed')
        a = obj['args']
    elif set(obj) & {'thought', 'args', 'tool', 'name', 'tool_calls', 'function'}:
        raise Reject('missing_move')
    elif {'to', 'data', 'state'} <= set(obj):
        a = obj
    else:
        raise Reject('missing_move:bare_result_not_reply')
    if set(a) - {'to', 'text', 'data', 'state'} or not {'to', 'data', 'state'} <= set(a):
        raise Reject('reply_frame_malformed')
    if a['state'] != 'completed':
        raise Reject('reply_not_completed')
    if not (isinstance(a['to'], str) and isinstance(nonce, str) and hmac.compare_digest(a['to'], nonce)):
        raise Reject('reply_to_mismatch')
    data = a['data']
    if not isinstance(data, dict) or set(data) != RESULT_KEYS:
        raise Reject('result_keys_invalid')
    return data


def validate(data, facts, costs):
    if not (isinstance(data['nonce'], str) and hmac.compare_digest(data['nonce'], facts['nonce'])):
        raise Reject('nonce_mismatch')
    if not (isinstance(data['input_digest'], str) and hmac.compare_digest(data['input_digest'], facts['input_digest'])):
        raise Reject('input_digest_mismatch')
    rows = data['prices']
    if not isinstance(rows, list):
        raise Reject('prices_not_list')
    units = {u['unit']: u for u in facts['units']}
    cost = {c['unit']: c for c in costs}
    ids = {s['id'] for s in facts['buyer_sources']}
    seen, out = set(), []
    for r in rows:
        if not isinstance(r, dict) or set(r) != ROW_KEYS:
            raise Reject('row_keys_invalid')
        u = units.get(r['unit'])
        if u is None:
            raise Reject('unknown_unit')
        if r['unit'] in seen:
            raise Reject('duplicate_unit')
        seen.add(r['unit'])
        if r['sku'] != u['sku']:
            raise Reject('sku_mismatch')
        p, q = r['price_credits'], r['qty']
        if type(p) is not int or p <= 0:
            raise Reject('price_not_positive_int')
        if type(q) is not int or q <= 0 or q > (u['qty'] if type(u['qty']) is int else 1):
            raise Reject('qty_invalid')
        b = r['basis_source_ids']
        if not isinstance(b, list) or any(type(i) is not int or i not in ids for i in b):
            raise Reject('unknown_source')
        blocked = []
        if not b:
            # A read-only catalog-based suggestion is not evidence of buyer demand.
            blocked.append('blocked_no_demand_source')
        if cost[r['unit']]['status'] != 'verified':
            blocked.append('blocked_unknown_cost')        # no below/unknown-cost sale authorization, ever
        if u['cert_issued_grade'] != u['grade']:
            blocked.append('blocked_grade_differs_from_cert_issued_grade')
        blocked = blocked or ['blocked_not_production_verified']
        out.append(dict(r, status=blocked[0], blocked_reasons=blocked, **ROW_GATES))
    if seen != set(units):
        raise Reject('incomplete')
    return out


def native_shape(facts, rows):
    """Link to the native consumer read shape: adaptive_price_proposal.json prices[sku] = {price, unit, grade}
    (keys read by price_reader._proposal_prices and sale_native.price_facts). Never written to that file."""
    skus = [u['sku'] for u in facts['units']]
    if len(set(skus)) != len(skus):
        return {'published': False, 'prices': None, 'problem': 'sku_shared_by_units_not_representable',
                'shape_only_not_production_verified': True, 'native_validator_exercised': False}
    g = {u['unit']: u['grade'] for u in facts['units']}
    return {'published': False, 'shape_only_not_production_verified': True, 'native_validator_exercised': False,
            'prices': {r['sku']: {'price': r['price_credits'], 'unit': r['unit'],
                                                       'grade': g[r['unit']]} for r in rows}}


def _write_once(path, obj):
    path.parent.mkdir(parents=True, exist_ok=True)
    fd = os.open(str(path), os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    with os.fdopen(fd, 'wb') as f:
        f.write(json.dumps(obj, ensure_ascii=False, indent=1).encode('utf-8'))


def verify_sealed(path, cfg, now):
    m = json.loads(Path(path).read_bytes())
    body, mac = m.get('body'), m.get('hmac')
    if not (isinstance(body, dict) and isinstance(mac, str)
            and hmac.compare_digest(hmac.new(_key(cfg), canon(body), hashlib.sha256).hexdigest(), mac)):
        raise ValueError('seal_invalid')
    if body.get('schema') != SCHEMA or body.get('releasable') is not False:
        raise ValueError('schema')
    if now > body['ttl_expires_at']:
        raise ValueError('stale')
    if sha256(body['raw_model_reply'].encode('utf-8')) != body['raw_model_reply_sha256']:
        raise ValueError('raw_reply_changed')
    return body


def run(svc, cfg):
    if not _LOCK.acquire(blocking=False):
        return 409, {'ok': False, 'error': 'prices_in_progress'}
    try:
        key = _key(cfg)
        now = svc.clock()
        nonce = 'rp-' + secrets.token_hex(16)
        try:
            facts, costs, cap, original, snaps, private = build_facts(svc, cfg, now, nonce)
        except Refuse as e:
            return e.code, {'ok': False, 'error': e.error}
        # Preserve exact inputs before inference, including when the model fails or its reply is rejected.
        evidence = save_private_evidence(cfg, nonce, private)
        _write_once(cfg.out_dir / 'requests' / (nonce + '.json'),
                    {'nonce': nonce, 'facts': facts, 'costs': costs,
                     'source_snapshots': snaps, 'private_original_evidence': evidence,
                     'acquisition_receipt_bodies_verified': False,
                     'publication_allowed': False})
        system = svc.kit.WORLD + '\n\n' + svc.kit.FORMAT
        user = INSTRUCTIONS + FACTS_MARK + canon(facts).decode('utf-8')
        try:                                      # exactly ONE completion; its text is never dispatched
            text = svc.model.complete([{'role': 'system', 'content': system}, {'role': 'user', 'content': user}],
                                      max_tokens=MAX_TOKENS, timeout=MODEL_DEADLINE_S)
        except Exception as e:
            return 502, {'ok': False, 'error': 'model_error', 'error_class': type(e).__name__}
        raw_sha = sha256(text.encode('utf-8')) if isinstance(text, str) else None
        try:
            rows = validate(extract_result(strict_loads(text), nonce), facts, costs)
        except Reject as e:
            _write_once(cfg.out_dir / 'rejected' / (nonce + '.json'),
                        {'nonce': nonce, 'reason': str(e), 'raw_model_reply': text, 'input_digest': facts['input_digest']})
            return 422, {'ok': False, 'error': 'reply_rejected', 'reason': str(e), 'raw_reply_sha256': raw_sha}
        body = {'schema': SCHEMA, 'status': 'proposed_readonly_not_published', 'releasable': False,
                'server_nonce': nonce, 'input_digest': facts['input_digest'], 'issued_at': now,
                'ttl_expires_at': min([now + cap] + [u['expires_at'] for u in facts['units'] if u['expires_at'] is not None]),
                'ttl_cap_source': {'file': 'adaptive_price_bounds.json', 'max_policy_age_seconds': cap},
                'raw_model_reply': text, 'raw_model_reply_sha256': raw_sha, 'model_calls': 1,
                'system_sha256': sha256(system.encode('utf-8')), 'user_sha256': sha256(user.encode('utf-8')),
                'source_snapshots': snaps, 'private_original_evidence': evidence,
                'cost_resolution': 'unresolved_unknown_no_independent_verification_source',
                'native_activation': 'not_activated_shape_only_not_production_verified', 'original_cost_evidence': costs, 'original_price': original,
                'units': facts['units'], 'prices': rows, 'native_shape': native_shape(facts, rows),
                'transform_summary': ['reply parsed strictly (no duplicate keys, no prose); only completed reply '
                                      'accepted; to=nonce/nonce/input_digest/source ids/unit/sku/qty/price checked; no floor computed',
                                      'nothing dispatched, published, priced live or written to ledger/card',
                                      'unknown cost numeric null; every row blocked; publication/releasable/sale_ready false']}
        sealed = {'body': body, 'hmac': hmac.new(key, canon(body), hashlib.sha256).hexdigest()}
        path = cfg.out_dir / (nonce + '.json')
        _write_once(path, sealed)
        return 200, {'ok': True, 'status': body['status'], 'nonce': nonce, 'proposal_file': path.name,
                     'proposal_sha256': sha256(path.read_bytes()), 'units': len(rows),
                     'ttl_expires_at': body['ttl_expires_at']}
    finally:
        _LOCK.release()
