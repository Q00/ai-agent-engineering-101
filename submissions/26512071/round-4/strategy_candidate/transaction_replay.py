"""Read-only independent replay oracle for human candidate evidence journals.
Pinned lecture EVENT shape, PARTIAL contract checks; not a live market adapter.
No wallets, network, signature creation or market state changes.
"""
import hashlib
import hmac
import json
import math
from pathlib import Path
import sqlite3

ZERO = '0' * 64
EVENT_FIELDS = {'schema','event','contract_id','contract_hash','amount','fee','settled_at','platform_auth_tag'}


def canonical(value):
    return json.dumps(value, sort_keys=True, separators=(',', ':'), ensure_ascii=False, allow_nan=False).encode('utf-8')


def parse(raw):
    def pairs(items):
        out = {}
        for k,v in items:
            if k in out:
                raise ValueError('duplicate JSON key')
            out[k] = v
        return out
    obj = json.loads(raw.decode('utf-8'), object_pairs_hook=pairs,
                     parse_constant=lambda x: (_ for _ in ()).throw(ValueError('nonfinite JSON')))
    canonical(obj)
    return obj


def validate(contract_raw, event_raw, key=None):
    """Check only contract fields actually demonstrated by W13, not a full schema."""
    contract, event = parse(contract_raw), parse(event_raw)
    body = contract['body']
    if body['schema'] != 'meshkit.transaction-contract/v1':
        raise ValueError('unsupported contract schema')
    digest = hashlib.sha256(canonical(body)).hexdigest()
    if contract['hash'] != digest:
        raise ValueError('contract hash mismatch')
    if not isinstance(body['contract_id'], str) or not body['contract_id'] or not body['parties']['seller']:
        raise ValueError('missing original contract identifier/seller')
    if set(event) != EVENT_FIELDS or event['schema'] != 'meshkit.transaction-event/v1' or event['event'] != 'settled':
        raise ValueError('unsupported event schema/shape')
    if (event['contract_id'],event['contract_hash']) != (body['contract_id'],digest):
        raise ValueError('event contract binding mismatch')
    for n in ('amount','fee'):
        if type(event[n]) is not int or event[n] < 0:
            raise ValueError('exact integer event amount/fee required by candidate subset')
    if type(body['offer']['total']) is not int or event['amount'] != body['offer']['total'] or event['fee'] > event['amount']:
        raise ValueError('amount/fee mismatch')
    ts=event['settled_at']
    if type(ts) not in (int,float) or not math.isfinite(ts) or ts < 0:
        raise ValueError('invalid occurrence time')
    tag=event['platform_auth_tag']
    if not isinstance(tag,str) or len(tag)!=64 or any(c not in '0123456789abcdef' for c in tag):
        raise ValueError('invalid platform auth tag')
    if key is not None:
        unsigned={k:v for k,v in event.items() if k!='platform_auth_tag'}
        expected=hmac.new(key,canonical(unsigned),hashlib.sha256).hexdigest()
        if not hmac.compare_digest(expected,tag):
            raise ValueError('shared-key authentication mismatch')
    return body, event


def replay(path, *, expected_head, key=None):
    """A caller-retained head is mandatory: local files alone cannot prove no rollback."""
    path=Path(path).resolve()
    if not path.is_file():
        raise ValueError('journal missing; explicit initialization required')
    db=sqlite3.connect(path.as_uri()+'?mode=ro', uri=True)
    try:
        rows=db.execute('SELECT seq,previous,record_hash,metadata,contract_raw,event_raw FROM evidence ORDER BY seq').fetchall()
    finally:
        db.close()
    return replay_rows(rows, expected_head=expected_head, key=key)


def replay_rows(rows, *, expected_head, key=None):
    head=ZERO; records=[]; sources={}; contracts={}; events={}; settled={}; units={}
    for index,(seq,previous,record_hash,metadata,c,e) in enumerate(rows,1):
        if seq!=index or previous!=head:
            raise ValueError('append order/chain mismatch')
        meta=parse(metadata)
        if set(meta)!={'kind','source_ref','unit','reason'} or not all(isinstance(meta[k],str) and meta[k] for k in meta):
            raise ValueError('invalid projection metadata')
        material=canonical({'seq':seq,'previous':previous,'metadata':meta,
                            'contract_sha256':hashlib.sha256(c).hexdigest(),
                            'event_sha256':hashlib.sha256(e).hexdigest()})
        calculated=hashlib.sha256(material).hexdigest()
        if calculated!=record_hash:
            raise ValueError('evidence content tamper')
        if meta['source_ref'] in sources:
            raise ValueError('duplicate source reference')
        sources[meta['source_ref']]=record_hash
        if meta['kind']=='settled_event':
            body,event=validate(c,e,key)
            cid=body['contract_id']; digest=event['contract_hash']
            if cid in contracts and contracts[cid]!=digest:
                raise ValueError('immutable contract ID collision')
            contracts[cid]=digest
            if cid in units and units[cid]!=meta['unit']:
                raise ValueError('unit mapping conflict')
            units[cid]=meta['unit']
            # W13 has NO event_id. Digest of canonical complete event is only a
            # local dedupe key. Different settled events for one contract are
            # ambiguous, never presumed multiple sales or a safe replacement.
            identity=hashlib.sha256(canonical(event)).hexdigest()
            if cid in settled and settled[cid]!=identity:
                raise ValueError('distinct settlement evidence for one contract; UNKNOWN reconciliation required')
            settled[cid]=identity; events[identity]=event
        elif meta['kind']=='unknown_observation':
            if c or not e:
                raise ValueError('unknown observation cannot invent a contract')
        else:
            raise ValueError('unknown record kind')
        records.append({'seq':seq,'metadata':meta,'contract_raw':c,'event_raw':e,'record_hash':record_hash})
        head=record_hash
    if head!=expected_head:
        raise ValueError('trusted head mismatch: possible rollback/truncation')
    return {'head':head,'records':records,'settled_count':len(events),
            'unknown_count':sum(r['metadata']['kind']=='unknown_observation' for r in records),
            'authentication':'HMAC_SHARED_KEY_AUTHENTICATED_NOT_NONREPUDIATION' if key is not None and events else 'NOT_VERIFIED',
            'contract_validation':'PARTIAL_LECTURE_CONSUMER_FIELDS_ONLY',
            'live_market_linkage_verified':False}


if __name__ == '__main__':
    import argparse
    import base64
    parser=argparse.ArgumentParser(description='Read-only candidate evidence replay; does not query chain or market')
    parser.add_argument('journal')
    parser.add_argument('--expected-head',required=True)
    args=parser.parse_args()
    value=replay(args.journal,expected_head=args.expected_head)
    # Export is byte-preserving and explicitly raw, not rewritten wire objects.
    for row in value['records']:
        row['contract_raw_base64']=base64.b64encode(row.pop('contract_raw')).decode('ascii')
        row['event_raw_base64']=base64.b64encode(row.pop('event_raw')).decode('ascii')
    print(canonical(value).decode('utf-8'))
