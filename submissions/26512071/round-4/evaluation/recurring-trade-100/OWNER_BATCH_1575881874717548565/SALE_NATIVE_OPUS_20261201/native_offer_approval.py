"""SALE_NATIVE_OPUS_20261201 native offer approval: the official MarketAI SELECTS the exact frozen native P or HOLD.

POST /api/owned-decision/native-offer (empty body, no query; loopback + app-key) -> DecisionService.native_offer -> run().
The candidate comes ONLY from a fixed Parent-private pointer (never a caller file/price/nonce). Before inference the
stage is re-verified (RESULT sha, producer/reader sha, complete ledger, own aliases derived from the signed journal,
exact unit/SKU/grade C, fresh cost check, native P >= integral ceiling of the exact cost upper bound, TTL never
refreshed) and the unchanged original price_reader consumes the stage; any failure -> refusal with 0 model calls.
Then a once-only durable intent, exactly ONE self.model.complete with WORLD+'\\n\\n'+FORMAT, never retried. Raw reply
or error is HMAC-sealed for every outcome. Price != P is rejected; nothing is dispatched, published or activated."""
import hashlib
import hmac
import importlib.util
import json
import math
import os
import secrets
import threading
from decimal import Decimal
from pathlib import Path

SCHEMA = 'native-offer-selection-v1'
POINTER_SCHEMA = 'native-candidate-pointer-v1'
UNIT, SKU, GRADE = 'u-dd53f4c44960', 'Ge7c7a1f6', 'C'
PRODUCER_SHA = '0ee41d16dd9832e3ed2186f00a5067a5f557a735a8d633362366bdc3cdfa071b'
READER_SHA = '80e10f388b6aabf673e162541ba27d478f50195a8965267bc5592343178ee30f'
ZERO_GATES = ('sign', 'pay', 'forge', 'join', 'publish', 'activate', 'dispatch')
FACTS_MARK = '\nFACTS_JSON='
MODEL_DEADLINE_S = 170
MAX_TOKENS = 2000
DATA_KEYS = {'nonce', 'input_digest', 'decision', 'price_credits', 'unit', 'sku', 'grade'}
PRIVATE = Path(__file__).resolve().parents[4] / '.kit/native_offer_approval_private'
EXECUTOR = ('Executor constraint: existing tools generic_sku_checkout / kimchi checkout pin the OLD reader only. A '
            'selection here is an existing-stock listing price candidate, NOT a confirmed order, NOT a new purchase, '
            'NOT publication. Unresolved procurement reservation 13.994 and the buying pause are unchanged.')
INSTRUCTIONS = (
    'Owner native offer selection. The price below is the frozen Market-authored native rule output for ONE exact '
    'unit; you do not price. Either select exactly that price (decision "SELECT_P", price_credits = native_price) or '
    'decision "HOLD" (price_credits null). No tool use. Answer with one JSON object and nothing else: '
    '{"thought": "...", "action": "reply", "args": {"to": <nonce>, "text": "<short>", "state": "completed", '
    '"data": {"nonce": <nonce>, "input_digest": <input_digest>, "decision": "SELECT_P"|"HOLD", '
    '"price_credits": <native_price or null>, "unit": <unit>, "sku": <sku>, "grade": <grade>}}}. ' + EXECUTOR)
_LOCK = threading.Lock()


class Config:
    def __init__(self, pointer_path, out_dir, key_path, root=None):
        self.pointer_path, self.out_dir, self.key_path = Path(pointer_path), Path(out_dir), Path(key_path)
        self.root = Path(root).resolve() if root is not None else Path(__file__).resolve().parents[4]


def default_config():
    return Config(PRIVATE / 'PARENT_NATIVE_CANDIDATE_POINTER.json', PRIVATE / 'captures', PRIVATE / 'keys' / 'hmac.key')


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


