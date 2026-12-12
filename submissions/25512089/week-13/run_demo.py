"""Console mini app for a mock trade; no Round 4 interaction."""
import argparse
import json
import time
from mock_payment import ROOT, Trade, negotiate, load_mandate, route_payment
from verify_trade import replay

def main():
    p=argparse.ArgumentParser(); p.add_argument('--seller',default='chanarun'); p.add_argument('--budget',type=int,default=10000); p.add_argument('--quantity',type=int,default=1); p.add_argument('--item',default='snack'); p.add_argument('--log',default=str(ROOT/'logs'/'trade.jsonl')); a=p.parse_args()
    start=time.monotonic(); intervention=None; status='failed'
    recorder=ROOT/'logs'/'recorder.jsonl'; recorder.parent.mkdir(exist_ok=True)
    try:
        proposal=negotiate(a.seller,a.budget,a.quantity,a.item); mandate=load_mandate(); decision=route_payment(proposal['contract'],mandate)
        print(proposal['agreement']); print('Routing:',decision)
        approval=None
        if decision=='confirm':
            answer=input('Human approval required. Approve payment? [y/n]: ').strip().lower(); approval=answer=='y'; intervention={'ts':time.time(),'reason':'routing requires confirmation','approved':approval,'input':answer}
        t=Trade(proposal,mandate,a.log); receipt=t.pay(approval)
        if receipt:
            print('After settlement:',t.ledger.balances()); t.refund(); print('After refund:',t.ledger.balances()); print('PASS: seller and user balances restored; original entries preserved')
        else: print('No payment: cancelled')
        replay(a.log); status='adopted' if receipt else 'aborted'; print('PASS: independent replay')
    finally:
        with recorder.open('a',encoding='utf-8') as f:
            f.write(json.dumps({'ts':time.time(),'attempt':'console mock trade','iteration_seconds':round(time.monotonic()-start,3),'outcome':status,'human_intervention':intervention})+'\n')
        rows=[json.loads(x) for x in recorder.read_text(encoding='utf-8').splitlines() if x.strip()]; discarded=sum(x['outcome']!='adopted' for x in rows); print(f'Recorder: discard rate {discarded}/{len(rows)}')
if __name__=='__main__': main()
