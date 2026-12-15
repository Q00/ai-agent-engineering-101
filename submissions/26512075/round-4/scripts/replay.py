"""Verify a signed synthetic settlement and refund bundle offline."""

import argparse
import hashlib
import hmac

import json
import re
import sys

from datetime import datetime, timezone
from pathlib import Path
from uuid import UUID



BUNDLE_SCHEMA = 'week13.payment-replay/v1'
KEY_SCHEMA = 'week13.synthetic-replay-keys/v1'
CONTRACT_SCHEMA = 'meshkit.transaction-contract/v1'
EVENT_SCHEMA = 'meshkit.transaction-event/v1'
ACCOUNTS = ('user', 'seller', 'platform')
MAX_SAFE_INTEGER = 2**53 - 1
MAX_JSON_DEPTH = 20
MAX_JSON_VALUES = 20_000
MAX_CANONICAL_BYTES = 256 * 1024
MAX_RAW_BYTES = 512 * 1024
CANONICAL_SIZE_ERROR = 'canonical JSON exceeds 256 KiB byte limit'
UTC_EPOCH = datetime(1970, 1, 1, tzinfo=timezone.utc)
REPORT_FIELDS = (
    'runId', 'status', 'route', 'agreement', 'wrapper', 'mandate', 'approval',
    'before', 'afterSettlement', 'payment', 'transaction',
)

TRANSACTION_FIELDS = (
    'txnId', 'contractId', 'contractHash', 'amount', 'fee', 'status', 'wrapper', 'entries', 'events',
)


class ReplayError(ValueError):
    """The replay evidence failed validation."""


def require(condition, path, reason):
    if not condition:
        raise ReplayError(f'{path}: {reason}')

def unique_object(items):
    value = {}
    for key, item in items:
        if key in value:
            raise ReplayError(f'JSON: duplicated property {key[:80]!r}')
        value[key] = item
    return value

def read_integer(token):
    require(len(token) - token.startswith('-') <= 16, 'JSON', 'integer outside the safe JSON range')
    value = int(token)
    require(abs(value) <= MAX_SAFE_INTEGER, 'JSON', 'integer outside the safe JSON range')
    return value

def reject_number(_token):
    raise ReplayError('JSON: expected an integer; floats and non-finite numbers are unsupported')


def check_raw_depth(raw):
    """Limit parser recursion by counting containers outside JSON string literals."""
    depth = 0
    in_string = escaped = False
    for byte in raw:
        if in_string:
            if escaped:
                escaped = False
            elif byte == ord('\\'):
                escaped = True
            elif byte == ord('"'):
                in_string = False
        elif byte == ord('"'):
            in_string = True
        elif byte in b'{[':
            depth += 1
            require(depth <= MAX_JSON_DEPTH, 'JSON', 'nesting exceeds 20 containers')
        elif byte in b'}]':
            depth = max(depth - 1, 0)


def read_json(path):
    try:
        with path.open('rb') as source:
            raw = source.read(MAX_RAW_BYTES + 1)
        require(len(raw) <= MAX_RAW_BYTES, 'JSON', 'raw file exceeds 512 KiB')
        check_raw_depth(raw)
        value = json.loads(
            raw.decode('utf-8'), object_pairs_hook=unique_object, parse_int=read_integer,
            parse_float=reject_number, parse_constant=reject_number,
        )
        canonical_bytes(value)
        return value
    except (OSError, ValueError, RecursionError) as error:
        raise ReplayError(f'{path}: {error}') from error


