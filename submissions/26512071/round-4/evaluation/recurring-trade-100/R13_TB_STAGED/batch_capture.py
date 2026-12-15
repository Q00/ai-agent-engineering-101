"""Trusted capture verifier for batch bootstrap.

Binds request nonce, source text/hash, catalog hash, response SHA, issued_at/TTL and lease.
Rejects: mocks, forged official flag, raw text from caller, poisoned catalog/nonce/cache.
Caller cannot supply arbitrary official text. Zero DB writes on forgery.
Read-only: no JWT mint, no market mutations, no payment.
"""
import hashlib
import json
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]

CAPTURE_SCHEMA = 'bootstrap-capture-v1'
REQUEST_SCHEMA = 'bootstrap-request-v1'


def sha256(data):
    if isinstance(data, str):
        data = data.encode('utf-8')
    return hashlib.sha256(data).hexdigest()


def canon(obj):
    return json.dumps(obj, sort_keys=True, separators=(',', ':'), ensure_ascii=False).encode('utf-8')


# ---- Request binding: captures exactly what was sent to the operator
class CaptureRequest:
    """Immutable record of a request sent to the operator Mind."""

    def __init__(self, *, lease_id, catalog_snapshot_sha256, demand_source_sha256,
                 demand_source_count, request_nonce, request_text, issued_at, ttl_s=600):
        if not isinstance(request_text, str) or not request_text.strip():
            raise ValueError('request_text must be nonempty string')
        if not isinstance(lease_id, str) or not lease_id:
            raise ValueError('lease_id required')
        if not isinstance(catalog_snapshot_sha256, str) or len(catalog_snapshot_sha256) != 64:
            raise ValueError('catalog_snapshot_sha256 must be 64-char hex')
        if not isinstance(demand_source_sha256, str) or len(demand_source_sha256) != 64:
            raise ValueError('demand_source_sha256 must be 64-char hex')
        if not isinstance(request_nonce, str) or not request_nonce:
            raise ValueError('request_nonce required')
        if not isinstance(ttl_s, int) or ttl_s < 1 or ttl_s > 900:
            raise ValueError('ttl_s must be int in [1, 900]')
        if not isinstance(demand_source_count, int) or demand_source_count < 0:
            raise ValueError('demand_source_count must be nonneg int')

        self.lease_id = lease_id
        self.catalog_snapshot_sha256 = catalog_snapshot_sha256
        self.demand_source_sha256 = demand_source_sha256
        self.demand_source_count = demand_source_count
        self.request_nonce = request_nonce
        self.request_text = request_text
        self.request_text_sha256 = sha256(request_text)
        self.issued_at = issued_at
        self.ttl_s = ttl_s

    def to_dict(self):
        return {
            'schema': REQUEST_SCHEMA,
            'lease_id': self.lease_id,
            'catalog_snapshot_sha256': self.catalog_snapshot_sha256,
            'demand_source_sha256': self.demand_source_sha256,
            'demand_source_count': self.demand_source_count,
            'request_nonce': self.request_nonce,
            'request_text_sha256': self.request_text_sha256,
            'issued_at': self.issued_at,
            'ttl_s': self.ttl_s,
        }


class CaptureResult:
    """Verified capture of an operator Mind response, bound to the original request."""

    def __init__(self, *, request, raw_response_text, captured_at):
        if not isinstance(request, CaptureRequest):
            raise TypeError('request must be CaptureRequest')
        if not isinstance(raw_response_text, str):
            raise TypeError('raw_response_text must be str')
        self.request = request
        self.raw_response_text = raw_response_text
        self.raw_response_sha256 = sha256(raw_response_text)
        self.captured_at = captured_at

    def is_expired(self):
        return self.captured_at > self.request.issued_at + self.request.ttl_s

    def to_dict(self):
        return {
            'schema': CAPTURE_SCHEMA,
            'request': self.request.to_dict(),
            'raw_response_sha256': self.raw_response_sha256,
            'captured_at': self.captured_at,
            'expired': self.is_expired(),
        }


# ---- Verification: reject forged/unbound captures

