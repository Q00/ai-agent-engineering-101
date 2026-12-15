"""Verify a checkout against the current reservation without releasing its contents."""
import hashlib
import hmac


def verify(token, unit, entry, address, decode):
    if not isinstance(token, str) or not token or not isinstance(entry, dict):
        raise ValueError('missing signed checkout')
    digest = '0x' + hashlib.sha256(token.encode()).hexdigest()
    expected = entry.get('digest')
    if not isinstance(expected, str) or not hmac.compare_digest(digest, expected):
        raise ValueError('checkout differs from the committed signature')
    owner = entry.get('payee')
    if not isinstance(owner, str) or owner.lower() != address.lower():
        raise ValueError('checkout payee mismatch')
    payload = decode(token, address)
    if not isinstance(payload, dict) or (
        payload.get('unit'), payload.get('item'), payload.get('claim'), payload.get('price')
    ) != (unit, entry.get('sku'), entry.get('grade'), entry.get('price')):
        raise ValueError('invalid checkout signature or terms')
    return digest