def check_json_shape(value):
    remaining_values = MAX_JSON_VALUES

    def visit(node, depth):
        nonlocal remaining_values
        require(remaining_values > 0, 'JSON', 'more than 20000 values')
        remaining_values -= 1

        if type(node) in (dict, list):
            depth += 1
            require(depth <= MAX_JSON_DEPTH, 'JSON', 'nesting exceeds 20 containers')
            require(len(node) <= remaining_values, 'JSON', 'more than 20000 values')
            if type(node) is dict:
                for key, child in node.items():
                    require(type(key) is str, 'JSON', 'object key must be a string')
                    require(len(key) <= MAX_CANONICAL_BYTES, 'JSON', CANONICAL_SIZE_ERROR)
                    visit(child, depth)
            else:
                for child in node:
                    visit(child, depth)
        elif type(node) is str:
            require(len(node) <= MAX_CANONICAL_BYTES, 'JSON', CANONICAL_SIZE_ERROR)
        elif type(node) is int:
            require(abs(node) <= MAX_SAFE_INTEGER, 'JSON', 'integer outside the safe JSON range')
        else:
            require(node is None or type(node) is bool, 'JSON', 'unsupported JSON value')

    visit(value, 0)


def canonical_bytes(value, *, sort_keys=True):
    check_json_shape(value)
    encoder = json.JSONEncoder(
        sort_keys=sort_keys, separators=(',', ':'), ensure_ascii=False, allow_nan=False,
    )
    output = bytearray()
    for chunk in encoder.iterencode(value):
        encoded = chunk.encode('utf-8')
        require(len(output) + len(encoded) <= MAX_CANONICAL_BYTES, 'JSON', CANONICAL_SIZE_ERROR)
        output.extend(encoded)
    return bytes(output)


def expect_object(value, fields, path, *, exact=True):
    require(type(value) is dict, path, 'expected an object')
    missing = set(fields) - value.keys()
    require(not missing, path, f'missing fields: {", ".join(sorted(missing))}')
    if exact:
        extra = value.keys() - set(fields)
        require(not extra, path, f'unexpected fields: {", ".join(sorted(extra))}')
    return value


def expect_text(value, path):
    require(type(value) is str and bool(value.strip()), path, 'expected non-empty text')
    return value


def expect_int(value, minimum, path):
    require(type(value) is int and minimum <= value <= MAX_SAFE_INTEGER, path, 'invalid integer')
    return value


def expect_equal(actual, expected, path):
    require(canonical_bytes(actual) == canonical_bytes(expected), path, 'does not match expected evidence')


def expect_timestamp(value, path, *, milliseconds=False):
    value = expect_text(value, path)
    fraction = r'\.[0-9]{3}' if milliseconds else r'(?:\.[0-9]{3})?'
    require(
        re.fullmatch(r'[0-9]{4}-[0-9]{2}-[0-9]{2}T[0-9]{2}:[0-9]{2}:[0-9]{2}' + fraction + 'Z', value),
        path, 'expected an ISO 8601 UTC timestamp',
    )
    try:
        return datetime.fromisoformat(value[:-1] + '+00:00')
    except ValueError as error:
        raise ReplayError(f'{path}: invalid UTC timestamp') from error

def check_hmac(tag, message, key, path):
    require(type(tag) is str and re.fullmatch(r'[a-f0-9]{64}', tag), path, 'invalid SHA-256 HMAC tag')
    expected = hmac.new(key.encode('utf-8'), message, hashlib.sha256).hexdigest()
    require(hmac.compare_digest(tag, expected), path, 'HMAC verification failed')