def verify_capture(capture, *, catalog_sha256_now=None, demand_sha256_now=None):
    """Verify a CaptureResult. Returns list of problems (empty = OK)."""
    # Object type and self-reported hashes are not authenticated provenance.
    # The installed miniapp exposes no recoverable operator event/response queue;
    # a fixed authenticated capture bridge has not been installed. Reject all
    # objects rather than promoting caller-created text to an official decision.
    problems = ['trusted_operator_capture_bridge_not_installed']
    if not isinstance(capture, CaptureResult):
        return ['not_a_CaptureResult']
    if capture.is_expired():
        problems.append('request_expired')
    if sha256(capture.raw_response_text) != capture.raw_response_sha256:
        problems.append('response_sha_mismatch')
    if sha256(capture.request.request_text) != capture.request.request_text_sha256:
        problems.append('request_text_sha_mismatch')
    if catalog_sha256_now and capture.request.catalog_snapshot_sha256 != catalog_sha256_now:
        problems.append('catalog_changed_since_request')
    if demand_sha256_now and capture.request.demand_source_sha256 != demand_sha256_now:
        problems.append('demand_changed_since_request')
    return problems


# ---- Operator transport: send request and poll for response

class OperatorTransport:
    """Wraps the existing operator_client.request() for authenticated operator chat.
    Does NOT mint JWT or modify market state."""

    def __init__(self, request_fn):
        self._request = request_fn
        self._sent = {}  # nonce -> request_text

    def send_request(self, capture_request):
        """Send once durably. Returns raw API response dict. Rejects duplicate nonce."""
        nonce = capture_request.request_nonce
        if nonce in self._sent:
            raise ValueError(f'duplicate request nonce: {nonce}')
        text = capture_request.request_text
        if len(text) > 1500:
            raise ValueError('request text exceeds 1500 char limit')
        result = self._request('/api/chat', {'user': 'operator', 'text': text})
        self._sent[nonce] = text
        return result

    def poll_response(self, capture_request, api_response):
        """Check if the API response contains an actual reply. Returns (raw_text, is_pending)."""
        if api_response is None:
            return None, True
        reply = api_response.get('reply') if isinstance(api_response, dict) else None
        if reply is None:
            return None, True
        if not isinstance(reply, str) or not reply.strip():
            return None, True
        return reply, False


# ---- Read-only probes for bootstrap --check / --facts / --status

def probe_db_status(db_path):
    """Read-only ledger status. No writes."""
    import sqlite3
    try:
        con = sqlite3.connect(f'file:{Path(db_path).as_posix()}?mode=ro', uri=True, timeout=2.0)
    except sqlite3.OperationalError as e:
        return {'ok': False, 'error': f'db_open_failed:{e}'}
    try:
        tables = {r[0] for r in con.execute("select name from sqlite_master where type='table'")}
        if 'authority' not in tables:
            return {'ok': False, 'error': 'not_recurring_trade_100_ledger'}
        row = con.execute('select init_id, created from authority where id = 1').fetchone()
        if row is None:
            return {'ok': False, 'error': 'no_authority_row'}
        init_id, created = row
        intent_tables = [t for t in ('intents', 'amend_intents', 'batch_units') if t in tables]
        committed_wei = sum(
            int(r[0]) for t in intent_tables
            for r in con.execute(f'select total_wei from {t}')
        )
        cap_wei = 100 * 10**18
        remaining_wei = cap_wei - committed_wei
        intent_count = {t: con.execute(f'select count(*) from {t}').fetchone()[0] for t in intent_tables}
        batch_installed = 'batch_amendment' in tables
        return {
            'ok': True,
            'init_id': init_id,
            'authority_created': created,
            'committed_wei': committed_wei,
            'remaining_wei': remaining_wei,
            'remaining_tokrw': remaining_wei / 10**18,
            'intent_counts': intent_count,
            'batch_installed': batch_installed,
        }
    except Exception as e:
        return {'ok': False, 'error': f'{type(e).__name__}:{e}'}
    finally:
        con.close()


def probe_catalog(request_fn):
    """Read-only catalog probe via existing operator HTTP transport."""
    try:
        import urllib.request
        req = urllib.request.Request(
            'https://market.ourolabs.ai/api/catalog',
            headers={'Accept': 'application/json'}
        )
        with urllib.request.urlopen(req, timeout=10) as r:
            data = json.load(r)
        skus = data if isinstance(data, list) else data.get('skus', data.get('catalog', []))
        return {
            'ok': True,
            'sku_count': len(skus),
            'skus': [s.get('sku') if isinstance(s, dict) else s for s in skus],
            'snapshot_sha256': sha256(canon(data)),
        }
    except Exception as e:
        return {'ok': False, 'error': f'{type(e).__name__}:{e}'}


