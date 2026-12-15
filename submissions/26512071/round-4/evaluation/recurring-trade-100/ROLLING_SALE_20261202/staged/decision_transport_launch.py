"""Task-local decision transport: owned local-only decision RPC on the ORIGINAL miniapp app.

Wraps miniapp.app(root, mind, toolbox, Event, name, key) BEFORE the existing scope main launch runs. The original
Starlette app (routes/state/Gate) is returned untouched inside an outer ASGI layer that answers only
/api/owned-decision/*; every other request goes to the original app unchanged. The authenticated mind.model and
toolbox ctx stay inside the server: no token or key ever leaves the process.

decide: server-fixed prepared snapshot (facts / fixed parent catalog 5629 / 185 buyer posts, written by
  batch_cli --prepare-decision into the owned dir) -> fresh server nonce -> mind.model.complete with system exactly
  kit.WORLD + '\n\n' + kit.FORMAT -> HMAC-sealed capture in the owned dir. The reply is parsed as a decision only;
  no action/tool/forge callback is ever executed. Once-only per snapshot; a timeout is never resubmitted.
execute: fails closed unless the parent execute approval (source manifest / capture / nonce / lease bound) is
  accepted; then verified capture -> same-tx nonce+record_decision -> owner_batch.run_batch through
  native_transport.NativeKit + batch_signer(actual Signer) on the same ledger.

Usage (parent only):
  python decision_transport_launch.py --template      # writes all-false route approval template
  python decision_transport_launch.py --preflight     # offline: patch/route/auth self-check, no launch
  python decision_transport_launch.py --run --route-approved <DECISION_ROUTE_APPROVAL.json> <scope PARENT_ACCEPTED.json>
"""
import hashlib
import hmac
import json
import re
import os
import secrets
import sys
import threading
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
KIT = ROOT.parents[2] / 'scripts' / 'round4'
MAIN_LAUNCH = HERE.parent / 'SCOPE_EXPANSION_1575830041672032368' / 'selftest_fix' / 'correction_v1' / 'main_launch.py'
OWNED = ROOT / '.kit' / 'owner_decision_transport'          # .kit: outside the tools' reach and outside ROOT/tools
SNAP = OWNED / 'snapshot'
CAPTURES = OWNED / 'captures'
STATES = OWNED / 'states'
EXECS = OWNED / 'executions'
HMAC_KEY = OWNED / 'hmac.key'
DB_PATH = ROOT / '.kit' / 'recurring_trade_100_v1.sqlite3'
APP_KEY = ROOT / '.kit' / 'app.key'
ROUTE_TEMPLATE = HERE / 'DECISION_ROUTE_APPROVAL_TEMPLATE.json'
EXECUTE_TEMPLATE = HERE / 'DECISION_EXECUTE_APPROVAL_TEMPLATE.json'
EXECUTE_APPROVAL = HERE / 'DECISION_EXECUTE_APPROVAL.json'      # fixed path; a request can never choose it
MANIFEST = HERE / 'DECISION_TRANSPORT_MANIFEST.json'
PREFIX = '/api/owned-decision/'
SNAP_FILES = ('facts.json', 'catalog_raw.json', 'demand_observations.json')
CAPTURE_SCHEMA = 'owned-decision-capture-v1'
SNAPSHOT_SCHEMA = 'owned-decision-snapshot-v1'
MODEL_DEADLINE_S = 170          # whole Model.complete deadline
HTTP_WAIT_S = 240               # CLI wait > model deadline
TTL_S = 600
FORWARD_HEADERS = (b'x-forwarded-for', b'x-forwarded-host', b'x-forwarded-proto', b'forwarded', b'x-real-ip', b'via',
                   b'cf-connecting-ip', b'cf-ray', b'cf-ipcountry', b'cdn-loop', b'true-client-ip')
LOCAL_CLIENTS = ('127.0.0.1', '::1')
LOCAL_HOSTNAMES = ('127.0.0.1', 'localhost', '[::1]')
MANIFEST_SOURCES = ('decision_transport_launch.py', 'batch_capture.py', 'batch_cli.py', 'native_transport.py',
                    'owner_batch.py', 'test_decision_transport.py',
                    'READONLY_PRICES_OPUS_20261201/readonly_prices.py',
                    'SALE_NATIVE_OPUS_20261201/sale_native.py',
                    'SALE_NATIVE_OPUS_20261201/native_offer_approval.py',
                    'SALE_NATIVE_OPUS_20261201/native_candidate_evidence.py',
                    'SALE_NATIVE_OPUS_20261201/native_stage_worker.py',
                    'SALE_NATIVE_OPUS_20261201/sale_service.py',
                    'SALE_NATIVE_OPUS_20261201/sale_bootstrap.py',
                    '../FORUM_FORGE_KLEENEX_20261201/forum_rpc.py',
                    '../FORUM_FORGE_KLEENEX_20261201/forum_phase.py',
                    '../FORUM_FORGE_KLEENEX_20261201/forum_forge_gate.py',
                    '../FORUM_FORGE_KLEENEX_20261201/GENERATION_BRIEF.md',
                    '../CLEARANCE_KLEENEX_20261201/clearance.py',
                    '../ROLLING_SALE_20261202/rolling_select.py',
                    '../ROLLING_SALE_20261202/promo.py')


def sha256(b):
    return hashlib.sha256(b if isinstance(b, bytes) else b.encode('utf-8')).hexdigest()


def canon(x):
    return json.dumps(x, sort_keys=True, separators=(',', ':'), ensure_ascii=False).encode('utf-8')


def source_hashes():
    out = {n: sha256((HERE / n).read_bytes()) for n in MANIFEST_SOURCES}
    out['scope/main_launch.py'] = sha256(MAIN_LAUNCH.read_bytes())
    out['scope/scope_launch_candidate.py'] = sha256((MAIN_LAUNCH.parents[2] / 'scope_launch_candidate.py').read_bytes())
    for n in ('agent_kit.py', 'miniapp.py', 'maroo.py', 'market_kit.py'):
        out['sdk/' + n] = sha256((KIT / n).read_bytes())
    for n in ('price_reader.py', 'price_snapshot.py', 'price_snapshot_child.py', 'frozen/adaptive_price_refresh@4.logic.py'):
        out['root/' + n] = sha256((HERE.parents[2] / n).read_bytes())
    return out


def source_manifest_sha():
    return sha256(canon(source_hashes()))