def verify_contract(wrapper, agreement, contract_keys):
    wrapper = expect_object(wrapper, ('body', 'hash', 'auth_tags'), 'settlement.wrapper', exact=False)
    body_path = 'settlement.wrapper.body'
    body = expect_object(wrapper['body'], ('schema', 'contract_id', 'offer', 'parties', 'agreement'), body_path, exact=False)
    expect_equal(body['schema'], CONTRACT_SCHEMA, f'{body_path}.schema')
    contract_id = expect_text(body['contract_id'], f'{body_path}.contract_id')
    offer = expect_object(body['offer'], ('total', 'currency'), f'{body_path}.offer', exact=False)
    amount = expect_int(offer['total'], 1, f'{body_path}.offer.total')
    currency = expect_text(offer['currency'], f'{body_path}.offer.currency')
    parties = expect_object(body['parties'], ('buyer', 'seller'), f'{body_path}.parties', exact=False)
    buyer = expect_text(parties['buyer'], f'{body_path}.parties.buyer')
    seller = expect_text(parties['seller'], f'{body_path}.parties.seller')
    binding = expect_object(body['agreement'], ('id', 'agreed_at'), f'{body_path}.agreement', exact=False)
    agreement_id = expect_text(binding['id'], f'{body_path}.agreement.id')
    agreed_at = expect_timestamp(binding['agreed_at'], f'{body_path}.agreement.agreed_at')
    contract_hash = hashlib.sha256(canonical_bytes(body)).hexdigest()
    expect_equal(wrapper['hash'], contract_hash, 'settlement.wrapper.hash')

    tags_path = 'settlement.wrapper.auth_tags'
    tags = expect_object(wrapper['auth_tags'], ('buyer', 'seller'), tags_path, exact=False)
    for role, actor in (('buyer', buyer), ('seller', seller)):
        key = expect_text(contract_keys.get(actor), f'keys.contract_keys.{role}')
        message = f'week13.synthetic-contract/v1:{role}:{contract_hash}'.encode('utf-8')
        check_hmac(tags[role], message, key, f'{tags_path}.{role}')

    expect_equal(agreement, {
        'agreementId': agreement_id, 'agreedAt': binding['agreed_at'], 'contractId': contract_id,
        'buyer': buyer, 'seller': seller, 'amount': amount, 'currency': currency,
    }, 'settlement.agreement')

    return contract_id, contract_hash, seller, amount, agreed_at

def verify_routing(report, contract_id, contract_hash, seller, amount, agreed_at):
    path = 'settlement.mandate'
    mandate = expect_object(report['mandate'], ('auto_limit', 'trusted', 'blocked'), path)
    limit = expect_int(mandate['auto_limit'], 0, f'{path}.auto_limit')
    for list_name in ('trusted', 'blocked'):
        sellers = mandate[list_name]
        require(type(sellers) is list, f'{path}.{list_name}', 'expected a seller list')
        for index, entry in enumerate(sellers):
            expect_text(entry, f'{path}.{list_name}[{index}]')

    require(seller not in mandate['blocked'], path, 'a blocked seller cannot settle')
    route = 'auto' if seller in mandate['trusted'] and amount <= limit else 'confirm'
    expect_equal(report['route'], route, 'settlement.route')
    if route == 'auto':
        expect_equal(report['approval'], None, 'settlement.approval')
        return route, agreed_at

    approval_path = 'settlement.approval'
    expected_approval = {
        'decision': 'yes', 'contractId': contract_id, 'contractHash': contract_hash,
        'amount': str(amount),
        # The producer hashes mandate fields in this insertion order.
        'mandateHash': hashlib.sha256(canonical_bytes({
            'auto_limit': limit, 'trusted': mandate['trusted'], 'blocked': mandate['blocked'],
        }, sort_keys=False)).hexdigest(),
    }
    approval = expect_object(report['approval'], (*expected_approval, 'decidedAt'), approval_path)
    for field, value in expected_approval.items():
        expect_equal(approval[field], value, f'{approval_path}.{field}')
    decided_at = expect_timestamp(approval['decidedAt'], f'{approval_path}.decidedAt', milliseconds=True)
    require(decided_at >= agreed_at, f'{approval_path}.decidedAt', 'approval predates the agreement')
    return route, decided_at


def rounded_fee(amount):
    whole, remainder = divmod(amount * 3, 100)
    return whole + int(remainder > 50 or (remainder == 50 and whole % 2 == 1))


