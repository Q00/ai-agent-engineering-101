"""Read-only verification/reconstruction of this student mock mini-app log.

Does not call the app's settlement/refund writers. Public demo authentication
provides reproducible lab checks, not unforgeable identity or non-repudiation.
"""
import argparse
import hashlib
import hmac
import json
from pathlib import Path

from contract import DEMO_KEYS
from course_support.mock_payment import PLATFORM_SECRET, FEE_RATE


def canonical(value):
    return json.dumps(value,sort_keys=True,separators=(',',':'),ensure_ascii=False).encode('utf-8')


def fingerprint(value):
    return hashlib.sha256(canonical(value)).hexdigest()


def require(condition, message):
    if not condition:raise ValueError(message)


def check_event(event,kind,contract):
    unsigned=dict(event);tag=unsigned.pop('platform_auth_tag',None)
    require(isinstance(tag,str) and hmac.compare_digest(tag,hmac.new(PLATFORM_SECRET,canonical(unsigned),hashlib.sha256).hexdigest()),'Event HMAC does not verify')
    require(event.get('schema')=='meshkit.transaction-event/v1' and event.get('event')==kind,'Wrong event schema/type')
    require(event.get('contract_id')==contract['body']['contract_id'] and event.get('contract_hash')==contract['hash'],'Event refers to a different contract')
    require(event.get('amount')==contract['body']['offer']['total'],'Event amount differs from agreement')
    require(event.get('fee')==round(event['amount']*FEE_RATE),'Event fee differs from the published mock policy')


