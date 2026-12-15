"""Offline native-value EVM evidence verifier; no RPC calls or signing.
Trust boundary: expected identity/chain/terms/anchor and RPC source MUST be
supplied by an authenticated adapter, never a customer message. RPC snapshot
is trusted testimony, not a locally verified consensus/inclusion proof.
"""
import hashlib
import json
import re
from eth_account import Account
from eth_account._utils.legacy_transactions import Transaction
from eth_account.typed_transactions import TypedTransaction
from eth_utils import keccak
from hexbytes import HexBytes


def normalize_rpc(*, transaction, receipt, canonical_block, finalized_block,
                  head, chain_id, observed_at, rpc_source):
    """Reconstruct existing legacy signed bytes from v/r/s; NEVER sign/create keys.
    This adapter currently supports type-0 only. canonical_block must be a fresh
    eth_getBlockByNumber(receipt.blockNumber), NOT merely getBlockByHash.
    All original RPC bytes/provenance must be retained outside this projection.
    """
    import rlp
    def quantity(value):
        if not isinstance(value,str) or not re.fullmatch(r'0x(?:0|[1-9a-fA-F][0-9a-fA-F]*)',value):
            raise ValueError('exact RPC hexadecimal quantity required')
        return int(value,16)
    if quantity(transaction['type'])!=0:
        raise ValueError('RPC reconstruction supports only legacy signed transactions')
    fields={name:quantity(transaction[name]) for name in ('nonce','gasPrice','gas','value','v','r','s')}
    fields['to']=bytes(HexBytes(transaction['to']))
    fields['data']=bytes(HexBytes(transaction['input']))
    raw=rlp.encode(Transaction.from_dict(fields))
    if '0x'+keccak(raw).hex()!=transaction['hash']:
        raise ValueError('reconstructed signed transaction hash mismatch')
    projected_receipt=None if receipt is None else {
        **{k:receipt[k] for k in ('transactionHash','from','to','blockHash')},
        'blockNumber':quantity(receipt['blockNumber']),'status':quantity(receipt['status'])}
    return {'raw_transaction':'0x'+raw.hex(),'chain_id':quantity(chain_id),
            'rpc_source':rpc_source,'observed_at':observed_at,
            'transaction_hash':transaction['hash'],'receipt':projected_receipt,
            'canonical_block':{'number':quantity(canonical_block['number']),'hash':canonical_block['hash']},
            'head_number':quantity(head),'finalized_number':quantity(finalized_block['number'])}


def verify_chain(proof, expected):
    result={'status':'UNKNOWN','settlement_verified':False,
            'signature_authority_verified':False,'missing':[],
            'assurance':'SIGNED_TRANSACTION_PLUS_TRUSTED_RPC_SNAPSHOT_NOT_CONSENSUS_PROOF',
            'proves_human_identity_or_delivery':False}
    missing=result['missing']
    try:
        def integer(x):
            if type(x) is not int or x<0:
                raise ValueError('nonnegative exact integer required')
            return x
        def address(x):
            if not isinstance(x,str) or not re.fullmatch(r'0x[0-9a-fA-F]{40}',x):
                raise ValueError('invalid explicit address')
            return x.lower()
        raw=HexBytes(proof['raw_transaction'])
        signer=Account.recover_transaction(raw)
        txhash='0x'+keccak(raw).hex()
        if raw[0] in (1,2):
            tx=TypedTransaction.from_bytes(raw).as_dict()
            chain=integer(tx['chainId'])
        elif raw[0]>=0xc0:
            tx=Transaction.from_bytes(raw).as_dict()
            v=integer(tx['v'])
            if v<35:
                raise ValueError('unprotected legacy transaction')
            chain=(v-35)//2
        else:
            raise ValueError('unsupported signed transaction type')
        data='0x'+bytes(tx['data']).hex()
        recipient='0x'+bytes(tx['to']).hex()
        if address(signer)!=address(expected['signer']):
            missing.append('wrong_signature_authority')
        else:
            result['signature_authority_verified']=True
        predicates={
            'chain_id':chain==integer(expected['chain_id'])==integer(proof['chain_id']),
            'transaction_hash':txhash==proof['transaction_hash'],
            'recipient':address(recipient)==address(expected['to']),
            'value_wei':integer(tx['value'])==integer(expected['value_wei']),
            'data':data==expected['data'],
            'trusted_rpc_source':bool(expected['trusted_rpc_source']) and proof['rpc_source']==expected['trusted_rpc_source'],
            'fresh_snapshot':0<=integer(expected['as_of'])-integer(proof['observed_at'])<=integer(expected['max_age']),
        }
        receipt=proof.get('receipt')
        if receipt is None:
            missing.append('missing_receipt_pending')
        else:
            predicates.update({
                'receipt_transaction':receipt['transactionHash']==txhash,
                'receipt_success':type(receipt['status']) is int and receipt['status']==1,
                'receipt_sender':address(receipt['from'])==address(signer),
                'receipt_recipient':address(receipt['to'])==address(recipient),
                'canonical_block':receipt['blockHash']==proof['canonical_block']['hash'] and integer(receipt['blockNumber'])==integer(proof['canonical_block']['number']),
                'confirmations':integer(proof['head_number'])-integer(receipt['blockNumber'])+1>=max(1,integer(expected['minimum_confirmations'])),
                'finality':integer(receipt['blockNumber'])<=integer(proof['finalized_number'])<=integer(proof['head_number']),
            })
        # Only the explicit direct-calldata anchor subset is implemented.
        # Token transfers, logs, market receipt/checkout joins need an authentic
        # protocol adapter. Do not infer an anchor from tx hash or similar time.
        digest=expected.get('contract_hash')
        checkout=expected.get('checkout_hash_hex')
        anchor_kind=None
        if isinstance(digest,str) and re.fullmatch('[0-9a-f]{64}',digest):
            predicates['contract_anchor']=data=='0x'+digest
            anchor_kind='CONTRACT'
        elif isinstance(checkout,str) and re.fullmatch('[0-9a-f]{64}',checkout):
            predicates['checkout_anchor']=data=='0x'+checkout
            anchor_kind='CHECKOUT'
        else:
            missing.append('missing_contract_anchor')
        result['predicates']=predicates
        missing.extend(k for k,v in predicates.items() if not v)
        result['transaction_hash']=txhash
        result['signer']=signer
        result['evidence_digest']=hashlib.sha256(json.dumps(proof,sort_keys=True,separators=(',',':'),allow_nan=False).encode()).hexdigest()
        if not missing:
            result['status']='VERIFIED_NATIVE_TRANSFER_'+anchor_kind+'_ANCHOR'
            # Payment/anchor is NOT delivery or market settlement. A separate
            # exact authenticated market-result/checkout join remains mandatory.
            result['missing_market_settlement_binding']=True
    except (ValueError,TypeError,KeyError,IndexError,AttributeError) as exc:
        missing.append('malformed_or_unsupported:'+type(exc).__name__)
    return result