def verify_event(event, event_type, contract_id, contract_hash, amount, fee, event_key, path, *, reverses=None):
    event = expect_object(event, ('eventId', 'eventType', 'payload'), path)
    event_id = expect_text(event['eventId'], f'{path}.eventId')
    try:
        uuid = UUID(event_id)
    except ValueError as error:
        raise ReplayError(f'{path}.eventId: expected a UUID') from error
    require(str(uuid) == event_id, f'{path}.eventId', 'expected a canonical UUID')
    expect_equal(event['eventType'], event_type, f'{path}.eventType')

    time_field = 'settled_at' if event_type == 'settled' else 'refunded_at'
    expected_payload = {
        'schema': EVENT_SCHEMA, 'event': event_type, 'contract_id': contract_id,
        'contract_hash': contract_hash, 'amount': amount, 'fee': fee,
    }
    if reverses is not None:
        expected_payload['reverses_event_id'] = reverses
    payload_path = f'{path}.payload'
    payload = expect_object(event['payload'], (*expected_payload, time_field, 'platform_auth_tag'), payload_path)
    signed = {field: value for field, value in payload.items() if field != 'platform_auth_tag'}
    check_hmac(payload['platform_auth_tag'], canonical_bytes(signed), event_key, f'{payload_path}.platform_auth_tag')
    for field, value in expected_payload.items():
        expect_equal(payload[field], value, f'{payload_path}.{field}')
    event_time = expect_int(payload[time_field], 0, f'{payload_path}.{time_field}')
    return event_id, event_time


def read_balances(report, field, phase):
    path = f'{phase}.{field}'
    balances = expect_object(report[field], ACCOUNTS, path)
    for account, balance in balances.items():
        require(type(balance) is str and re.fullmatch(r'0|-?[1-9][0-9]*', balance), f'{path}.{account}',
                'expected a decimal integer string')
    result = {account: int(balances[account]) for account in ACCOUNTS}
    require(sum(result.values()) == 0, path, 'ledger balances must sum to zero')
    return result


def ledger_rows(phase, moves):
    return [{'phase': phase, 'account': account, 'delta': str(moves[account])} for account in ACCOUNTS]


