"""OFFLINE human reference. LOCAL schema, not official MeshKit. No wallet/RPC/signing."""
import hashlib
import json


def canonical(value):
    return json.dumps(value, sort_keys=True, separators=(',', ':'), allow_nan=False).encode()


def digest(value):
    return hashlib.sha256(canonical(value)).hexdigest()


def outcome(disposition, reason, **kwargs):
    return dict(disposition=disposition, reason=reason, refund_authorized=False, **kwargs)


def positive(value):
    return type(value) is int and value > 0


def evaluate(bundle, verifier=None):
    if verifier is None:
        return outcome('needs_review', 'missing_authentic_verifier')
    try:
        docs = {}
        for kind in ('contract', 'receipt', 'payment'):
            if kind not in bundle:
                return outcome('needs_review', 'missing_' + kind + '_proof')
            if verifier(kind, bundle[kind]) is not True:
                return outcome('reject', 'invalid_' + kind + '_proof')
            docs[kind] = bundle[kind]['body']
        c, r, p = (docs[k] for k in ('contract', 'receipt', 'payment'))
        if not all(positive(value) for value in (c['chain_id'], r['chain_id'], p['chain_id'], bundle['expected_chain_id'], p['value_wei'])):
            return outcome('needs_review', 'invalid_exact_integer')
        fields = ('shop', 'payer', 'order', 'unit', 'sku', 'currency', 'chain_id', 'amount_wei', 'authority')
        if any(not c[k] or c[k] != r[k] for k in fields):
            return outcome('reject', 'contract_receipt_binding_mismatch')
        if r['contract_hash'] != digest(c):
            return outcome('reject', 'contract_hash_mismatch')
        if c['shop'] != bundle['own_shop'] or c['chain_id'] != bundle['expected_chain_id']:
            return outcome('reject', 'wrong_shop_or_chain')
        if r['status'] != 'settled' or p['success'] is not True or p['final'] is not True:
            return outcome('needs_review', 'payment_not_final_success')
        if (p['tx_hash'], p['sender'], p['to'], p['value_wei'], p['chain_id'], p['calldata_hash']) != (r['payment_tx'], c['payer'], c['shop'], c['amount_wei'], c['chain_id'], c['payment_calldata_hash']):
            return outcome('reject', 'payment_binding_mismatch')
        if bundle.get('refund_to', c['payer']) != c['payer']:
            return outcome('reject', 'alternate_refund_destination')
        policy = bundle.get('policy')
        if not policy or not policy.get('id') or not positive(policy.get('proposal_limit_wei')):
            return outcome('needs_review', 'missing_explicit_proposal_policy')
        amount = bundle['requested_wei']
        if not all(positive(v) for v in (amount, c['amount_wei'], c['remedy_limit_wei'])):
            return outcome('needs_review', 'invalid_amount_or_sale_terms')
        if c['remedy'] != 'verified_defect' or bundle['now'] > c['warranty_until']:
            return outcome('needs_review', 'sale_terms_require_review')
        broken = bundle.get('broken')
        if not broken:
            return outcome('needs_review', 'missing_defect_proof_not_fraud')
        if verifier('broken', broken) is not True:
            return outcome('needs_review', 'unverified_defect')
        b = broken['body']
        if any(b[k] != v for k, v in [('unit', c['unit']), ('order', c['order']), ('payment_tx', r['payment_tx']), ('chain_id', c['chain_id']), ('kind', 'broken')]) or not (p['settled_at'] <= b['observed_at'] <= bundle['now'] <= c['warranty_until']):
            return outcome('needs_review', 'defect_binding_or_time_mismatch')
        limit = min(c['amount_wei'], c['remedy_limit_wei'], policy['proposal_limit_wei'])
        if amount > limit:
            return outcome('needs_review', 'amount_exceeds_eligible_limit')
        authority = digest({'chain_id': c['chain_id'], 'payment_tx': r['payment_tx'], 'shop': c['shop']})
        proposal = dict(authority=authority, contract_id=bundle['contract']['id'], contract_hash=digest(c), payment_tx=r['payment_tx'], chain_id=c['chain_id'], sender=c['shop'], to=c['payer'], value_wei=amount, data='0x', eligible_total_wei=limit)
        context = dict(source_handles={k: bundle[k]['id'] for k in ('contract', 'receipt', 'payment', 'broken')}, verified_facts=['signed_contract', 'settled_receipt', 'final_exact_payment', 'exact_unit_broken_event'], missing_proof=['human_approval', 'signed_refund_intent', 'refund_chain_confirmation'], policy_id=policy['id'])
        return outcome('eligible_proposal', 'approval_required_no_execution', proposal=proposal, evidence_context=context)
    except Exception:
        return outcome('needs_review', 'malformed_or_verifier_unavailable')
