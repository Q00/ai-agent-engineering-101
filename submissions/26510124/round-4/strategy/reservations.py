"""Read-only reservation locks and accounting checks, never a market tool.

An issued signature cannot be revoked by deleting a local file or waiting.
The owner permits releasing verified unpaid holds, preserving every issued JWT
in an archive. Unknown payments/signatures still lock the affected stock.
Only a complete market ledger plus exact wallet/stock reconciliation can let the
other units trade. Incoming money without a matching settlement stays unresolved.
"""
import base64
import hashlib
import json
from pathlib import Path

from strategy.bootstrap import read_json
from strategy.economy import natural
from strategy.released_checkouts import archive, all_records

RESERVATION_ERROR = 'reconciliation: financial history requires order reconciliation: reservations.json'
LOCKED_UNIT = 'Checkout blocked: unit has an existing reservation; do not issue another checkout.'
LOCKED_REQUEST = 'Checkout blocked: request already has a reservation.'
LOCKED_TEMPORARY = 'Unit temporarily held for another customer; wait for expiry'


def locks(root):
    path = Path(root)/'state/shop/reservations.json'
    if not path.exists(): return {}
    result = read_json(path)
    if not isinstance(result, dict) or any(not isinstance(k, str) or not k or not isinstance(v, dict)
                                         for k,v in result.items()):
        raise ValueError('Invalid reservation state; never treat it as empty')
    return result


def checkout_lock_problem(root, args):
    try:
        records = locks(root)
        if args.get('unit_id') in records:
            return LOCKED_UNIT
        if any(v.get('order_id') == args.get('order_id') for v in records.values()):
            return LOCKED_REQUEST
        if any(r['record'].get('order_id')==args.get('order_id') for r in archive(root).values()):
            return LOCKED_REQUEST
    except (OSError, ValueError, TypeError):
        return 'Checkout blocked: reservation state is unreadable; reconcile it first.'
    return None


def overlay(root, data, verified=None):
    """Even if accounting fails, locked stock must never be offered as available."""
    try:
        active = locks(root)
        records={r['unit_id']:r['record'] for r in archive(root).values()} | active
        if not records:
            data.pop('reservations', None)
            return data
        for unit in data.get('units', []):
            if unit['id'] in active or (unit['id'] in records and (verified or {}).get(unit['id'])!='released_unpaid'):
                unit['available'] = False
                unit['reservation_status'] = (verified or {}).get(unit['id'], 'reserved_unreconciled')
        data['reservations'] = [{'unit_id': uid, 'sku': rec.get('sku'),
                                'status': (verified or {}).get(uid, 'reserved_unreconciled')}
                               for uid,rec in records.items()]
    except (OSError, ValueError, TypeError, KeyError):
        for unit in data.get('units', []):
            if isinstance(unit, dict): unit['available'] = False
        data.setdefault('errors', []).append('reservations: unreadable; stock locked')
    return data