def verify_evidence(bundle, keys):
    keys = expect_object(keys, ('schema', 'contract_keys', 'event_hmac_key'), 'keys')
    expect_equal(keys['schema'], KEY_SCHEMA, 'keys.schema')
    contract_keys = expect_object(keys['contract_keys'], (), 'keys.contract_keys', exact=False)
    for party, key in contract_keys.items():
        expect_text(party, 'keys.contract_keys party ID')
        expect_text(key, 'keys.contract_keys secret')
    event_key = expect_text(keys['event_hmac_key'], 'keys.event_hmac_key')
    bundle_fields = ('schema', 'settlement', 'refund')
    bundle = expect_object(bundle, (*bundle_fields, 'bundle_auth_tag'), 'bundle')
    expect_equal(bundle['schema'], BUNDLE_SCHEMA, 'bundle.schema')
    unsigned = {field: bundle[field] for field in bundle_fields}
    bundle_message = f'{BUNDLE_SCHEMA}\n'.encode('utf-8') + canonical_bytes(unsigned)
    check_hmac(bundle['bundle_auth_tag'], bundle_message, event_key, 'bundle.bundle_auth_tag')

    settlement = expect_object(bundle['settlement'], REPORT_FIELDS, 'settlement')
    refund = expect_object(bundle['refund'], (*REPORT_FIELDS, 'afterRefund', 'restored'), 'refund')
    contract_id, contract_hash, seller, amount, agreed_at = verify_contract(
        settlement['wrapper'], settlement['agreement'], contract_keys,
    )
    route, authorized_at = verify_routing(settlement, contract_id, contract_hash, seller, amount, agreed_at)
    fee = rounded_fee(amount)
    before = read_balances(settlement, 'before', 'settlement')
    moves = {'user': -amount, 'seller': amount - fee, 'platform': fee}
    reversal = {account: -delta for account, delta in moves.items()}
    settled_balances = {account: before[account] + moves[account] for account in ACCOUNTS}
    refunded_balances = {account: settled_balances[account] + reversal[account] for account in ACCOUNTS}
    require(read_balances(settlement, 'afterSettlement', 'settlement') == settled_balances,
            'settlement.afterSettlement', 'does not match expected evidence')
    require(read_balances(refund, 'afterRefund', 'refund') == refunded_balances,
            'refund.afterRefund', 'does not match expected evidence')
    expect_equal(refund['restored'], True, 'refund.restored')
    require(refunded_balances == before, 'refund.afterRefund', 'original balances were not restored')

    for field in ('runId', 'route', 'agreement', 'wrapper', 'mandate', 'approval', 'before', 'afterSettlement', 'payment'):
        expect_equal(refund[field], settlement[field], f'refund.{field}')
    expect_equal(settlement['runId'], contract_id, 'settlement.runId')
    expect_equal(settlement['payment'], {'mode': 'simulation', 'status': 'paid', 'txnId': contract_id},
                 'settlement.payment')

    expected_rows = ledger_rows('settlement', moves)
    snapshots = {}
    for report, phase, status, count in ((settlement, 'settlement', 'settled', 1), (refund, 'refund', 'refunded', 2)):
        expect_equal(report['status'], status, f'{phase}.status')
        tx_path = f'{phase}.transaction'
        transaction = expect_object(report['transaction'], TRANSACTION_FIELDS, tx_path)
        expected_transaction = {
            'txnId': contract_id, 'contractId': contract_id, 'contractHash': contract_hash,
            'amount': str(amount), 'fee': str(fee), 'status': status, 'wrapper': settlement['wrapper'],
            'entries': expected_rows if count == 1 else expected_rows + ledger_rows('refund', reversal),
        }
        for field, value in expected_transaction.items():
            expect_equal(transaction[field], value, f'{tx_path}.{field}')
        events_path = f'{tx_path}.events'
        events = transaction['events']
        require(type(events) is list and len(events) == count, events_path, f'expected {count} event(s)')
        snapshots[phase] = events

    settlement_event = snapshots['settlement'][0]
    settled_event_id, settled_at = verify_event(
        settlement_event, 'settled', contract_id, contract_hash, amount, fee, event_key,
        'settlement.transaction.events[0]',
    )
    authorization_delay = authorized_at - UTC_EPOCH
    authorization_second = authorization_delay.days * 86400 + authorization_delay.seconds
    require(authorization_second <= settled_at, 'settlement.transaction.events[0].payload.settled_at',
            'settlement predates authorization')

    refund_events = snapshots['refund']
    expect_equal(refund_events[0], settlement_event, 'refund.transaction.events[0]')
    refund_path = 'refund.transaction.events[1]'
    refunded_event_id, refunded_at = verify_event(
        refund_events[1], 'refunded', contract_id, contract_hash, amount, fee, event_key,
        refund_path, reverses=settled_event_id,
    )
    require(refunded_event_id != settled_event_id, f'{refund_path}.eventId', 'duplicate event ID')
    require(refunded_at >= settled_at, f'{refund_path}.payload.refunded_at', 'refund predates settlement')

    return {
        'status': 'verified', 'txnId': contract_id, 'route': route,
        'settlementRows': 3, 'refundRows': 3, 'balancesRestored': True,
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('evidence', type=Path, help='versioned settlement and refund JSON bundle')
    parser.add_argument('--keys', required=True, type=Path, help='trusted synthetic replay key file')
    args = parser.parse_args()
    try:
        result = verify_evidence(read_json(args.evidence), read_json(args.keys))
    except (ValueError, RecursionError) as error:
        print(f'Replay failed: {error}', file=sys.stderr)
        return 1
    print(json.dumps(result, ensure_ascii=False, sort_keys=True))
    return 0


if __name__ == '__main__':
    sys.exit(main())