def probe_inventory(request_fn):
    """Read-only inventory probe."""
    try:
        import urllib.request
        key_path = ROOT / '.kit' / 'app.key'
        if not key_path.exists():
            return {'ok': False, 'error': 'app_key_not_found'}
        key = key_path.read_text(encoding='utf-8').strip()
        req = urllib.request.Request(
            'http://127.0.0.1:18840/api/inventory',
            headers={'Cookie': 'miniapp_access=' + key, 'Content-Type': 'application/json'}
        )
        with urllib.request.urlopen(req, timeout=10) as r:
            data = json.load(r)
        units = data.get('units', []) if isinstance(data, dict) else []
        return {
            'ok': True,
            'unit_count': len(units),
            'units': [{'sku': u.get('sku'), 'unit': u.get('unit'), 'grade': u.get('grade')}
                      for u in units if isinstance(u, dict)],
        }
    except Exception as e:
        return {'ok': False, 'error': f'{type(e).__name__}:{e}'}


def probe_demand_summary():
    """Read existing demand summary (parent-collected, not re-collected)."""
    path = HERE / 'PARENT_DEMAND_SUMMARY.json'
    if not path.exists():
        return {'ok': False, 'error': 'PARENT_DEMAND_SUMMARY.json not found'}
    try:
        d = json.loads(path.read_text(encoding='utf-8'))
        return {
            'ok': True,
            'observations': d.get('observations', 0),
            'source_sha256': d.get('source_sha256'),
            'collected_at': d.get('collected_at'),
        }
    except Exception as e:
        return {'ok': False, 'error': f'{type(e).__name__}:{e}'}


def probe_price_readiness():
    """Read-only check: which SKUs have native price bounds (from adaptive_price_bounds.json)."""
    try:
        bounds_path = ROOT / 'adaptive_price_bounds.json'
        if not bounds_path.exists():
            return {'ok': False, 'error': 'adaptive_price_bounds.json not found'}
        bounds = json.loads(bounds_path.read_text(encoding='utf-8'))
        skus = bounds.get('skus', {})
        if not isinstance(skus, dict):
            return {'ok': False, 'error': 'bounds.skus is not a dict'}
        ready = {sku: isinstance(v, dict) and bool(v) for sku, v in skus.items()}
        return {'ok': True, 'sku_readiness': ready, 'sku_count': len(skus)}
    except Exception as e:
        return {'ok': False, 'error': f'{type(e).__name__}:{e}'}


# ---- Sealed owned-decision captures (decision_transport_launch server only)
# Trust comes ONLY from a server-written file in the owned dir carrying a valid HMAC under the server key, bound to
# the server-fixed snapshot. Caller flags, caller-made CaptureResult objects and raw JSON args are never accepted.

class CaptureRejected(Exception):
    def __init__(self, reasons):
        super().__init__(','.join(reasons))
        self.reasons = list(reasons)


SEALED_SCHEMA = 'owned-decision-capture-v1'


_CANON_FIELDS = ('canonical_response_text', 'canonical_transform', 'canonical_error')


def decision_text(body):
    """Decision text for owner_batch, recomputed ONLY from the HMAC-covered raw model text + server request.
    New captures: stored canonical fields must equal the recomputation exactly. Legacy captures (no canonical
    fields): recomputed canonical is used when the raw text is a standard completed reply, else response_text."""
    import decision_transport_launch as dt
    ctext, ctrans, cerr = dt.canonicalize_reply(body.get('model_response_text'), body.get('request'))
    present = [k in body for k in _CANON_FIELDS]
    if any(present):
        if not all(present) or (body['canonical_response_text'], body['canonical_transform'],
                                body['canonical_error']) != (ctext, ctrans, cerr):
            raise CaptureRejected(['canonical_mismatch'])
    if cerr is not None:
        raise CaptureRejected(['canonical_rejected:' + cerr])
    return ctext if ctext is not None else body['response_text']


