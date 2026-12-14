"""Read the 117 strategy ledger. This phase cannot modify flags or markers."""
from hashlib import sha256
import json
from pathlib import Path

LEDGER = 'strategy-flags.json'
MARKERS = {
    'price_follow_107': ('owner-price-as-cap.json',),
    'clearance_109': ('clearance-109.json',),
    'loyal_113': ('loyal-discount-113.json',),
    'refund_reply_111': ('refund-reply-111.json',),
    'long_restock_114': ('long-restock-114.json',),
    'rice_requote_116': ('rice-requote-116.json', 'rice-requote-unit-116.json'),
    'card_110': ('card-copy-110.json',),
    'fish_category_118': ('fish-category-118.json',),
}
LOCKED = frozenset(('refund_reply_111','long_restock_114','rice_requote_116','card_110'))


def markers(root, flag):
    fingerprints = {}
    for marker in MARKERS[flag]:
        try:
            fingerprints[marker] = sha256((root/marker).read_bytes()).hexdigest()
        except FileNotFoundError:
            fingerprints[marker] = None
    return fingerprints


def load(root):
    try:
        data = json.loads((root/LEDGER).read_bytes())
    except FileNotFoundError:
        return {}, 'absent'
    except (OSError, ValueError):
        return {}, 'invalid'
    if not isinstance(data,dict) or data.get('version') != 1 or not isinstance(data.get('flags'),dict):
        return {}, 'invalid'
    return data['flags'], 'loaded'


def resolve(root, flag, member=None):
    fingerprints = markers(root,flag)
    key = member or MARKERS[flag][0]
    fallback = fingerprints[key] is not None
    values, status = load(root)
    if status != 'loaded':
        return fallback,status
    row = values.get(flag)
    if (not isinstance(row,dict) or type(row.get('on')) is not bool
            or (flag in LOCKED and row.get('locked') is not True)):
        return fallback,'invalid'
    if row.get('marker_sha256') != fingerprints:
        return fallback,'marker_diverged'
    if flag in LOCKED and row['on'] != (fingerprints[MARKERS[flag][0]] is not None):
        return fallback,'locked_diverged'
    if member and len(fingerprints)>1:
        return row['on'] and fallback,'ledger'
    return row['on'],'ledger'


def enabled(root, flag, member=None):
    return resolve(root,flag,member)[0]


def run(args, kit):
    root = Path('state')
    results = {}
    for flag in MARKERS:
        on, source = resolve(root,flag)
        results[flag] = {'on':on,'source':source,'locked':flag in LOCKED}
    return {'autonomous':False,'flags':results,
            'needs_owner_alert':any(row['source'].endswith('diverged') or row['source']=='invalid'
                                    for row in results.values())}
