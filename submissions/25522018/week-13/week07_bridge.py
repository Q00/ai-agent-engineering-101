"""Replay a real Week 07 *local A2A test* agreement through Week 13 mock settlement.

NOT a Week 11 original contract, real sale, or verification of Week 07 Ed25519 signature.
Only the source agreement is observed; the Week 13 contract, payments and HMACs
are newly generated DEMO data. Never read or expose shop_key.pem.

Run:
  py -3 week07_bridge.py --source logs/week07-lamp/local_a2a_excerpt.txt --output logs/my-week07-run
Or provide your original Week 07 buyer-under-test log as --source.
"""
from __future__ import annotations
import argparse
import copy
import json
import re
from pathlib import Path
from demo_trade import ChainLog, timestamp
from mock_payment import (Ledger, authorize_route, expected_moves, make_receipt,
                          route_payment, seal_contract, verify_receipt)

TASK = r"[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}"

def parse_week07(text: str) -> dict:
    """Extract and cross-check the A2A deal from the recorded kit test."""
    lines = text.splitlines()
    info = next((x for x in lines if x.startswith('[buyer] shop=') and ' item=' in x and ' budget=' in x), None)
    offer = next((x for x in lines if x.startswith('[buyer] taskId=') and ' seller_ask=' in x and ' offer=' in x), None)
    completed = next((x for x in lines if x.startswith('[buyer] taskId=') and ' state=TASK_STATE_COMPLETED ' in x), None)
    deal = next((x for x in lines if x.startswith('[buyer] DEAL receipt=')), None)
    if not all((info, offer, completed, deal)):
        raise ValueError('source lacks recorded A2A offer, completed task or seller receipt')
    m_info = re.fullmatch(r'\[buyer\] shop=(.+?) model=\S+ item=(\S+) budget=(\d+)', info)
    m_offer = re.fullmatch(rf'\[buyer\] taskId=({TASK}) seller_ask=(\d+) offer=(\d+) <= budget=(\d+)', offer)
    m_state = re.fullmatch(rf'\[buyer\] taskId=({TASK}) state=TASK_STATE_COMPLETED round=\d+', completed)
    if not (m_info and m_offer and m_state):
        raise ValueError('unrecognized A2A evidence format')
    receipt = json.loads(deal.split('DEAL receipt=',1)[1])
    seller, item, budget = m_info.group(1), m_info.group(2), int(m_info.group(3))
    task, ask, bid, budget2 = m_offer.group(1), *map(int,m_offer.groups()[1:])
    price = receipt.get('price')
    if (not isinstance(price,(int,float)) or isinstance(price,bool) or
        not float(price).is_integer()):
        raise ValueError('receipt has invalid whole-credit price')
    price = int(price)
    if (m_state.group(1) != task or receipt.get('task') != task or
        receipt.get('shop') != seller or receipt.get('item') != item or
        not isinstance(receipt.get('sig_seller'),str) or not receipt['sig_seller'] or
        price != bid or bid > budget or budget2 != budget):
        raise ValueError('A2A receipt and negotiation evidence do not agree')
    return {'seller':seller,'item':item,'budget':budget,'task_id':task,
            'seller_ask':ask,'buyer_offer':bid,'agreed_price':price,
            'kit_receipt':receipt,
            'signature_verified':False,
            'transport':'local-A2A-course-kit'}


def make_replay_contract(parsed: dict) -> dict:
    # This is a NEW demonstration contract inferred from Week 07 negotiation evidence.
    return {'schema':'meshkit.transaction-contract/v1',
            'contract_id':'w13-25522018-week07-replay-'+parsed['task_id'],
            'parties':{'buyer':'Week 07 student buyer', 'seller':parsed['seller']},
            'offer':{'item':parsed['item'],'quantity':1,'unit_price':parsed['agreed_price'],
                     'total':parsed['agreed_price'],'currency':'credits'},
            'terms':{'provenance':'new Week 13 mock contract derived from Week 07 local A2A test, not the original Week 11 wrapper',
                     'payment':'simulation only; no transfer','refund':'append-only mock reversal'},
            'source_task_id':parsed['task_id']}