def verify_sealed_capture(path, key, *, now, snapshot_dir):
    import hmac as _hmac
    if not isinstance(path, Path) or not isinstance(key, bytes) or len(key) != 32:
        raise CaptureRejected(['not_a_server_capture_path'])
    try:
        cap = json.loads(path.read_bytes())
        body, mac = cap['body'], cap['hmac']
        req = body['request']
    except (OSError, ValueError, KeyError, TypeError):
        raise CaptureRejected(['capture_unreadable'])
    reasons = []
    if not isinstance(mac, str) or not _hmac.compare_digest(
            _hmac.new(key, canon(body), hashlib.sha256).hexdigest(), mac):
        raise CaptureRejected(['signature_invalid'])
    if body.get('schema') != SEALED_SCHEMA:
        reasons.append('schema')
    if path.stem != req.get('nonce'):
        reasons.append('nonce_path_mismatch')
    if not isinstance(body.get('response_text'), str) or sha256(body['response_text']) != body.get('response_sha256'):
        reasons.append('response_sha_mismatch')
    import decision_transport_launch as dt
    model_text = body.get('model_response_text')
    if not isinstance(model_text, str) or sha256(model_text) != body.get('model_response_sha256'):
        reasons.append('model_response_sha_mismatch')
    elif dt.reply_payload(model_text, req.get('nonce')) != body.get('response_text'):
        reasons.append('reply_payload_mismatch')
    if 'component_provenance' in body:
        try:
            values = {'raw': model_text.encode('utf-8'), 'extracted': body['response_text'].encode('utf-8'),
                      'canonical': body['canonical_response_text'].encode('utf-8'),
                      'transform': canon(body['canonical_transform'])}
            expected = {n: {'sha256': sha256(v), 'hmac': _hmac.new(key, v, hashlib.sha256).hexdigest()}
                        for n, v in values.items()}
            if body['component_provenance'] != expected:
                reasons.append('component_provenance_mismatch')
        except (AttributeError, KeyError, TypeError):
            reasons.append('component_provenance_malformed')
    try:
        decision_text(body)
    except CaptureRejected as e:
        reasons.extend(e.reasons)
    if not (req['issued_at'] <= now < req['issued_at'] + req['ttl_s']):
        reasons.append('ttl_expired')
    try:
        m = json.loads((snapshot_dir / 'manifest.json').read_bytes())
        snap = m['body']
        if not _hmac.compare_digest(_hmac.new(key, canon(snap), hashlib.sha256).hexdigest(), m['hmac']):
            reasons.append('snapshot_seal_invalid')
        if sha256(canon(snap)) != req['snapshot_sha256']:
            reasons.append('snapshot_changed_since_request')
        for n, h in snap['files'].items():
            if sha256((snapshot_dir / n).read_bytes()) != h:
                reasons.append('snapshot_file_changed:' + n)
        if (snap['catalog_snapshot_sha256'], snap['demand_source_sha256'], snap['lease_id']) != (
                req['catalog_snapshot_sha256'], req['demand_source_sha256'], req['lease_id']):
            reasons.append('snapshot_binding_mismatch')
    except (OSError, ValueError, KeyError, TypeError):
        reasons.append('snapshot_unreadable')
    try:
        try:
            text = decision_text(body)
        except CaptureRejected:
            text = body['response_text']
        d = json.loads(text[text.index('{'):text.rindex('}') + 1])
        if (d.get('server_nonce'), d.get('lease_id'), d.get('catalog_snapshot_sha256'), d.get('demand_source_sha256')) \
                != (req['nonce'], req['lease_id'], req['catalog_snapshot_sha256'], req['demand_source_sha256']):
            reasons.append('decision_binding_mismatch')
        trail = body.get('trail')
        if isinstance(trail, dict) and d.get('sku') not in (trail.get('candidate_skus') or []):
            reasons.append('sku_not_in_searched_candidates')
        if not isinstance(trail, dict) or [str(d.get('demand_source_id')), d.get('sku')] not in trail.get('candidate_pairs', []):
            reasons.append('source_sku_not_in_searched_pairs')
    except (ValueError, AttributeError):
        reasons.append('decision_unparseable')
    if reasons:
        raise CaptureRejected(reasons)
    return cap


def execute_approval_problems(path, cap, source_manifest_sha256):
    """Parent approval must be explicit and bound to this source manifest, capture, nonce and lease."""
    try:
        a = json.loads(Path(path).read_bytes())
    except (OSError, ValueError):
        return ['execute_approval_absent']
    p = []
    if a.get('schema') != 'decision-execute-approval-v1':
        p.append('schema')
    for k in ('execute_accepted', 'quote_accepted', 'pay_accepted'):
        if a.get(k) is not True:
            p.append(k + '_false')
    req = cap['body']['request']
    if a.get('source_manifest_sha256') != source_manifest_sha256:
        p.append('source_manifest_mismatch')
    if a.get('capture_sha256') != sha256(canon(cap)):
        p.append('capture_mismatch')
    if a.get('server_nonce') != req['nonce'] or a.get('lease_id') != req['lease_id']:
        p.append('nonce_or_lease_mismatch')
    for k in ('max_units', 'pay_limit_credits', 'gas_reserve_credits', 'max_gas_wei'):
        if type(a.get(k)) is not int or a[k] < 1:
            p.append(k + '_missing')
    p.extend(hold_approval_problems(a))
    return p