def _write_once(path, obj):
    """Exclusive create: a second writer for the same state fails instead of overwriting."""
    path.parent.mkdir(parents=True, exist_ok=True)
    fd = os.open(str(path), os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    with os.fdopen(fd, 'wb') as f:
        f.write(canon(obj))
        f.flush()
        os.fsync(f.fileno())


def _replace(path, obj):
    tmp = path.with_suffix('.tmp')
    tmp.write_bytes(canon(obj))
    os.replace(tmp, path)


def server_key():
    """Local-only HMAC key persisted in the owned dir; never printed, never returned."""
    OWNED.mkdir(parents=True, exist_ok=True)
    if not HMAC_KEY.exists():
        try:
            fd = os.open(str(HMAC_KEY), os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
            with os.fdopen(fd, 'wb') as f:
                f.write(secrets.token_bytes(32))
        except FileExistsError:
            pass
    k = HMAC_KEY.read_bytes()
    if len(k) != 32:
        raise RuntimeError('hmac_key_malformed')
    return k


def seal(body, key):
    return hmac.new(key, canon(body), hashlib.sha256).hexdigest()


# ---- server-fixed snapshot

def load_snapshot(key):
    """Read the prepared snapshot ONLY from the owned dir and verify its sealed manifest against the file bytes."""
    m = json.loads((SNAP / 'manifest.json').read_bytes())
    body, mac = m.get('body'), m.get('hmac')
    if not isinstance(body, dict) or not isinstance(mac, str) or not hmac.compare_digest(seal(body, key), mac):
        raise ValueError('snapshot_seal_invalid')
    if body.get('schema') != SNAPSHOT_SCHEMA:
        raise ValueError('snapshot_schema')
    if body.get('source_manifest_sha256') != source_manifest_sha():
        raise ValueError('snapshot_source_manifest_changed')
    raw = {n: (SNAP / n).read_bytes() for n in SNAP_FILES}
    for n in SNAP_FILES:
        if sha256(raw[n]) != body['files'].get(n):
            raise ValueError('snapshot_file_changed:' + n)
    return body, raw


MAX_QUERIES = 12
MAX_CANDIDATES_PER_QUERY = 25      # more matches => query rejected as too broad (never truncated into a fake pick)
# ROLLING_SALE r7 (owner chat 2026-12-02 "비식품만 사"): owner buys only non-perishable catalog kind 'goods'.
OWNER_BUY_KINDS = frozenset({'goods'})
# ROLLING_SALE r20 (owner chat 2026-12-03 "유통기한 30일 이상 식품도 사게 해줘"): plus food with shelf >= 30 days.
OWNER_FOOD_MIN_SHELF_HOURS = 720
# r47 (owner chat 2026-12-09 "생필품 매입(B)"): market sell-through summary post (negative id) is owner-approved demand evidence
MARKET_SELLTHROUGH_NOTE = ('OWNER DEMAND AMENDMENT (owner chat "생필품 매입(B)"): a post with a NEGATIVE id is NOT a customer '
                           'post. It is the owner\'s market sell-through summary, counted by code from the public market '
                           'ledger: items other shops actually sold most in the last 24 h, with their median sale price and '
                           'median wholesale unit cost (only items we may buy are listed). It IS owner-approved demand '
                           'evidence (demand_kind market_sellthrough), so you may search for its items as well.\n')
MARKET_SELLTHROUGH_STAGE2 = ('\n\nOWNER DEMAND AMENDMENT: demand_kind is "market_sellthrough" exactly when demand_source_id is '
                             'the negative-id market sell-through summary, and "customer_request" for a real buyer post. The '
                             'median sale price in the summary is what customers actually paid other shops. Our shop sells '
                             'far slower than those shops, and stock pays storage every hour, so size the quantity for our '
                             'own sales, not theirs.')


def owner_buyable(catalog):
    """Owner policy filter (not a pick): catalog rows the owner allows the Market AI to choose from."""
    def ok(c):
        if c.get('kind') in OWNER_BUY_KINDS:
            return True
        h = c.get('shelf_hours')
        return (c.get('kind') == 'food' and isinstance(h, (int, float)) and not isinstance(h, bool)
                and h >= OWNER_FOOD_MIN_SHELF_HOURS)
    return [c for c in catalog if isinstance(c, dict) and ok(c)]


def _system(kit):
    return kit.WORLD + '\n\n' + kit.FORMAT


class FrameError(ValueError):
    pass


def _no_dup(pairs):
    keys = [k for k, _ in pairs]
    if len(keys) != len(set(keys)):
        raise FrameError('duplicate_key')
    return dict(pairs)


def _no_const(c):
    raise FrameError('nonfinite')


_DEC = json.JSONDecoder(object_pairs_hook=_no_dup, parse_constant=_no_const)
_WS = ' \t\r\n'


def _ws(text, i):
    while i < len(text) and text[i] in _WS:
        i += 1
    return i


def _scan_object(text, i):
    """Lexical top-level field scan of the object starting at text[i] == '{'. Each key/value is a COMPLETE
    subdocument decoded by raw_decode (duplicate keys rejected at every nesting). Returns (fields, end, closed);
    the scan stops at the first position that is not a complete field (closed=False). Never appends/repairs."""
    fields, i, closed, pending = [], _ws(text, i + 1), False, False
    if i < len(text) and text[i] == '}':
        return fields, i + 1, True
    while True:
        if i >= len(text) or text[i] != '"':
            break
        try:
            key, j = _DEC.raw_decode(text, i)
        except FrameError:
            raise
        except ValueError:
            break
        j = _ws(text, j)
        if j >= len(text) or text[j] != ':':
            break
        vs = _ws(text, j + 1)
        try:
            val, ve = _DEC.raw_decode(text, vs)
        except FrameError:
            raise
        except ValueError:
            break
        if any(k == key for k, *_ in fields):
            raise FrameError('duplicate_key')
        fields.append((key, val, vs, ve))
        pending = False
        i = _ws(text, ve)
        if i < len(text) and text[i] == ',':
            i, pending = _ws(text, i + 1), True
            continue
        if i < len(text) and text[i] == '}':
            closed, i = True, i + 1
        break
    if pending:                                  # comma not followed by a COMPLETE field: never ignored as noise
        raise FrameError('dangling_field')
    return fields, i, closed


def _benign_suffix(rest):
    """Transport noise only: nothing that could carry another field/object/action."""
    return not any(c in rest for c in '{[:,')


def parse_frame(text, nonce):
    """Stateless strict reply-frame parser (no repair, no regex action extraction).
    kind: 'bare' (no action frame; bare decision/query JSON validated downstream), 'reply' (payload = exact
    args.data JSON substring, or the original decoded JSON-string data), 'reject' (error set)."""
    text = text if isinstance(text, str) else ''
    out = {'kind': 'reject', 'payload': None, 'error': None, 'partial_subdocument_used': False,
           'original_sha256': sha256(text), 'data_sha256': None}

    def rej(e):
        out['error'] = e
        return out
    start = _ws(text, 0)
    if start >= len(text) or text[start] != '{':         # only leading whitespace may precede the top-level object
        if '"action' in text:
            return rej('frame_prefix_not_top_level')
        out.update(kind='bare', payload=text)
        return out
    try:
        try:
            _DEC.raw_decode(text, start)                 # strict full-document pass: duplicate/nonfinite rejected
        except FrameError:
            raise
        except ValueError:
            pass
        fields, end, closed = _scan_object(text, start)
    except FrameError as e:
        return rej('frame_' + str(e))
    names = [k for k, *_ in fields]
    if 'action' not in names:
        if 'args' in names or '"action' in text:      # quoted/escaped fake action key
            return rej('frame_action_missing')
        out.update(kind='bare', payload=text)
        return out
    if not _benign_suffix(text[end:]):
        return rej('frame_suffix_structural')
    out['partial_subdocument_used'] = not closed
    f = {k: (v, vs, ve) for k, v, vs, ve in fields}
    if f['action'][0] != 'reply':
        return rej('frame_action_not_reply')
    if 'args' not in f or not isinstance(f['args'][0], dict):
        return rej('frame_args_incomplete')
    afields, aend, aclosed = _scan_object(text, f['args'][1])
    if not aclosed or aend != f['args'][2]:
        return rej('frame_args_incomplete')
    a = {k: (v, vs, ve) for k, v, vs, ve in afields}
    if 'to' not in a or a['to'][0] != nonce:
        return rej('frame_nonce_mismatch')
    if 'data' in a:
        data, ds, de = a['data']
        if isinstance(data, dict):
            payload, obj = text[ds:de], data
        elif isinstance(data, str):
            try:
                obj = _DEC.decode(data)
            except FrameError as e:
                return rej('frame_data_' + str(e))
            except ValueError:
                return rej('frame_data_string_invalid_json')
            if not isinstance(obj, dict):
                return rej('frame_data_not_object')
            payload = data
        else:
            return rej('frame_data_type')
        if out['partial_subdocument_used']:
            # Absent inner nonce (complete dict subdocument only) is left to canonicalize_reply, which binds the
            # exact request/outer to/lease/catalog/demand before propagating it. Present-but-wrong always rejects.
            if 'server_nonce' in obj or not isinstance(data, dict):
                if obj.get('server_nonce') != nonce:
                    return rej('frame_data_nonce_mismatch')
            else:
                out['inner_nonce_absent'] = True
    elif 'text' in a and isinstance(a['text'][0], str) and closed:
        payload = a['text'][0]
    else:
        return rej('frame_data_missing')
    out.update(kind='reply', payload=payload, data_sha256=sha256(payload))
    return out


def frame_provenance(fr):
    return {'original_sha256': fr['original_sha256'], 'data_sha256': fr['data_sha256'],
            'partial_subdocument_used': fr['partial_subdocument_used'], 'kind': fr['kind'], 'error': fr['error']}


def reply_payload(text, nonce):
    """Parse only. Support the system-required reply move, never invoke Mind.reply or any action callback."""
    fr = parse_frame(text, nonce)
    return fr['payload'] if fr['kind'] != 'reject' else ''


CANONICAL_SCHEMA = 'canonical-standard-reply-v1'
_ENVELOPE_KEYS = frozenset({'to', 'text', 'data', 'state'})


class CanonicalError(ValueError):
    pass


def _strict_whole(text):
    """Whole-document strict decode (duplicates/nonfinite rejected at every level); only whitespace around."""
    s = _ws(text, 0)
    obj, end = _DEC.raw_decode(text, s)
    if _ws(text, end) != len(text):
        raise CanonicalError('envelope_trailing_content')
    return obj


_PARTIAL_OUTER_KEYS = frozenset({'thought', 'action', 'args'})
_PARTIAL_ARGS_KEYS = frozenset({'to', 'text', 'data'})


def _canonicalize_partial_action(model_text, request):
    """Incomplete OUTER action frame whose args (to + COMPLETE dict data) closed exactly. Bytes are never repaired
    and no syntax is appended; only server_nonce metadata is propagated from the verified outer args.to, and only
    after exact request/lease/catalog/demand binding. A present inner nonce must equal the request nonce."""
    import owner_batch as ob
    nonce = request.get('nonce')
    if type(nonce) is not str or not nonce:
        return None, None, None
    fr = parse_frame(model_text, nonce)
    if fr['kind'] != 'reply' or not fr['partial_subdocument_used']:
        return None, None, None                      # frame rejects (no dispatch) or not a partial action frame
    fields, _, closed = _scan_object(model_text, _ws(model_text, 0))
    fm = {k: (v, a, b) for k, v, a, b in fields}
    if closed or not set(fm) <= _PARTIAL_OUTER_KEYS or fm['action'][0] != 'reply':
        return None, None, 'partial_outer_keys'
    afields, _, aclosed = _scan_object(model_text, fm['args'][1])
    am = {k: (v, a, b) for k, v, a, b in afields}
    if not aclosed or not set(am) <= _PARTIAL_ARGS_KEYS:
        return None, None, 'partial_args_keys'
    if type(am.get('to', (None,))[0]) is not str or am['to'][0] != nonce:
        return None, None, 'envelope_to_mismatch'
    if 'text' in am and not isinstance(am['text'][0], str):
        return None, None, 'envelope_text_type'
    if 'data' in am and isinstance(am['data'][0], str):
        # Preserve the existing complete JSON-string path with its mandatory inner nonce.
        # Missing-nonce propagation is deliberately confined to complete dict data.
        return None, None, None
    if 'data' not in am or not isinstance(am['data'][0], dict):
        return None, None, 'partial_data_not_complete_object'
    data, ds, de = am['data']
    extracted = model_text[ds:de]
    try:
        if _strict_whole(extracted) != data:         # the exact subdocument bytes decode alone to the same object
            return None, None, 'partial_data_bytes_mismatch'
    except (CanonicalError, ValueError):
        return None, None, 'partial_data_bytes_mismatch'
    for k in ('lease_id', 'catalog_snapshot_sha256', 'demand_source_sha256'):
        if type(data.get(k)) is not str or type(request.get(k)) is not str or data[k] != request[k]:
            return None, None, 'inner_binding_mismatch:' + k
    keys = set(data)
    if keys == ob.DECISION_KEYS:
        if data['server_nonce'] != nonce:
            return None, None, 'inner_nonce_mismatch'
        origin, out = 'inner_server_nonce', dict(data)
    elif keys == ob.DECISION_KEYS - {'server_nonce'}:
        origin, out = 'verified_partial_reply_to', dict(data, server_nonce=am['to'][0])
    else:
        return None, None, 'inner_decision_keys'
    canonical = canon(out).decode('utf-8')
    transform = {'schema': CANONICAL_SCHEMA, 'kind': 'partial_action_reply', 'data_encoding': 'dict',
                 'nonce_origin': origin, 'outer_closed': False, 'raw_sha256': sha256(model_text),
                 'extracted_sha256': sha256(extracted),
                 'canonical_sha256': sha256(canonical),
                 'business_sha256': sha256(canon({k: v for k, v in out.items() if k != 'server_nonce'})),
                 'request_binding_sha256': sha256(canon({k: request.get(k) for k in (
                     'nonce', 'lease_id', 'catalog_snapshot_sha256', 'demand_source_sha256')}))}
    return canonical, transform, None


def canonicalize_reply(model_text, request):
    """Standard Market completed reply result {to, text?, data, state:'completed'} -> canonical owner_batch decision.
    request: the server-issued request binding (never caller JSON). Returns (canonical_text, transform, error);
    (None, None, None) when the text is not a standard completed envelope (action frame / bare decision path).
    Never repairs business fields; only server_nonce metadata is propagated from a verified outer 'to'."""
    import owner_batch as ob
    if not isinstance(model_text, str) or not isinstance(request, dict):
        return None, None, None
    nonce = request.get('nonce')
    try:
        env = _strict_whole(model_text)
    except FrameError as e:
        return None, None, 'envelope_' + str(e)
    except (CanonicalError, ValueError):
        return _canonicalize_partial_action(model_text, request)   # else legacy bare/action handling
    kind = 'standard_completed_reply'
    fr = parse_frame(model_text, nonce)
    if isinstance(env, dict) and 'action' in env:
        if fr['kind'] != 'reply' or env.get('action') != 'reply':
            return None, None, None  # legacy parser rejects invalid action without dispatch
        env = env.get('args')
        kind = 'action_reply'
        if not isinstance(env, dict):
            return None, None, 'envelope_args_type'
    elif not isinstance(env, dict) or not ({'to', 'state'} & set(env)) or 'schema' in env:
        if isinstance(env, dict) and env.get('schema') == ob.DECISION_SCHEMA:
            if env.get('server_nonce') != nonce or not isinstance(nonce, str):
                return None, None, 'inner_nonce_mismatch'
            for k in ('lease_id', 'catalog_snapshot_sha256', 'demand_source_sha256'):
                if type(env.get(k)) is not str or env[k] != request.get(k):
                    return None, None, 'inner_binding_mismatch:' + k
        return None, None, None
    if not set(env) <= _ENVELOPE_KEYS:
        return None, None, 'envelope_unknown_keys'
    if kind == 'standard_completed_reply' and env.get('state') != 'completed':
        return None, None, 'envelope_not_completed'
    if 'to' not in env:
        return None, None, 'envelope_to_missing'
    if type(env['to']) is not str or type(nonce) is not str or env['to'] != nonce:
        return None, None, 'envelope_to_mismatch'
    if 'text' in env and not isinstance(env['text'], str):
        return None, None, 'envelope_text_type'
    if 'data' not in env:
        return None, None, 'envelope_data_missing'
    data = env['data']
    if isinstance(data, str):
        enc = 'json_string'
        try:
            data = _DEC.decode(data)
        except FrameError as e:
            return None, None, 'envelope_data_' + str(e)
        except ValueError:
            return None, None, 'envelope_data_string_invalid_json'
    elif isinstance(data, dict):
        enc = 'dict'
    else:
        return None, None, 'envelope_data_type'
    if not isinstance(data, dict):
        return None, None, 'envelope_data_not_object'
    for k in ('lease_id', 'catalog_snapshot_sha256', 'demand_source_sha256'):
        if type(data.get(k)) is not str or data[k] != request.get(k):
            return None, None, 'inner_binding_mismatch:' + k
    keys = set(data)
    if keys == ob.DECISION_KEYS:
        if data['server_nonce'] != nonce:
            return None, None, 'inner_nonce_mismatch'
        origin = 'inner_server_nonce'
        out = dict(data)
    elif keys == ob.DECISION_KEYS - {'server_nonce'}:
        for k in ('lease_id', 'catalog_snapshot_sha256', 'demand_source_sha256'):
            if type(data[k]) is not str or data[k] != request.get(k):
                return None, None, 'inner_binding_mismatch:' + k
        origin = 'verified_reply_to'
        out = dict(data, server_nonce=env['to'])
    else:
        return None, None, 'inner_decision_keys'
    # Hash the original extracted data bytes, not a reserialization or the whole envelope.
    fields, _, _ = _scan_object(model_text, _ws(model_text, 0))
    field_map = {k: (v, a, b) for k, v, a, b in fields}
    if kind == 'action_reply':
        fields, _, _ = _scan_object(model_text, field_map['args'][1])
        field_map = {k: (v, a, b) for k, v, a, b in fields}
    dv, ds, de = field_map['data']
    extracted = dv if isinstance(dv, str) else model_text[ds:de]
    canonical = canon(out).decode('utf-8')
    transform = {'schema': CANONICAL_SCHEMA, 'kind': kind, 'data_encoding': enc,
                 'nonce_origin': origin, 'raw_sha256': sha256(model_text),
                 'extracted_sha256': sha256(extracted),
                 'canonical_sha256': sha256(canonical),
                 'business_sha256': sha256(canon({k: v for k, v in out.items() if k != 'server_nonce'})),
                 'request_binding_sha256': sha256(canon({k: request.get(k) for k in (
                     'nonce', 'lease_id', 'catalog_snapshot_sha256', 'demand_source_sha256')}))}
    return canonical, transform, None


def snapshot_rows(raw):
    """Fixed parent files: catalog list (5629) and ALL role=buyer posts (185). No keyword demand selection."""
    src, posts = json.loads(raw['catalog_raw.json']), json.loads(raw['demand_observations.json'])
    return src['catalog'], [p for p in posts['posts'] if p.get('role') == 'buyer']


def known_ready(facts_text, catalog):
    """Exact catalog join of the SAME snapshot facts.known_ready_skus -> [{sku,name,kind}] (evidence, not policy)."""
    try:
        skus = json.loads(facts_text).get('known_ready_skus') or []
    except (ValueError, AttributeError):
        return []
    by = {c.get('sku'): c for c in catalog}
    return [{'sku': s, 'name': by[s].get('name'), 'kind': by[s].get('kind')} for s in skus if s in by]


def build_query_messages(kit, snap, posts, nonce, facts=None, ready=None):
    """Stage 1: raw buyer text -> model-chosen literal catalog search queries (no catalog in prompt)."""
    reply = {'stage': 'search_queries', 'server_nonce': nonce,
             'queries': [{'post_id': '<buyer post id>', 'terms': ['<literal substring of a product name>']}]}
    ctx = ''
    if facts is not None:
        ctx = ('\n\nFACTS (same snapshot):\n' + facts
               + '\n\nKNOWN READY SKUS (evidence only, NOT a policy restriction and NOT demand):\n'
               + json.dumps(ready or [], ensure_ascii=False))
    user = ('OWNER DECISION STAGE 1/2 (owner server; no tool use; nothing is executed from this reply).\n'
            'Goal: find several purchases we can make immediately for real current buyer demand. Search across ALL '
            '%d buyer posts below, not only the first ones. Terms are literal substrings, so if a word may not '
            'appear in product names, choose other literal terms yourself.\n' % len(posts)
            + 'OWNER POLICY: we buy non-perishable goods (catalog kind "goods": household, cleaning, kitchen, '
            'electric, bedding etc.) AND long-shelf food only (catalog shelf life 30 days or more, e.g. rice, tea, '
            'coffee, bottled water, snacks, dried/packaged food). Fresh or short-shelf food never appears in the catalog '
            'search, so do not search for fresh produce, fish, tofu or other short-shelf food.\n'
            + MARKET_SELLTHROUGH_NOTE + 'Read the raw buyer posts. Completed purchases/reviews are NOT new demand; unmet need elsewhere is not a '
            'refusal of our conditions. For posts showing current unmet demand, give literal search terms; every term '
            'of a query must appear in the product name. At most %d queries; a query matching more than %d catalog '
            'products is rejected as too broad, so be specific. Use the system reply move with args.to equal to '
            'server_nonce and args.data equal to the JSON below. No action callback will be dispatched.\n' % (
                MAX_QUERIES, MAX_CANDIDATES_PER_QUERY)
            + json.dumps(reply, ensure_ascii=False)
            + '\n\nBUYER POSTS (%d, sha256 %s):\n' % (len(posts), snap['demand_source_sha256'])
            + json.dumps([{'id': p['id'], 'ts': p.get('ts'), 'text': p.get('text')} for p in posts], ensure_ascii=False)
            + ctx)
    return [{'role': 'system', 'content': _system(kit)}, {'role': 'user', 'content': user}]


def parse_queries(text, nonce):
    fr = parse_frame(text, nonce)
    if fr['kind'] == 'reject':
        return None, fr['error']
    text = fr['payload']
    try:
        d = json.loads(text[text.index('{'):text.rindex('}') + 1])
    except (ValueError, AttributeError):
        return None, 'queries_unparseable'
    if not isinstance(d, dict) or d.get('server_nonce') != nonce or not isinstance(d.get('queries'), list):
        return None, 'queries_shape_or_nonce'
    if len(d['queries']) > MAX_QUERIES:
        return None, 'too_many_queries'
    qs = []
    for q in d['queries']:
        t = q.get('terms') if isinstance(q, dict) else None
        if not isinstance(t, list) or not t or not all(isinstance(x, str) and x.strip() for x in t):
            return None, 'query_terms_malformed'
        qs.append({'post_id': str(q.get('post_id')), 'terms': [x.strip() for x in t]})
    return qs, None


def search_catalog(catalog, queries):
    """Literal AND-substring search on name. Overflow => query rejected (more specific query required)."""
    out, rejected = [], []
    for q in queries:
        hits = [c for c in catalog if all(t in (c.get('name') or '') for t in q['terms'])]
        if len(hits) > MAX_CANDIDATES_PER_QUERY:
            rejected.append(dict(q, error='too_broad_more_specific_query_required', matches=len(hits)))
        elif not hits:
            rejected.append(dict(q, error='no_match', matches=0))
        else:
            out.append(dict(q, candidates=hits))
    return out, rejected


def decision_skeleton(snap, nonce):
    """Exactly owner_batch.DECISION_KEYS (derived, asserted)."""
    import owner_batch as ob
    d = {'schema': ob.DECISION_SCHEMA, 'lease_id': snap['lease_id'], 'server_nonce': nonce,
         'catalog_snapshot_sha256': snap['catalog_snapshot_sha256'],
         'demand_source_sha256': snap['demand_source_sha256'],
         'demand_source_id': '<buyer post id>', 'demand_kind': '<' + ' | '.join(sorted(ob.DEMAND_KINDS_OK)) + '>',
         'sku': '<sku from CANDIDATES only>', 'customer_explicit_qty': '<int or null>',
         'customer_conditions': {'grade': None, 'max_credits': None, 'min_life_s': None},
         'proposed_purchase_qty': '<int >= 1>', 'proposed_purchase_qty_label': ob.QTY_LABEL,
         'resale_credits': '<int >= 1>', 'rationale': '<short>'}
    if set(d) != ob.DECISION_KEYS:
        raise RuntimeError('decision_keys_drift')
    return d


def build_messages(kit, snap, posts, nonce, found, facts):
    """Stage 2: model chooses exact SKU/qty/resale ONLY among code-searched candidates."""
    ids = {q['post_id'] for q in found}
    user = ('OWNER DECISION STAGE 2/2 (owner server; no tool use; nothing is executed from this reply).\n'
            'Choose at most one exact SKU from CANDIDATES for one buyer post with current unmet demand. Use the system '
            'reply move with args.to equal to server_nonce and args.data equal to this JSON, replacing <...> and keeping '
            'fixed values. If none is justified, put the explanation in args.text and omit args.data. No callback runs.\n'
            + json.dumps(decision_skeleton(snap, nonce), ensure_ascii=False)
            + '\n\nOWNER LOT POLICY: each payment costs ~851 credits of gas. proposed_purchase_qty units are bought in '
            'lots of up to 5 units per payment, so gas per unit is ~851 / lot size. You may stock several units of an '
            'item with real, repeated demand; every unit must still clear its own share of cost and fees.'
            + MARKET_SELLTHROUGH_STAGE2
            + '\n\nFACTS:\n' + facts
            + '\n\nBUYER POSTS:\n' + json.dumps([{'id': p['id'], 'text': p.get('text')} for p in posts
                                                 if str(p['id']) in ids], ensure_ascii=False)
            + '\n\nCANDIDATES (literal catalog search, sha256 ' + snap['catalog_snapshot_sha256'] + '):\n'
            + json.dumps(found, ensure_ascii=False))
    return [{'role': 'system', 'content': _system(kit)}, {'role': 'user', 'content': user}]


class DecisionService:
    """In-server state. model: the authenticated mind.model; ctx: toolbox ctx (tokens/signer) - never exported."""

    def __init__(self, kit, model, ctx, clock=time.time):
        self.kit, self.model, self.ctx, self.clock = kit, model, ctx, clock
        self.root = ROOT
        self.lock = threading.Lock()

    def decide(self):
        if not self.lock.acquire(blocking=False):
            return 409, {'ok': False, 'error': 'decision_in_progress'}
        try:
            key = server_key()
            try:
                snap, raw = load_snapshot(key)
            except (OSError, ValueError, KeyError) as e:
                return 409, {'ok': False, 'error': 'snapshot_unavailable', 'detail': type(e).__name__ + ':' + str(e)[:80]}
            snap_sha = sha256(canon(snap))
            now = self.clock()
            nonce = 'od-' + secrets.token_hex(16)
            catalog, posts = snapshot_rows(raw)
            facts_text = raw['facts.json'].decode('utf-8')
            ready = known_ready(facts_text, catalog)
            m1 = build_query_messages(self.kit, snap, posts, nonce, facts_text, ready)
            req = {'nonce': nonce, 'lease_id': snap['lease_id'], 'snapshot_sha256': snap_sha,
                   'catalog_snapshot_sha256': snap['catalog_snapshot_sha256'],
                   'demand_source_sha256': snap['demand_source_sha256'], 'demand_source_count': len(posts),
                   'facts_sha256': snap['files']['facts.json'], 'stage1_messages_sha256': sha256(canon(m1)),
                   'system_sha256': sha256(m1[0]['content']), 'issued_at': now, 'ttl_s': TTL_S,
                   'source_manifest_sha256': source_manifest_sha()}
            state = STATES / (snap_sha + '.json')
            try:                                     # once-only per snapshot, persisted BEFORE the model call
                _write_once(state, dict(req, status='calling'))
            except FileExistsError:
                return 409, {'ok': False, 'error': 'snapshot_already_used_prepare_again'}
            deadline = time.monotonic() + MODEL_DEADLINE_S        # ONE deadline for the whole 2-stage workflow
            trail = {}
            try:
                t1 = self.model.complete(m1, timeout=max(1, deadline - time.monotonic()))
                t1 = t1 if isinstance(t1, str) else ''
                queries, qerr = parse_queries(t1, nonce)
                valid_ids = {str(p['id']) for p in posts}
                if queries and any(q['post_id'] not in valid_ids for q in queries):
                    queries, qerr = [], 'query_post_not_in_fixed_source'
                found, rejected = search_catalog(owner_buyable(catalog), queries or [])
                trail.update(stage1_text=t1, stage1_sha256=sha256(t1),
                             stage1_frame=frame_provenance(parse_frame(t1, nonce)), queries=queries, query_error=qerr,
                             rejected_queries=rejected, candidates_sha256=sha256(canon(found)),
                             candidate_skus=sorted({c['sku'] for q in found for c in q['candidates']}),
                             candidate_pairs=sorted({(q['post_id'], c['sku']) for q in found for c in q['candidates']}))
                text = ''
                if found:
                    if time.monotonic() >= deadline:
                        raise TimeoutError('workflow_deadline')
                    m2 = build_messages(self.kit, snap, posts, nonce, found, raw['facts.json'].decode('utf-8'))
                    trail['stage2_messages_sha256'] = sha256(canon(m2))
                    text = self.model.complete(m2, timeout=max(1, deadline - time.monotonic()))
            except TimeoutError:
                _replace(state, dict(req, status='timeout_no_resubmission', ended=self.clock()))
                return 504, {'ok': False, 'error': 'model_timeout_no_resubmission', 'nonce': nonce}
            except Exception as e:
                _replace(state, dict(req, status='model_error', error=type(e).__name__, ended=self.clock()))
                return 502, {'ok': False, 'error': 'model_error', 'error_class': type(e).__name__, 'nonce': nonce}
            if not isinstance(text, str):
                text = ''
            model_text = text
            fr2 = parse_frame(model_text, nonce)
            text = fr2['payload'] if fr2['kind'] != 'reject' else ''
            trail['stage2_frame'] = frame_provenance(fr2)
            trail['stage1_known_ready'] = ready
            ctext, ctrans, cerr = canonicalize_reply(model_text, req)
            trail['stage2_canonical'] = {'transform': ctrans, 'error': cerr}
            body = {'schema': CAPTURE_SCHEMA, 'request': req, 'trail': trail, 'response_text': text,
                    'model_response_text': model_text, 'model_response_sha256': sha256(model_text),
                    'response_sha256': sha256(text), 'captured_at': self.clock(),
                    'canonical_response_text': ctext, 'canonical_transform': ctrans, 'canonical_error': cerr}
            if ctrans is not None and ctrans.get('kind') == 'partial_action_reply':
                # Original model bytes, extracted data, canonical metadata projection and transform are
                # distinct authenticated components. Aggregate body HMAC additionally binds their relationship.
                body['component_provenance'] = {
                    name: {'sha256': sha256(value), 'hmac': hmac.new(key, value, hashlib.sha256).hexdigest()}
                    for name, value in (('raw', model_text.encode('utf-8')), ('extracted', text.encode('utf-8')),
                                        ('canonical', ctext.encode('utf-8')), ('transform', canon(ctrans)))}
            cap = {'body': body, 'hmac': seal(body, key)}
            _write_once(CAPTURES / (nonce + '.json'), cap)
            _replace(state, dict(req, status='captured', response_sha256=body['response_sha256']))
            problem = cerr or parse_problem(ctext if ctext is not None else text)
            if problem is None:
                # Also bind legacy bare/partial-action decisions before advertising availability.
                parsed_text = ctext if ctext is not None else text
                d = json.loads(parsed_text[parsed_text.index('{'):parsed_text.rindex('}') + 1])
                if (d.get('server_nonce'), d.get('lease_id'), d.get('catalog_snapshot_sha256'),
                        d.get('demand_source_sha256')) != (nonce, req['lease_id'],
                        req['catalog_snapshot_sha256'], req['demand_source_sha256']):
                    problem = 'decision_binding_mismatch'
            qerr = trail.get('query_error')
            available = bool(qerr is None and trail.get('candidate_skus') and fr2['kind'] != 'reject'
                             and problem is None)
            return 200, {'ok': True, 'nonce': nonce, 'capture_sha256': sha256(canon(cap)),
                         'decision_available': available, 'query_error': qerr,
                         'stage2_frame_error': fr2['error'],
                         'response_sha256': body['response_sha256'], 'snapshot_sha256': snap_sha,
                         'queries': len(trail.get('queries') or []),
                         'rejected_queries': len(trail['rejected_queries']), 'candidates': len(trail['candidate_skus']),
                         'decision_parse_problem': problem}
        finally:
            self.lock.release()

    def execute(self, nonce):
        """Fail closed unless the parent execute approval binds this exact source/capture/nonce/lease."""
        import batch_capture as bc
        if not isinstance(nonce, str) or not nonce.startswith('od-') or not nonce[3:].isalnum():
            return 400, {'ok': False, 'executed': False, 'error': 'nonce_malformed'}
        key = server_key()
        try:
            cap = bc.verify_sealed_capture(CAPTURES / (nonce + '.json'), key, now=self.clock(), snapshot_dir=SNAP)
        except bc.CaptureRejected as e:
            return 403, {'ok': False, 'executed': False, 'error': 'capture_rejected', 'reasons': e.reasons}
        appr = bc.execute_approval_problems(EXECUTE_APPROVAL, cap, source_manifest_sha())
        if appr:
            return 403, {'ok': False, 'executed': False, 'error': 'parent_execute_approval_missing', 'reasons': appr}
        if not self.lock.acquire(blocking=False):
            return 409, {'ok': False, 'executed': False, 'error': 'busy'}
        try:
            try:
                _write_once(EXECS / (nonce + '.json'), {'nonce': nonce, 'status': 'started', 'at': self.clock()})
            except FileExistsError:
                return 409, {'ok': False, 'executed': False, 'error': 'execution_already_started_no_replay'}
            try:
                receipts = run_approved(nonce, self.ctx, self.clock)
            except Exception as e:
                _replace(EXECS / (nonce + '.json'), {'nonce': nonce, 'status': 'halted', 'error': type(e).__name__,
                                                     'detail': str(e)[:200], 'at': self.clock()})
                return 500, {'ok': False, 'executed': 'halted_see_ledger', 'error': type(e).__name__,
                             'detail': str(e)[:200]}
            _replace(EXECS / (nonce + '.json'), {'nonce': nonce, 'status': 'done', 'receipts': receipts,
                                                 'at': self.clock()})
            return 200, {'ok': True, 'executed': True, 'receipts': receipts}
        finally:
            self.lock.release()

    def status(self):
        st = {'owned_dir': str(OWNED), 'snapshot_present': (SNAP / 'manifest.json').exists(),
              'captures': sorted(p.stem for p in CAPTURES.glob('*.json')) if CAPTURES.exists() else [],
              'states': {p.stem: json.loads(p.read_bytes()).get('status') for p in STATES.glob('*.json')}
              if STATES.exists() else {}, 'source_manifest_sha256': source_manifest_sha(),
              'model_present': self.model is not None, 'execute_approval_present': EXECUTE_APPROVAL.exists()}
        return 200, st

    def inventory(self):
        """Fixed read-only GET /api/inventory as 'shop' through the official SDK Market.call with the actor ctx tokens
        (same dict, by reference: never copied, returned or logged). One call; no join, quote, sign or JWT."""
        try:
            mk = getattr(self.kit, 'mk', None)
            if mk is None or Path(mk.__file__).resolve() != (KIT / 'market_kit.py').resolve():
                return 503, {'ok': False, 'error': 'sdk_market_not_official'}
            ctx = self.ctx
            if not isinstance(ctx, dict) or not isinstance(ctx.get('market'), str) or                     not isinstance(ctx.get('tokens'), dict) or not ctx['tokens'].get('shop'):
                return 503, {'ok': False, 'error': 'actor_ctx_unavailable'}
            m = mk.Market(ctx['market'])
            m.token = ctx['tokens']
            try:
                r = m.call('GET', '/api/inventory', 'shop')
            finally:
                m.c.close()
            if r.status_code != 200:
                return 502, {'ok': False, 'error': 'market_status', 'status': r.status_code}
            return 200, public_inventory(r.json())
        except Exception as e:                                  # class only: a message may carry secrets
            return 502, {'ok': False, 'error': 'inventory_failed', 'error_class': type(e).__name__}

    def native_offer(self, prepare_only=False):
        """Fixed native offer selection (SALE_NATIVE_OPUS_20261201/native_offer_approval.py): candidate from the
        fixed Parent-private pointer only; ONE model.complete selects native P or HOLD; sealed, never dispatched."""
        import importlib.util
        path = HERE / 'SALE_NATIVE_OPUS_20261201' / 'native_offer_approval.py'
        if str(path.parent) not in sys.path:
            sys.path.insert(0, str(path.parent))  # fixed owned helper location, never caller-selected
        no = sys.modules.get('native_offer_approval')
        if no is None or Path(no.__file__).resolve() != path:
            spec = importlib.util.spec_from_file_location('native_offer_approval', path)
            no = importlib.util.module_from_spec(spec)
            spec.loader.exec_module(no)
            sys.modules['native_offer_approval'] = no
        return (no.prepare if prepare_only else no.run)(self, no.default_config())

    def native_offer_prepare(self):
        return self.native_offer(prepare_only=True)

    def clearance(self):
        """User-approved owner clearance price selection (2026-12-01): fixed CLEARANCE_KLEENEX_20261201/clearance.py."""
        import importlib.util
        path = HERE.parent / 'CLEARANCE_KLEENEX_20261201' / 'clearance.py'
        cm = sys.modules.get('clearance')
        if cm is None or Path(cm.__file__).resolve() != path.resolve():
            spec = importlib.util.spec_from_file_location('clearance', path)
            cm = importlib.util.module_from_spec(spec)
            spec.loader.exec_module(cm)
            sys.modules['clearance'] = cm
        return cm.select(self)

    def stock(self, sku):
        """User-approved stock price selection (2026-12-02): fixed ROLLING_SALE_20261202/rolling_select.py, body {sku}."""
        import importlib.util
        path = HERE.parent / 'ROLLING_SALE_20261202' / 'rolling_select.py'
        rm = sys.modules.get('rolling_select')
        if rm is None or Path(rm.__file__).resolve() != path.resolve():
            spec = importlib.util.spec_from_file_location('rolling_select', path)
            rm = importlib.util.module_from_spec(spec)
            spec.loader.exec_module(rm)
            sys.modules['rolling_select'] = rm
        return rm.select_stock(self, sku)

    def promo(self, body):
        """User-approved promotion (2026-12-02): fixed ROLLING_SALE_20261202/promo.py; text only from the open sale phase."""
        import importlib.util
        path = HERE.parent / 'ROLLING_SALE_20261202' / 'promo.py'
        pm = sys.modules.get('rolling_promo')
        if pm is None or Path(pm.__file__).resolve() != path.resolve():
            spec = importlib.util.spec_from_file_location('rolling_promo', path)
            pm = importlib.util.module_from_spec(spec)
            spec.loader.exec_module(pm)
            sys.modules['rolling_promo'] = pm
        return pm.post(self, body)

    def forum(self, op):
        """User-approved forum tool (2026-12-01): fixed FORUM_FORGE_KLEENEX_20261201/forum_rpc.py, op forge|announce."""
        import importlib.util
        path = HERE.parent / 'FORUM_FORGE_KLEENEX_20261201' / 'forum_rpc.py'
        fr = sys.modules.get('forum_rpc')
        if fr is None or Path(fr.__file__).resolve() != path.resolve():
            spec = importlib.util.spec_from_file_location('forum_rpc', path)
            fr = importlib.util.module_from_spec(spec)
            spec.loader.exec_module(fr)
            sys.modules['forum_rpc'] = fr
        return (fr.forge if op == 'forge' else fr.announce)(self)

    def prices(self):
        """Fixed read-only price proposal (READONLY_PRICES_OPUS_20261201/readonly_prices.py): ONE model.complete,
        private sealed proposal, nothing dispatched or published. No arguments at all."""
        import importlib.util
        path = HERE / 'READONLY_PRICES_OPUS_20261201' / 'readonly_prices.py'
        rp = sys.modules.get('readonly_prices')
        if rp is None or Path(rp.__file__).resolve() != path:
            spec = importlib.util.spec_from_file_location('readonly_prices', path)
            rp = importlib.util.module_from_spec(spec)
            spec.loader.exec_module(rp)
            sys.modules['readonly_prices'] = rp
        return rp.run(self, rp.default_config())


INV_UNIT_KEYS = ('unit', 'sku', 'grade', 'category', 'expires_at', 'supplied_at', 'qty', 'price', 'kind', 'cost')
INV_CERT_KEYS = ('unit', 'sku', 'kind', 'grade', 'category', 'expires_at', 'supplied_at', 'issued_at', 'shop', 'round')
_SECRETISH = re.compile(r'^eyJ|bearer|-----BEGIN', re.I)


def _pub(v):
    if isinstance(v, bool) or v is None or isinstance(v, (int, float)):
        return v
    return v if isinstance(v, str) and len(v) <= 200 and not _SECRETISH.search(v) else None


def public_inventory(inv):
    """Allowlisted public inventory facts only; nested unknown fields (tokens, jwt, keys) are dropped."""
    inv = inv if isinstance(inv, dict) else {}
    units = []
    for u in inv.get('units') if isinstance(inv.get('units'), list) else []:
        if not isinstance(u, dict):
            continue
        o = {k: _pub(u[k]) for k in INV_UNIT_KEYS if k in u}
        c = u.get('cert')
        if isinstance(c, dict) and isinstance(c.get('cert'), dict):
            o['cert'] = {'cert': {k: _pub(c['cert'][k]) for k in INV_CERT_KEYS if k in c['cert']},
                         'sig': _pub(c.get('sig'))}
        o['cert_present'] = 'cert' in o
        units.append(o)
    out = {'ok': True, 'round': _pub(inv.get('round')), 'unit_count': len(units), 'units': units}
    # Official wholesale inventory contract: factual liabilities/rates, not local price policy.
    # Absent fields remain absent; never invent zero storage or a cost allocation.
    for k in ('storage_due_with_next_lot', 'storage_per_day', 'storage_charged_every_seconds'):
        if k in inv:
            out[k] = _pub(inv[k])
    return out


def parse_problem(text):
    """Parse-only: owner_batch.decision_problem; never runs any action named in the reply."""
    import owner_batch as ob
    try:
        d = json.loads(text[text.index('{'):text.rindex('}') + 1])
    except ValueError:
        return 'decision_unparseable'
    return ob.decision_problem(d)


HOLD_MAINTENANCE_MODULE = 'hold_maintenance'
HOLD_MAINTENANCE_INTERFACE = 'hold-maintenance-install-v1'
# Exact hook the (separately owned) maintenance module must expose before hold execution may pass the pre-DB guard.
HOLD_MAINTENANCE_HOOK = {
    'module': HOLD_MAINTENANCE_MODULE + '.py (same directory as decision_transport_launch.py)',
    'constant': f"HOLD_MAINTENANCE_INTERFACE == {HOLD_MAINTENANCE_INTERFACE!r}",
    'pre_db': 'install_ready(root: pathlib.Path) -> dict  # must return {"ready": True, ...}; no DB/network',
    'post_install': 'verify_hold_install(con: sqlite3.Connection, root: pathlib.Path) -> dict  # must return '
                    '{"verified": True, "signing_excluded": True, "publication_excluded": True, ...} '
                    'for the SAME DB after owner_batch.bind_hold_install and BEFORE any quote',
    'semantics': 'held units excluded from public availability, pricing, checkout signing and JWT paths',
}


def hold_maintenance():
    """Pre-DB: the maintenance module and its complete interface must be present and report ready. Absent/partial
    => fail closed with the concrete hook interface. Never substitutes a fake module."""
    import importlib
    import owner_batch as ob
    blocker = 'hold_runtime_signing_and_publication_exclusion_not_installed:'
    try:
        if str(HERE) not in sys.path:
            sys.path.insert(0, str(HERE))
        m = importlib.import_module(HOLD_MAINTENANCE_MODULE)
    except ImportError:
        raise ob.Halt(blocker + json.dumps(HOLD_MAINTENANCE_HOOK, sort_keys=True))
    if Path(getattr(m, '__file__', '') or '').resolve().parent != HERE or \
            getattr(m, 'HOLD_MAINTENANCE_INTERFACE', None) != HOLD_MAINTENANCE_INTERFACE or \
            not callable(getattr(m, 'install_ready', None)) or not callable(getattr(m, 'verify_hold_install', None)):
        raise ob.Halt(blocker + 'interface_incomplete:' + json.dumps(HOLD_MAINTENANCE_HOOK, sort_keys=True))
    r = m.install_ready(ROOT)
    if r is not True and not (isinstance(r, dict) and r.get('ready') is True):
        raise ob.Halt(blocker + 'install_not_ready')
    return m


def approved_acquisition_kwargs(approval, cap, decision_id, raw=None):
    """Translate only fixed, validated parent approval into the additive child interface.
    The helper does not grant execute/quote/pay authority and never modifies catalog/decision hashes.
    raw: the load_snapshot-verified catalog_raw.json bytes, passed through unchanged (no JSON/canonical rewrap)."""
    import batch_capture as bc
    import owner_batch as ob
    p = bc.hold_approval_problems(approval)
    if p:
        raise ob.Halt('parent_hold_approval:' + ','.join(p))
    mode = approval.get('acquisition_mode', 'sell_ready')
    if mode == 'sell_ready':
        return {'readiness': ob.combined_readiness(ROOT)}
    interface = json.loads((HERE / 'HOLD_MODE_INTERFACE.json').read_bytes())
    if interface.get('default_mode') != 'sell_ready' or set(interface.get('run_batch_additive_kwargs', {})) != {
            'acquisition_mode', 'hold_approval', 'catalog_snapshot'}:
        raise ob.Halt('hold_interface_contract_mismatch')
    if raw is None:
        raw = (SNAP / 'catalog_raw.json').read_bytes()
    if not isinstance(raw, bytes):
        raise ob.Halt('hold_catalog_raw_not_bytes')
    req = cap['body']['request']
    if sha256(raw) != req['catalog_snapshot_sha256']:
        raise ob.Halt('hold_catalog_snapshot_changed')
    catalog = raw
    # The child re-hashes the SAME raw bytes and strictly decodes. Never rewrite a decision's raw source hash.
    hold = {'accepted': True, 'owner_message_id': bc.HOLD_OWNER, 'parent_message_id': bc.HOLD_PARENT,
            'approval_text': '1 ㄱㄱ', 'clarification_option': 1, 'acquisition_mode': mode,
            'provenance': 'parent_verified_owner_scope', 'decision_id': decision_id,
            'catalog_snapshot_sha256': req['catalog_snapshot_sha256'],
            'source_sha256': ob.source_sha256_now()}
    return {'acquisition_mode': mode, 'hold_approval': hold, 'catalog_snapshot': catalog}


def run_approved(nonce, ctx, clock):
    """Approved paid path. Re-verifies the FIXED owned capture file + FIXED approval itself (no capture argument)."""
    import httpx
    import maroo
    import native_transport as nt
    import owner_batch as ob
    import batch_capture as bc
    key = server_key()
    cap = bc.verify_sealed_capture(CAPTURES / (nonce + '.json'), key, now=clock(), snapshot_dir=SNAP)
    appr_p = bc.execute_approval_problems(EXECUTE_APPROVAL, cap, source_manifest_sha())
    if appr_p:
        raise ob.Halt('parent_money_approval_missing:' + ','.join(appr_p))
    approval = json.loads(EXECUTE_APPROVAL.read_bytes())
    hold = approval.get('acquisition_mode', 'sell_ready') == 'hold_pending_registration'
    maint = None
    if hold:
        # Owner scope is valid, but scope is not protection. Same-SKU stock can otherwise leak into
        # legacy price/publication and JWT paths. This stays BEFORE connect/install/nonce admission and
        # passes only when the separately owned maintenance module exposes its complete verified interface.
        maint = hold_maintenance()
        if not isinstance(approval.get('install_hold'), dict):
            raise ob.Halt('hold_install_binding:not_approved')
    if not isinstance(ctx, dict) or not all(k in ctx for k in ('signer', 'market', 'tokens', 'addresses')):
        raise ob.Halt('authenticated_ctx_missing')
    import agent_kit
    # Identity, not caller-controlled __module__/__qualname__ strings: a lookalike class is not the SDK.
    if hold:
        try:
            sdk = [maint.resolve_sdk_signer(ctx['signer'])]
        except Exception as exc:
            raise ob.Halt('server_signer_not_sdk_signer') from exc
    else:
        sdk = [k for k in type(ctx['signer']).__mro__ if k is agent_kit.Signer]
    if not sdk or Path(agent_kit.__file__).resolve() != (KIT / 'agent_kit.py').resolve():
        raise ob.Halt('server_signer_not_sdk_signer')
    con = ob.connect(DB_PATH)
    signer = cap_id = None
    try:
        if 'batch_amendment' not in ob._tables(con):
            inst = approval.get('install_batch_amendment')
            if not isinstance(inst, dict) or inst.get('accepted') is not True:
                raise ob.Halt('batch_amendment_not_installed_and_install_not_approved')
            init_id = con.execute('select init_id from authority where id = 1').fetchone()[0]
            ob.install(con, init_id, inst, clock(), anchor=inst.get('anchor'))
        wallet_path = ROOT / 'shop_wallet.key'
        if not wallet_path.is_file():
            raise ob.Halt('existing_wallet_missing_creation_prohibited')
        wallet = maroo.Wallet.load(wallet_path)                         # existing identity only
        if (ctx.get('addresses') or {}).get('shop', '').lower() != wallet.address.lower():
            raise ob.Halt('wallet_not_server_identity')
        if hold:
            # Validate/install before consuming the server nonce; failed install bindings cannot burn it.
            ob.bind_hold_install(con, approval['install_hold'], clock())
            v = maint.verify_hold_install(con, ROOT)
            if not isinstance(v, dict) or any(v.get(k) is not True for k in
                                              ('verified', 'signing_excluded', 'publication_excluded')):
                raise ob.Halt('hold_maintenance_install_unverified')
        decision_id = bc.record_verified_decision(con, nonce, max_units=approval['max_units'], now=clock())
        acq = approved_acquisition_kwargs(approval, cap, decision_id,
                                          raw=load_snapshot(key)[1]['catalog_raw.json'] if hold else None)
        cls = nt.batch_signer(sdk[0], DB_PATH, clock)                    # unmodified SDK Signer base, real __init__
        signer = cls({'shop': wallet}, ROOT)
        cap_id = signer.grant(nt.BATCH_TOOL, {'wallet': ['pay'], 'identity': ['shop'],
                                              'pay_limit': int(approval['pay_limit_credits'])}, 180)
        balance_wei = ctx.get('balance_wei') or (lambda: maroo.balance(wallet.address))

        class K:
            market = ctx['market']

            def token(self, role):
                return ctx['tokens'][role]

            def address(self, role):
                if role != 'shop':
                    raise ob.Halt('address_role_not_shop')
                return wallet.address
            def pay(self, to, wei, data, role):
                return signer.do({'cap': cap_id, 'op': 'pay', 'role': role, 'to': to, 'wei': wei, 'data': data})

        def fresh_budget():
            s = ob.ledger_status(con)
            return {'fresh': s['unresolved'] == 0, 'remaining_wei': min(int(s['remaining_wei']), int(balance_wei()))}
        with httpx.Client(timeout=30) as http:
            return ob.run_batch(con, nt.NativeKit(K(), http, clock), decision_id,
                                gas_reserve_credits=int(approval['gas_reserve_credits']),
                                max_gas_wei=int(approval['max_gas_wei']), fresh_budget=fresh_budget,
                                **acq, clock=clock)
    finally:
        if signer is not None:
            if cap_id:
                signer.revoke(cap_id)
            signer.http.shutdown()
            signer.http.server_close()
        con.close()


# ---- local-only ASGI layer over the ORIGINAL app

def _header(scope, name):
    for k, v in scope.get('headers') or []:
        if k == name:
            return v.decode('latin-1')
    return None


def local_problem(scope, port=None):
    if (scope.get('client') or ('',))[0] not in LOCAL_CLIENTS:
        return 'client_not_loopback'
    if any(k in FORWARD_HEADERS for k, _ in scope.get('headers') or []):
        return 'proxied_request'
    host = _header(scope, b'host') or ''
    hn, _, hp = host.rpartition(':') if not host.startswith('[') or ']:' in host else (host, '', '')
    if hn not in LOCAL_HOSTNAMES or (port is not None and hp != str(port)):
        return 'host_not_local'
    origin = _header(scope, b'origin')
    if origin is not None:
        return 'browser_origin_refused'
    if _header(scope, b'x-owner-decision') != '1':
        return 'owner_header_missing'
    return None


def auth_problem(scope, app_key):
    if not app_key:
        return 'app_key_unavailable'
    cookie = _header(scope, b'cookie') or ''
    given = ''
    for part in cookie.split(';'):
        k, _, v = part.strip().partition('=')
        if k == 'miniapp_access':
            given = v
    return None if given and hmac.compare_digest(given, app_key) else 'not_authenticated'


class OwnedDecisionLayer:
    """Outer ASGI app: /api/owned-decision/* is answered here; everything else reaches the original app as-is."""

    def __init__(self, inner, service, app_key, port=None):
        self.inner, self.service, self.app_key, self.port = inner, service, app_key, port
        self.state = getattr(inner, 'state', None)

    def __getattr__(self, name):                       # original attributes (state, routes...) stay reachable
        return getattr(self.__dict__['inner'], name)

    async def __call__(self, scope, receive, send):
        if scope['type'] != 'http' or not scope['path'].startswith(PREFIX):
            return await self.inner(scope, receive, send)
        from starlette.concurrency import run_in_threadpool
        from starlette.responses import JSONResponse
        p = local_problem(scope, self.port) or auth_problem(scope, self.app_key)
        if p:
            return await JSONResponse({'ok': False, 'error': p}, status_code=403)(scope, receive, send)
        body = b''
        while True:
            m = await receive()
            body += m.get('body', b'')
            if len(body) > 4096:
                return await JSONResponse({'ok': False, 'error': 'body_too_large'}, status_code=413)(scope, receive, send)
            if not m.get('more_body'):
                break
        op, method = scope['path'][len(PREFIX):], scope['method']
        try:
            args = json.loads(body or b'{}')
        except ValueError:
            args = None
        if op == 'inventory' and method == 'GET' and body == b'' and not scope.get('query_string'):
            code, out = await run_in_threadpool(self.service.inventory)   # no arguments at all
        elif op == 'prices' and method == 'POST' and body == b'' and not scope.get('query_string'):
            code, out = await run_in_threadpool(self.service.prices)      # empty body only: no prompt/URL/role
        elif op == 'native-offer' and method == 'POST' and body == b'' and not scope.get('query_string'):
            code, out = await run_in_threadpool(self.service.native_offer)  # empty body only: Parent-private pointer
        elif op == 'native-offer-prepare' and method == 'POST' and body == b'' and not scope.get('query_string'):
            code, out = await run_in_threadpool(self.service.native_offer_prepare)
        elif op == 'clearance-select' and method == 'POST' and body == b'' and not scope.get('query_string'):
            code, out = await run_in_threadpool(self.service.clearance)  # empty body only: fixed mandate/facts
        elif op in ('forum-forge', 'forum-announce') and method == 'POST' and body == b'' and not scope.get('query_string'):
            code, out = await run_in_threadpool(self.service.forum, op.split('-', 1)[1])  # empty body only
        elif not isinstance(args, dict):
            code, out = 400, {'ok': False, 'error': 'body_not_object'}
        elif op == 'stock-select' and method == 'POST' and set(args) == {'sku'} and not scope.get('query_string'):
            code, out = await run_in_threadpool(self.service.stock, args['sku'])   # SKU only; facts are server-built
        elif op == 'promo-post' and method == 'POST' and not scope.get('query_string'):
            code, out = await run_in_threadpool(self.service.promo, args)    # body validated in promo.post
        elif op == 'decide' and method == 'POST' and args == {}:          # request cannot choose any source/text
            code, out = await run_in_threadpool(self.service.decide)
        elif op == 'execute' and method == 'POST' and set(args) == {'nonce'}:
            code, out = await run_in_threadpool(self.service.execute, args['nonce'])
        elif op == 'status' and method == 'GET':
            code, out = self.service.status()
        else:
            code, out = 400, {'ok': False, 'error': 'unknown_or_malformed_call'}
        return await JSONResponse(out, status_code=code)(scope, receive, send)


def read_app_key():
    try:
        return APP_KEY.read_text(encoding='utf-8').strip() or None
    except OSError:
        return None


def install_patch(miniapp, kit, port=None):
    """Replace miniapp.app by a wrapper; the original factory is called with the exact same arguments."""
    if getattr(miniapp.app, 'owned_decision_wrapper', False):
        raise RuntimeError('already_patched')
    original = miniapp.app

    def app(root, mind, toolbox, Event, name='agent', key=None):
        web = original(root, mind, toolbox, Event, name=name, key=key)
        svc = DecisionService(kit, mind.model, getattr(toolbox, 'ctx', None))
        svc.box = toolbox   # forum RPC only: the HOLD-guarded instance; never exported
        return OwnedDecisionLayer(web, svc, key if key is not None else read_app_key(), port)
    app.owned_decision_wrapper = True
    app.original = original
    miniapp.app = app
    return original


# ---- parent CLI

def route_template():
    return {'schema': 'decision-route-approval-v1', 'decision_route_accepted': False, 'activate_actor': False,
            'forge_authority': False, 'quote_accepted': False, 'pay_accepted': False,
            'source_manifest_sha256': None, 'note': 'decision-only route; distinct from scope gate; not forge'}


def execute_template():
    return {'schema': 'decision-execute-approval-v1', 'execute_accepted': False, 'quote_accepted': False,
            'pay_accepted': False, 'source_manifest_sha256': None, 'capture_sha256': None, 'server_nonce': None,
            'lease_id': None, 'max_units': None, 'pay_limit_credits': None, 'gas_reserve_credits': None,
            'max_gas_wei': None, 'install_batch_amendment': None, 'acquisition_mode': 'sell_ready',
            'owner_hold_amendment_sha256': None, 'hold_owner_message_id': None,
            'hold_parent_message_id': None, 'hold_risk_acknowledged': False}


def write_manifest():
    m = {'schema': 'decision-transport-manifest-v1', 'sources': source_hashes(),
         'source_manifest_sha256': source_manifest_sha(), 'owned_dir': str(OWNED), 'all_approvals_false': True}
    MANIFEST.write_text(json.dumps(m, indent=1) + '\n', encoding='utf-8')
    return m


def route_problems(path):
    a = json.loads(Path(path).read_bytes())
    p = []
    if a.get('schema') != 'decision-route-approval-v1' or a.get('decision_route_accepted') is not True:
        p.append('route_not_accepted')
    if a.get('source_manifest_sha256') != source_manifest_sha():
        p.append('source_manifest_mismatch')
    if a.get('activate_actor') is not True:
        p.append('activate_actor_not_explicit')
    for k in ('forge_authority', 'quote_accepted', 'pay_accepted'):
        if a.get(k) is not False:
            p.append(k + '_must_be_false')
    return p


def preflight():
    import importlib
    sys.path[:0] = [str(KIT), str(HERE)]
    kit = importlib.import_module('agent_kit')
    mini = importlib.import_module('miniapp')
    out = {'kit': str(Path(kit.__file__).resolve()), 'main_launch_exists': MAIN_LAUNCH.exists(),
           'world_format_present': bool(kit.WORLD and kit.FORMAT), 'model_complete': hasattr(kit.Model, 'complete'),
           'app_signature_ok': mini.app.__code__.co_varnames[:6] == ('root', 'mind', 'toolbox', 'Event', 'name', 'key'),
           'source_manifest_sha256': source_manifest_sha(), 'launched': False}
    out['ok'] = all(v for k, v in out.items() if k not in ('launched',))
    print(json.dumps(out, indent=1))
    return 0 if out['ok'] else 1


def run(route_approval, scope_accepted):
    p = route_problems(route_approval)
    if p:
        raise SystemExit('refused: %r' % p)
    import runpy
    sys.path[:0] = [str(KIT), str(HERE)]
    import agent_kit as kit
    import miniapp
    assert Path(kit.__file__).resolve() == (KIT / 'agent_kit.py').resolve()
    assert Path(miniapp.__file__).resolve() == (KIT / 'miniapp.py').resolve()
    install_patch(miniapp, kit, int(os.environ.get('OWNED_DECISION_APP_PORT', '18840')))
    sys.argv = [str(MAIN_LAUNCH), '--run', '--parent-accepted', str(scope_accepted)]
    runpy.run_path(str(MAIN_LAUNCH), run_name='__main__')     # existing scope gate/closures unchanged


if __name__ == '__main__':
    a = sys.argv[1:]
    if a == ['--template']:
        for f, t in ((ROUTE_TEMPLATE, route_template()), (EXECUTE_TEMPLATE, execute_template())):
            f.write_text(json.dumps(t, indent=1) + '\n', encoding='utf-8')
        print(json.dumps(write_manifest(), indent=1))
    elif a == ['--preflight']:
        sys.exit(preflight())
    elif len(a) == 4 and a[:2] == ['--run', '--route-approved']:
        run(a[2], a[3])
    else:
        sys.exit(__doc__)