def _write_once(path, obj):
    path.parent.mkdir(parents=True, exist_ok=True)
    fd = os.open(str(path), os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    with os.fdopen(fd, 'wb') as f:
        f.write(json.dumps(obj, ensure_ascii=False, indent=1).encode('utf-8'))
        f.flush()
        os.fsync(f.fileno())


def _json(path, error):
    try:
        return json.loads(Path(path).read_bytes())
    except (OSError, ValueError):
        raise Refuse(409, error)


def original_reader_price(stage, sku):
    """The unchanged original price_reader (sha-bound) consumes the private stage; returns its price for sku."""
    spec = importlib.util.spec_from_file_location('native_offer_stage_reader', Path(stage) / 'price_reader.py')
    reader = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(reader)
    _mode, prices = reader.state(str(stage), grades={UNIT: GRADE})
    return prices.get(sku)


def actor_context(svc, cfg):
    root = Path(getattr(svc, 'root', cfg.root)).resolve()
    if root != cfg.root.resolve():
        raise Refuse(409, 'actor_root_mismatch')
    c = svc.ctx
    try:
        result = {'root': str(root), 'wallet': c['addresses']['shop'], 'shop_url': c['shop_url'],
                  'name': c['name'], 'market': c['market']}
        if not all(isinstance(v, str) and v for v in result.values()):
            raise ValueError()
        return result
    except (KeyError, TypeError, ValueError):
        raise Refuse(409, 'actor_context_required')


def current_inventory(svc):
    market = svc.kit.mk.Market(svc.ctx['market'])
    market.token = svc.ctx['tokens']
    try:
        response = market.call('GET', '/api/inventory', 'shop')
        response.raise_for_status()
        return response.json()
    finally:
        market.c.close()


def load_candidate(cfg, now, expected, inventory=None):
    # No caller-supplied consumer or self-reported RESULT flags grant admission.
    if not isinstance(expected, dict) or inventory is None:
        raise Refuse(409, 'actor_context_required')
    import native_candidate_evidence as evidence
    try:
        return evidence.verify(cfg, now, expected, inventory)
    except Exception as exc:
        import re
        reason = str(exc) if re.fullmatch('[a-z_]+', str(exc)) else 'native_evidence_invalid'
        raise Refuse(409, reason) from None



def prepare(svc, cfg):
    """Fixed authenticated factual preparation; no Model or publication, no caller arguments."""
    if not _LOCK.acquire(blocking=False):
        return 409, {'ok': False, 'error': 'native_offer_in_progress'}
    try:
        import urllib.request, urllib.parse, shutil
        import native_candidate_evidence as evidence
        context = actor_context(svc, cfg)
        cache = cfg.pointer_path.parent / 'ledger'
        cache.mkdir(parents=True, exist_ok=True)
        original = evidence.ps.load_bounds(cfg.root)
        target = cache / evidence.ps.LEDGER_CACHE
        seed = cfg.root / evidence.ps.LEDGER_CACHE
        if not target.exists() and seed.is_file():
            shutil.copyfile(seed, target)
        def fetch(url, params):
            with urllib.request.urlopen(url + '?' + urllib.parse.urlencode(params), timeout=20) as response:
                return json.load(response)
        ledger = evidence.ps.collect_ledger(str(cache), fetch, original['ledger']['url'],
                                          original['ledger']['page_limit'], 90)
        captured = svc.clock()
        inventory = current_inventory(svc)
        stage, result = evidence.prepare(cfg, context, inventory, ledger, captured)
        return 200, {'ok': True, 'stage': str(stage), 'native_price': result['native_price'],
                     'publication': False, 'model_called': False}
    except Exception as exc:
        import re
        error = str(exc) if re.fullmatch('[a-z_]+', str(exc)) else 'native_prepare_failed'
        return 409, {'ok': False, 'error': error, 'error_class': type(exc).__name__}
    finally:
        _LOCK.release()


def strict_loads(text):
    def pairs(ps):
        keys = [k for k, _ in ps]
        if len(keys) != len(set(keys)):
            raise Reject('duplicate_key')
        return dict(ps)
    if not isinstance(text, str):
        raise Reject('reply_not_text')
    try:
        return json.loads(text.strip(), object_pairs_hook=pairs)
    except Reject:
        raise
    except ValueError:
        raise Reject('reply_not_strict_json')


def validate(obj, facts):
    if not isinstance(obj, dict) or obj.get('action') != 'reply' or not isinstance(obj.get('args'), dict):
        raise Reject('not_reply_action')
    a = obj['args']
    if a.get('to') != facts['nonce']:
        raise Reject('wrong_to')
    if a.get('state') != 'completed':
        raise Reject('not_completed')
    d = a.get('data')
    if not isinstance(d, dict) or set(d) != DATA_KEYS:
        raise Reject('data_keys')
    if d['nonce'] != facts['nonce'] or d['input_digest'] != facts['input_digest']:
        raise Reject('nonce_or_input_digest')
    if (d['unit'], d['sku'], d['grade']) != (UNIT, SKU, GRADE):
        raise Reject('unit_sku_grade')
    if d['decision'] == 'HOLD':
        if d['price_credits'] is not None:
            raise Reject('hold_with_price')
        return 'hold', None
    if d['decision'] != 'SELECT_P':
        raise Reject('decision')
    if type(d['price_credits']) is not int or d['price_credits'] != facts['native_price']:
        raise Reject('price_mismatch')
    return 'selected_native_p', d['price_credits']


def verify_sealed(path, cfg):
    m = json.loads(Path(path).read_bytes())
    body, mac = m.get('body'), m.get('hmac')
    if not (isinstance(body, dict) and isinstance(mac, str)
            and hmac.compare_digest(hmac.new(_key(cfg), canon(body), hashlib.sha256).hexdigest(), mac)):
        raise ValueError('seal_invalid')
    raw = body.get('raw_model_reply')
    if raw is not None and sha256(raw.encode('utf-8')) != body.get('raw_model_reply_sha256'):
        raise ValueError('raw_reply_changed')
    return body


def run(svc, cfg, consume=None):
    if not _LOCK.acquire(blocking=False):
        return 409, {'ok': False, 'error': 'native_offer_in_progress'}
    try:
        key = _key(cfg)
        now = svc.clock()
        try:
            if consume is not None:
                raise Refuse(409, 'consumer_override_forbidden')
            context = actor_context(svc, cfg)
            if not cfg.pointer_path.is_file():
                raise Refuse(409, 'native_candidate_pointer_missing')
            inventory = current_inventory(svc)
            cand = load_candidate(cfg, now, context, inventory)
        except Refuse as e:
            return e.code, {'ok': False, 'error': e.error}
        except Exception as exc:
            return 409, {'ok': False, 'error': 'candidate_inventory_unavailable', 'error_class': type(exc).__name__}
        nonce = 'no-' + secrets.token_hex(16)
        ptr = cand['pointer']
        facts = {'nonce': nonce, 'unit': UNIT, 'sku': SKU, 'grade': GRADE, 'native_price': cand['native_price'],
                 'native_basis': cand['native_basis'], 'cost_upper_exact': cand['cost_upper_exact'],
                 'cost_parts_exact': cand['cost_parts_exact'],
                 'current_economics': cand['current_economics'],
                 'eligible_settlements': cand['eligible_settlements'], 'ledger_coverage': cand['ledger_coverage'],
                 'cost_upper_integral_ceiling': cand['cost_upper_integral_ceiling'],
                 'eligible_sequences': cand['eligible_sequences'],
                 'evidence_manifest_sha256': cand['evidence_manifest_sha256'],
                 'own_alias_count': len(ptr.get('own_aliases') or []), 'ttl_expires_at': cand['ttl_expires_at'],
                 'provenance': 'frozen Market-authored native rule output; this reply is a selection, not pricing',
                 'executor_constraint': EXECUTOR}
        facts['input_digest'] = sha256(canon(facts))
        try:                                   # once-only per candidate, durable BEFORE inference; never retried
            _write_once(cfg.out_dir / 'attempts' / (cand['result_sha256'] + '.json'), {'nonce': nonce})
        except FileExistsError:
            return 409, {'ok': False, 'error': 'candidate_already_attempted'}
        _write_once(cfg.out_dir / 'intents' / (nonce + '.json'),
                    {'nonce': nonce, 'facts': facts, 'candidate_stage': cand['stage'],
                     'pointer_sha256': cand['pointer_sha256'], 'actor_context': context,
                     'authenticated_inventory': inventory, 'publication_allowed': False})
        system = svc.kit.WORLD + '\n\n' + svc.kit.FORMAT
        user = INSTRUCTIONS + FACTS_MARK + canon(facts).decode('utf-8')
        text, err, reason, outcome, price = None, None, None, None, None
        try:
            text = svc.model.complete([{'role': 'system', 'content': system}, {'role': 'user', 'content': user}],
                                      max_tokens=MAX_TOKENS, timeout=MODEL_DEADLINE_S)
        except Exception as e:
            err, outcome = {'class': type(e).__name__}, 'model_error'
        if outcome is None:
            try:
                outcome, price = validate(strict_loads(text), facts)
            except Reject as e:
                outcome, reason = 'rejected', str(e)
        try:
            if svc.clock() >= cand['ttl_expires_at']:
                raise Refuse(409, 'selection_expired_after_model')
            after = load_candidate(cfg, svc.clock(), context, current_inventory(svc))
            if after['pointer_sha256'] != cand['pointer_sha256']:
                raise Refuse(409, 'candidate_changed_after_model')
            if after['current_cost_check'] != cand['current_cost_check']:
                raise Refuse(409, 'cost_changed_after_model')
        except Refuse as exc:
            outcome, price, reason = 'rejected', None, exc.error
        except Exception as exc:
            outcome, price, reason = 'rejected', None, 'postcheck_unavailable_' + type(exc).__name__
        body = {'schema': SCHEMA, 'outcome': outcome, 'reason': reason, 'server_nonce': nonce,
                'input_digest': facts['input_digest'], 'issued_at': now, 'ttl_expires_at': cand['ttl_expires_at'],
                'ttl_cap_seconds': cand['ttl_cap_seconds'], 'native_price': cand['native_price'],
                'selected_price': price, 'unit': UNIT, 'sku': SKU, 'grade': GRADE,
                'raw_model_reply': text if isinstance(text, str) else None,
                'raw_model_reply_sha256': sha256(text.encode('utf-8')) if isinstance(text, str) else None,
                'raw_error': err, 'model_calls': 1, 'replay': 0,
                'system_sha256': sha256(system.encode('utf-8')), 'user_sha256': sha256(user.encode('utf-8')),
                'candidate': {'stage': cand['stage'], 'result_sha256': cand['result_sha256'],
                              'pointer_sha256': cand['pointer_sha256'], 'producer_sha256': PRODUCER_SHA,
                              'reader_sha256': READER_SHA},
                'publication': False, 'activation': False, 'gates': {g: 0 for g in ZERO_GATES}}
        _write_once(cfg.out_dir / 'sealed' / (nonce + '.json'),
                    {'body': body, 'hmac': hmac.new(key, canon(body), hashlib.sha256).hexdigest()})
        code = {'selected_native_p': 200, 'hold': 200, 'rejected': 422, 'model_error': 502}[outcome]
        return code, {'ok': code == 200, 'outcome': outcome, 'nonce': nonce, 'reason': reason}
    finally:
        _LOCK.release()