HOLD_AMENDMENT = HERE / 'PARENT_HOLD_OWNER_AMENDMENT.json'
HOLD_OWNER = '1575912758547845241'
HOLD_PARENT = '1575881874717548565'
ACQUISITION_MODES = ('sell_ready', 'hold_pending_registration')


def hold_approval_problems(approval):
    """Fixed parent artifact + execute approval, never model/caller mode, grants holding scope.
    This validates authorization only; it does NOT assert runtime exclusion or enable payment."""
    mode = approval.get('acquisition_mode', 'sell_ready')
    if mode not in ACQUISITION_MODES:
        return ['acquisition_mode_unknown']
    if mode == 'sell_ready':
        return []
    try:
        raw = HOLD_AMENDMENT.read_bytes()
        amendment = json.loads(raw)
    except (OSError, ValueError):
        return ['hold_owner_amendment_absent']
    p = []
    if approval.get('owner_hold_amendment_sha256') != sha256(raw):
        p.append('hold_owner_amendment_sha256_mismatch')
    expected = {'schema': 'owner-hold-acquisition-amendment-v1', 'owner_message_id': HOLD_OWNER,
                'owner_message': '1 ㄱㄱ', 'acquisition_mode': 'hold_pending_registration'}
    if any(type(amendment.get(k)) is not str or amendment[k] != v for k, v in expected.items()):
        p.append('hold_owner_amendment_identity_mismatch')
    if approval.get('hold_owner_message_id') != HOLD_OWNER or approval.get('hold_parent_message_id') != HOLD_PARENT:
        p.append('hold_owner_message_binding_mismatch')
    if approval.get('hold_risk_acknowledged') is not True:
        p.append('hold_risk_acknowledgement_missing')
    # Both the disclosure and its immutable bytes are bound; never infer risk acceptance from a raw mode.
    if not isinstance(amendment.get('clarification_risk_disclosed'), str) or not amendment['clarification_risk_disclosed']:
        p.append('hold_risk_disclosure_missing')
    if not isinstance(amendment.get('publication_boundary'), str) or not amendment['publication_boundary']:
        p.append('hold_publication_boundary_missing')
    return p


def record_verified_decision(con, nonce, *, max_units, now):
    """Safe provenance path: accepts ONLY a server nonce. The writer itself re-reads the FIXED owned capture file
    and calls verify_sealed_capture (seal/TTL/snapshot/binding) plus the current source manifest BEFORE any write.
    Any dict/raw JSON (even correctly shaped with an HMAC) is refused. In ONE immediate transaction the nonce is
    registered and owner_batch.record_decision consumes it."""
    import sqlite3
    import owner_batch as ob
    import decision_transport_launch as dt
    if type(nonce) is not str or not nonce.startswith('od-') or not nonce[3:].isalnum():
        raise ob.Halt('unverified_capture')
    try:
        cap = verify_sealed_capture(dt.CAPTURES / (nonce + '.json'), dt.server_key(), now=now, snapshot_dir=dt.SNAP)
    except CaptureRejected as e:
        raise ob.Halt('unverified_capture:' + ','.join(e.reasons))
    req = cap['body']['request']
    if req.get('source_manifest_sha256') != dt.source_manifest_sha():
        raise ob.Halt('source_manifest_changed_since_capture')
    con.execute('begin immediate')
    try:
        if con.execute('select 1 from batch_leases where id = ?', (req['lease_id'],)).fetchone() is None:
            ob.open_lease(con, req['lease_id'], max_units, req['issued_at'], req['ttl_s'])
        try:
            con.execute('insert into batch_nonces values (?, ?, ?, ?, ?, ?)',
                        (req['nonce'], req['lease_id'], req['catalog_snapshot_sha256'], req['demand_source_sha256'],
                         req['issued_at'], req['ttl_s']))
        except sqlite3.IntegrityError:
            raise ob.Halt('nonce_replay')
        did = ob.record_decision(con, decision_text(cap['body']), now)
        con.execute('commit')
        return did
    except BaseException:
        con.execute('rollback')
        raise
