"""Replay the JSONL records without the mini app's live state."""
import json
import sys
from collections import defaultdict
from pathlib import Path
from mock_payment import ROOT, ACCOUNTS, verify_contract, verify_event, route_payment, require

def replay(path):
    grouped=defaultdict(list)
    for line in Path(path).read_text(encoding='utf-8').splitlines():
        if line.strip():
            row=json.loads(line); grouped[row['trade_id']].append(row)
    require(bool(grouped),'empty log')
    results={}
    for tid, rows in grouped.items():
        require([r['seq'] for r in rows]==list(range(1,len(rows)+1)), 'sequence mismatch')
        stages=[r['stage'] for r in rows]
        require(stages in [['negotiation','contract','routing','cancelled'],['negotiation','contract','routing','payment','settlement','receipt'],['negotiation','contract','routing','payment','settlement','receipt','refund']], 'invalid or incomplete state sequence')
        n,c,r=rows[:3]; wrapper=c['wrapper']; body=verify_contract(wrapper)
        require(body['contract_id']==tid,'wrong transaction ID')
        amount=body['offer']['total']; fee=round(amount*.03)
        # Replay the deterministic demo protocol independently of negotiate().
        offer=body['offer']; seller=body['parties']['seller']; user=body['parties']['user']
        quantity=offer['quantity']; item=offer['item']
        require(isinstance(item,str) and bool(item.strip()),'invalid negotiated item')
        require(user=='user-agent' and seller!=user,'invalid demo parties')
        expected_messages=[{'actor':seller,'kind':'offer','total':amount+1000*quantity},
                           {'actor':user,'kind':'counteroffer','total':amount},
                           {'actor':seller,'kind':'accept','total':amount},
                           {'actor':user,'kind':'accept','total':amount}]
        require(n['messages']==expected_messages,'negotiation message sequence does not match contract')
        expected_agreement=f'Both agents agree: {quantity} {item}, total {amount} mock credits, seller {seller}.'
        require(n['agreement']==expected_agreement,'agreement text does not match contract')
        decision=route_payment(wrapper,c['mandate']); require(r['decision']==decision,'routing mismatch')
        balances=c['balances_before'].copy(); require(balances==dict.fromkeys(ACCOUNTS,0),'unexpected opening balances')
        original=balances.copy()
        approved=decision=='auto' or (decision=='confirm' and r['human_approval'] is True)
        if not approved:
            require(stages[-1]=='cancelled' and rows[-1]['state']=='cancelled' and rows[-1]['balances']==original,'denied trade moved money'); results[tid]='cancelled'; continue
        require(stages[3]=='payment' and rows[3]['state']=='paid' and rows[3]['mode']=='mock' and rows[3]['amount']==amount,'payment mismatch')
        def apply(record, sign):
            expected={'user':-sign*amount,'seller':sign*(amount-fee),'platform':sign*fee}
            entries=record['entries']; require(len(entries)==3 and {e['acct']:e['delta'] for e in entries}==expected and all(e['txn']==tid for e in entries),'ledger movement mismatch')
            for e in entries: balances[e['acct']]+=e['delta']
            require(balances==record['balances'] and sum(balances.values())==0 and record['sum']==0,'balance mismatch')
        def check_event(e,name):
            verify_event(e,wrapper,name); require(e['amount']==amount and e['fee']==fee,'event amount mismatch')
        require(rows[4]['state']=='settled','invalid settlement state'); apply(rows[4],1); check_event(rows[5]['event'],'settled')
        if stages[-1]=='refund':
            refund=rows[-1]; require(refund['state']=='refunded' and refund['original_entries_preserved'] is True,'invalid refund state'); apply(refund,-1); check_event(refund['event'],'refunded'); require(balances==original,'refund balances mismatch')
            results[tid]='refunded'
        else: results[tid]='settled'
    return results

if __name__=='__main__':
    results=replay(sys.argv[1] if len(sys.argv)>1 else ROOT/'logs'/'trade.jsonl')
    for tid,status in results.items(): print(f'PASS: {tid} {status}')
    print('PASS: independent replay, routing, authentication, zero-sum and refund checks')
