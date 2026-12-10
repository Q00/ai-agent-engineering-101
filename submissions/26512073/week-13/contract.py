"""Student mock contract wrapper compatible with the W13 payment mock's fields.

Demo shared HMAC keys authenticate lab records; they are public fixtures, not API
credentials, private keys, digital signatures or proof of non-repudiation.
"""
import hashlib
import hmac

from course_support.mock_payment import canonical, digest

DEMO_KEYS = {'buyer': b'week13-public-buyer-demo',
             'seller': b'week13-public-seller-demo'}


def validate_body(body):
    if body.get('schema') != 'meshkit.transaction-contract/v1':
        raise ValueError('Unsupported contract schema')
    if not isinstance(body.get('contract_id'), str) or not body['contract_id']:
        raise ValueError('Contract ID is required')
    parties = body.get('parties', {})
    if not all(isinstance(parties.get(role), str) and parties[role] for role in DEMO_KEYS):
        raise ValueError('Buyer and seller identities are required')
    offer = body.get('offer', {})
    if (not isinstance(offer.get('item'), str) or not offer['item'] or
        offer.get('currency') != 'mock credits'):
        raise ValueError('An item and explicit mock currency are required')
    for field in ('quantity', 'unit_price', 'total'):
        if type(offer.get(field)) is not int or offer[field] <= 0:
            raise ValueError('Offer amounts and quantity must be positive integers')
    if offer['quantity'] * offer['unit_price'] != offer['total']:
        raise ValueError('Offer total does not match quantity times unit price')


def make_body(scenario, contract_id):
    quantity = scenario['quantity']
    if type(quantity) is not int or quantity <= 0 or scenario['total'] % quantity:
        raise ValueError('This example needs an integer unit price')
    body = {'schema': 'meshkit.transaction-contract/v1',
            'contract_id': contract_id,
            'parties': {'buyer': scenario['buyer'], 'seller': scenario['seller']},
            'offer': {'item': scenario['item'], 'quantity': quantity,
                      'unit_price': scenario['total'] // quantity,
                      'total': scenario['total'], 'currency': scenario['unit']}}
    validate_body(body)
    return body


def seal(body, *, accepted=False):
    if accepted is not True:
        raise ValueError('Record buyer acceptance before sealing the mock agreement')
    validate_body(body)
    # Round-trip canonical bytes so callers cannot mutate the agreed body by alias.
    import json
    body = json.loads(canonical(body))
    tags = {role: hmac.new(key, canonical(body), hashlib.sha256).hexdigest()
            for role, key in DEMO_KEYS.items()}
    return {'body': body, 'hash': digest(body), 'auth_tags': tags}


def verify(wrapper):
    body = wrapper['body']
    validate_body(body)
    if not hmac.compare_digest(digest(body), wrapper['hash']):
        raise ValueError('Contract hash mismatch')
    for role, key in DEMO_KEYS.items():
        expected = hmac.new(key, canonical(body), hashlib.sha256).hexdigest()
        if not hmac.compare_digest(expected, wrapper.get('auth_tags', {}).get(role, '')):
            raise ValueError('Contract demo authentication failed for ' + role)
    return body