def generate_week07(source:Path, output:Path)->dict:
    if output.exists():
        raise FileExistsError(f'Refusing to overwrite existing evidence: {output}')
    source_text=source.read_text(encoding='utf-8-sig')
    parsed=parse_week07(source_text)
    # Keep exactly the selected input evidence. The third-party verifier can reparse it.
    selected='\n'.join(line for line in source_text.splitlines() if
        line.startswith('[buyer] shop=') or
        (line.startswith('[buyer] taskId=') and (' seller_ask=' in line or ' state=TASK_STATE_COMPLETED ' in line)) or
        line.startswith('[buyer] DEAL receipt='))+'\n'
    if parse_week07(selected)!=parsed:
        raise ValueError('selected A2A evidence cannot be replayed')
    log, ledger = ChainLog(), Ledger()
    log.append('negotiation', {'source':'week07-local-a2a-replay',
               'origin':'student Week 07 local buyer-versus-course-kit test, not Week 11 team mini-app',
               'source_name':source.name,'source_excerpt':selected,'parsed':parsed,
               'agreement':'one '+parsed['item']+' at '+str(parsed['agreed_price'])+' credits; local A2A simulation'})
    wrapper=seal_contract(make_replay_contract(parsed))
    log.append('contract',{'wrapper':wrapper,
               'notice':'New demo contract, not original Week 07/11 signed canonical wrapper'})
    mandate={'auto_limit':150,'trusted':[parsed['seller']],'blocked':['Blocked Seller']}
    decision=route_payment(wrapper,mandate)
    if decision!='auto' or authorize_route(decision)!='approved_auto':
        raise AssertionError('expected small trusted mock trade only')
    log.append('routing',{'mandate':mandate,'decision':decision,
               'approval':'autonomous within explicit demonstration mandate'})
    log.append('state',{'from':None,'to':'created'})
    log.append('state',{'from':'created','to':'paid','payment':'mock-only'})
    amount=wrapper['body']['offer']['total']
    fee,moves=expected_moves(amount)
    rows=ledger.post(wrapper['body']['contract_id'],moves,'settlement')
    log.append('ledger',{'phase':'settlement','entries':rows,
               'balances':ledger.balances(),'sum':sum(ledger.balances().values())})
    settled=make_receipt(wrapper,timestamp(),'settled')
    verify_receipt(settled,wrapper,'settled')
    log.append('receipt',{'receipt':settled})
    log.append('state',{'from':'paid','to':'settled'})
    before=copy.deepcopy(ledger.entries)
    refund_moves={k:-v for k,v in moves.items()}
    reversed_rows=ledger.post(wrapper['body']['contract_id'],refund_moves,'refund')
    log.append('ledger',{'phase':'refund','entries':reversed_rows,
               'balances':ledger.balances(),'sum':sum(ledger.balances().values())})
    refund=make_receipt(wrapper,timestamp(),'refunded')
    verify_receipt(refund,wrapper,'refunded')
    log.append('receipt',{'receipt':refund})
    log.append('state',{'from':'settled','to':'refunded'})
    checks={'settlement_zero_sum':sum(moves.values())==0,
            'refund_zero_sum':sum(refund_moves.values())==0,
            'original_entries_preserved':ledger.entries[:len(before)]==before,
            'user_balance_back_to_zero':ledger.balance('user')==0,
            'seller_balance_back_to_zero':ledger.balance('seller')==0,
            'platform_balance_back_to_zero':ledger.balance('platform')==0,
            'final_state':'refunded','real_payment':False,'fee':fee}
    log.append('checks',checks)
    output.mkdir(parents=True)
    log.save(output/'trade.jsonl')
    return {'source_task_id':parsed['task_id'],'source_item':parsed['item'],
            'amount':amount,'fee':fee,'final_balances':ledger.balances(),
            'original_week11_contract':False,'week07_signature_verified':False,
            'real_payment':False}

if __name__=='__main__':
    ap=argparse.ArgumentParser()
    ap.add_argument('--source',type=Path,required=True)
    ap.add_argument('--output',type=Path,required=True)
    args=ap.parse_args()
    print(json.dumps(generate_week07(args.source,args.output),indent=2))