def accounting(root, saved, identity):
    """Validate issued JWTs and public, market-confirmed sales; raises on ambiguity.

    The caller must additionally reconcile outgoing receipts, wallet balance,
    nonces, inventory and every wallet invocation. This is not a standalone proof.
    No private/sealed settlement is inferred without its authenticated evidence.
    """
    active = locks(root); issued=all_records(root,active)
    records={uid:rec for uid,rec in issued}
    if not records: return {'records': {}, 'issued':[], 'states': {}, 'sales': [], 'income': 0, 'sold': set()}
    # Official local verifier checks EIP-191 bytes, without loading a private key.
    from local_support import load_kit
    verifier = load_kit().mk.jwt_payload
    by_hash, urls, tasks = {}, set(), set()
    for uid,rec in issued:
        if rec.get('state') not in ('reserved', 'sold'): raise ValueError('Unfinished reservation')
        payload = verifier(rec.get('checkout_jwt'), identity['wallet'])
        if not isinstance(payload, dict) or payload != rec.get('payload'):
            raise ValueError('Unverified checkout signature/payload')
        for field, value in {'unit':uid,'shop':identity['shop'],'item':rec['sku'],
                'task':rec['order_id'],'price':rec['price'],'claim':rec['claim'],
                'warranty_hours':rec['warranty_hours'],'currency':'credits'}.items():
            if payload.get(field) != value: raise ValueError('Checkout differs from reservation')
        natural(payload['price'],1); natural(payload['warranty_hours'])
        if (payload['warranty_hours']>72 or payload['claim'] not in ('A','B','C')
                or not isinstance(payload.get('shop_url'),str) or not payload['shop_url'].startswith('https://')
                or not isinstance(rec.get('at'),(int,float)) or not 0 <= rec['at'] <= saved['observed_at']
                or not isinstance(rec['order_id'],str) or rec['order_id'] in tasks):
            raise ValueError('Invalid reservation terms/time/task')
        digest=base64.urlsafe_b64encode(hashlib.sha256(rec['checkout_jwt'].encode()).digest()).rstrip(b'=').decode()
        if digest in by_hash: raise ValueError('Duplicate checkout')
        by_hash[digest]=(uid,rec);tasks.add(rec['order_id']);urls.add(payload['shop_url'].rstrip('/'))
    ledger=saved['raw']['ledger']
    if (saved.get('reconciliation',{}).get('ledger_complete') is not True or not isinstance(ledger,list)
            or not ledger or [r.get('seq') for r in ledger]!=list(range(1,len(ledger)+1))):
        raise ValueError('Complete contiguous ledger required')
    states={uid:'reserved_unpaid' if uid in active else 'released_unpaid' for uid in records}
    sales=[];sold=set();orders=set();transfers=set();income=0;by_order={};broken=[]
    chain=saved['raw']['chain']
    for row in ledger:
        if row.get('round')!=4: continue
        d=row.get('data',{})
        if not isinstance(d,dict): raise ValueError('Invalid ledger entry')
        ours=(str(d.get('shop','')).rstrip('/') in urls or d.get('shop')==identity['shop'])
        if not ours: continue
        if row['kind']=='broken':
            # The market only records that sold goods broke; it moves no money (wholesale card). It is our debt
            # only when the signed checkout promised a warranty. A break of a sale we verified above, sold with
            # no warranty and not refunded, changes no balance; every other break still stops for a person.
            sale=by_order.get(d.get('order'))
            if (not sale or d.get('sealed') or d.get('unit')!=sale['unit_id'] or d.get('item')!=sale['sku']
                    or sale['warranty_hours']!=0 or d.get('warranty_hours')!=0 or d.get('refunded')!=0
                    or type(d.get('hours_after_sale')) not in (int,float) or d['hours_after_sale']<0):
                raise ValueError('Broken purchase requires service reconciliation')
            broken.append({'receipt_id':str(row['seq']),'order':d['order'],'unit_id':sale['unit_id'],'sku':sale['sku'],
                           'at':row['ts'],'hours_after_sale':d['hours_after_sale'],'warranty_hours':0,'owed':0})
            continue
        if row['kind']!='settle': continue
        pair=by_hash.get(d.get('checkout_hash'))
        if not pair or d.get('sealed'): raise ValueError('Unknown or sealed sale requires full evidence')
        uid,rec=pair
        if (uid in sold or d.get('unit')!=uid or d.get('sku')!=rec['sku'] or d.get('item')!=rec['sku']
                or d.get('amount')!=rec['price'] or d.get('claim')!=rec['claim']
                or d.get('warranty_hours')!=rec['warranty_hours']
                or not isinstance(d.get('order'),str) or d['order'] in orders):
            raise ValueError('Settlement differs from issued checkout')
        price=natural(d['amount'],1)
        fee=price*natural(chain['market_fee_bps'])//10000+natural(chain['network_fee_credits'])//2
        if (d.get('shop_fee')!=fee or d.get('buyer_fee')!=fee
                or d.get('market_fee')!=2*(price*chain['market_fee_bps']//10000) or price<fee):
            raise ValueError('Unverified settlement fees')
        for key in ('tx_hash','fee_tx_hash'):
            tx=d.get(key)
            if (not isinstance(tx,str) or len(tx)!=66 or not tx.startswith('0x') or tx in transfers
                    or any(c not in '0123456789abcdefABCDEF' for c in tx[2:])):
                raise ValueError('Unverified/reused settlement transfer')
            transfers.add(tx)
        # The authenticated market settlement confirms both transfers; the caller
        # checks total exact proceeds against an independent wallet RPC snapshot.
        income+=price-fee;sold.add(uid);orders.add(d['order']);states[uid]='settled'
        by_order[d['order']]={'unit_id':uid,'sku':rec['sku'],'warranty_hours':rec['warranty_hours']}
        sales.append({'status':'settled','receipt_id':str(row['seq']),'sku':rec['sku'],'units':1,
                      'at':row['ts'],'unit_id':uid,'price':price,'net_received':price-fee})
    if any(rec.get('state')=='sold' and uid not in sold for uid,rec in issued):
        raise ValueError('Sold claim lacks market settlement')
    return {'records':records,'issued':issued,'states':states,'sales':sales,'income':income,'sold':sold,
            'broken':broken}