def verify_log(path):
    raw=Path(path).read_bytes()
    require(bool(raw) and raw.endswith(b'\n'),'Log is empty or ends with an incomplete entry; preserve it for review')
    records=[json.loads(line) for line in raw.decode('utf-8').splitlines()]
    require(records[0].get('event')=='session_started','Missing session header')
    session=records[0]['data'];cid=records[0]['contract_id']
    previous=None;state='new';messages=[];contract=None;agreement=None;route=None
    receipt=None;refund_receipt=None;entries=[];approved=False;settling=False;refunding=False
    baseline=session['balances_before'];balances=dict(baseline)
    require(baseline=={'user':0,'seller':0,'platform':0},'This isolated lab must start with zero balance changes')
    for index,entry in enumerate(records,1):
        unsigned=dict(entry);claim=unsigned.pop('entry_hash',None)
        require(entry.get('sequence')==index and entry.get('previous_hash')==previous,'Entry order/hash link is broken')
        require(claim==fingerprint(unsigned),'Entry hash is invalid')
        require(entry.get('contract_id')==cid,'Mixed contract IDs in one record')
        previous=claim;kind=entry['event'];data=entry['data']
        if kind=='negotiation_message':messages.append(data)
        elif kind=='agreement':
            require(state=='offered' and agreement is None,'Agreement is out of order')
            require(data['messages']==messages and messages[-1]['role']=='buyer' and data['text']==messages[-1]['text'],'Agreement does not match the recorded buyer acceptance')
            agreement=data
        elif kind=='contract':
            require(agreement is not None and contract is None,'Contract missing agreement or duplicated')
            body=data['body'];offer=body['offer'];scenario=session['scenario']
            require(body['schema']=='meshkit.transaction-contract/v1' and body['contract_id']==cid,'Wrong contract schema/ID')
            require(body['parties']=={'buyer':scenario['buyer'],'seller':scenario['seller']},'Contract parties differ from the scenario')
            require(offer=={'item':scenario['item'],'quantity':scenario['quantity'],'total':scenario['total'],
                           'unit_price':scenario['total']//scenario['quantity'],'currency':scenario['unit']},'Contract offer differs from the selected scenario')
            require(type(offer['total']) is int and offer['total']>0 and offer['quantity']*offer['unit_price']==offer['total'],'Invalid contract economics')
            require(data['hash']==fingerprint(body),'Contract hash mismatch')
            for role,key in DEMO_KEYS.items():
                tag=data.get('auth_tags',{}).get(role)
                require(isinstance(tag,str) and hmac.compare_digest(tag,hmac.new(key,canonical(body),hashlib.sha256).hexdigest()),'Contract authentication failed for '+role)
            contract=data
        elif kind=='routing_decision':
            require(contract is not None and route is None and state=='agreed','Routing out of order or duplicated')
            mandate=session['mandate'];seller=contract['body']['parties']['seller'];amount=contract['body']['offer']['total']
            expected='reject' if seller in mandate['blocked'] else 'auto' if amount<=mandate['auto_limit'] and seller in mandate['trusted'] else 'confirm'
            require(data['decision']==expected and data['mandate']==mandate and data['contract_hash']==contract['hash'],'Routing does not follow the recorded mandate')
            route=expected
        elif kind=='payment_confirmation':
            require(route=='confirm' and state=='awaiting_confirmation','Unexpected payment confirmation')
            require(type(data['approved']) is bool,'Approval must be explicit boolean')
            approved=data['approved']
        elif kind=='settlement_started':
            require(state in ('agreed','awaiting_confirmation') and (route=='auto' or route=='confirm' and approved),'Payment not authorized')
            require(not settling and receipt is None and data['balances_before']==balances and data['contract_hash']==contract['hash'],'Invalid/duplicate settlement start')
            settling=True
        elif kind=='refund_started':
            require(state=='settled' and receipt is not None and not refunding,'Refund requires one completed payment')
            require(data['contract_hash']==contract['hash'],'Refund changed the contract reference')
            refunding=True
        elif kind in ('settlement_ledger','refund_ledger'):
            is_refund=kind=='refund_ledger'
            require(refunding if is_refund else settling,'Ledger write has no valid transition')
            proposed=data['entries']
            require(len(proposed)==len(entries)+3 and proposed[:len(entries)]==entries,'Original ledger entries changed or write duplicated')
            amount=contract['body']['offer']['total'];fee=round(amount*FEE_RATE)
            moves={'user':amount,'seller':-(amount-fee),'platform':-fee} if is_refund else {'user':-amount,'seller':amount-fee,'platform':fee}
            appended=proposed[len(entries):]
            require(len({e['acct'] for e in appended})==3,'Duplicate/missing account in ledger write')
            require(all(e['txn']==cid and type(e['delta']) is int and e['delta']==moves.get(e['acct']) for e in appended),'Ledger movement is incorrect')
            entries=proposed
            balances={a:sum(e['delta'] for e in entries if e['acct']==a) for a in baseline}
            require(data['balances']==balances and data['sum']==sum(balances.values())==0,'Reported balances differ from ledger')
            if is_refund:require(balances==baseline and data['restored_to_before_trade'] is True,'Refund did not restore original balances')
        elif kind=='settlement_event':
            require(settling and len(entries)==3 and receipt is None,'Receipt before/without one ledger payment')
            check_event(data,'settled',contract);receipt=data;settling=False
        elif kind=='refund_event':
            require(refunding and len(entries)==6 and refund_receipt is None,'Refund receipt before/without inverse ledger entries')
            check_event(data,'refunded',contract)
            require(data['settlement_event_hash']==fingerprint(receipt),'Refund refers to a different settlement event')
            refund_receipt=data;refunding=False
        elif kind=='state':
            target=data['state'];edges={'new':{'offered'},'offered':{'agreed'},'agreed':{'awaiting_confirmation','rejected','settled'},
                                      'awaiting_confirmation':{'settled','cancelled'},'settled':{'refunded'}}
            require(target in edges.get(state,set()),'Illegal state transition')
            if target=='offered':require(len(messages)>=2,'Offer has no conversation')
            if target=='agreed':require(contract is not None,'Agreement has no sealed contract')
            if target=='settled':require(receipt is not None and not settling,'Settlement incomplete')
            if target=='refunded':require(refund_receipt is not None and not refunding,'Refund incomplete')
            if target=='awaiting_confirmation':require(route=='confirm','Confirmation state without a routing requirement')
            if target=='rejected':require(route=='reject' and not entries,'Blocked payment was not rejected')
            if target=='cancelled':require(route=='confirm' and not approved and not entries,'Cancelled payment moved money')
            state=target
        elif kind not in ('session_started','human_intervention','session_resumed'):
            raise ValueError('Unknown event '+kind)
    require(not settling and not refunding,'Incomplete financial operation; do not retry blindly')
    return {'state':state,'contract_id':cid,'scenario':session['scenario'],'mandate':session['mandate'],
            'messages':messages,'contract':contract,'receipt':receipt,'refund_receipt':refund_receipt,
            'entries':entries,'balances':balances,'baseline':baseline,'route':route,'records':records,
            'checks':'passed','entry_count':len(records),'record_sha256':hashlib.sha256(raw).hexdigest()}


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('log',type=Path)
    args=parser.parse_args()
    result=verify_log(args.log)
    print(json.dumps({k:result[k] for k in ('checks','state','contract_id','balances','entry_count','record_sha256')},indent=2))


if __name__=='__main__':main()
