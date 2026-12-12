"""Week 13 mock ledger. Based on Q00's Week 13 lecture (CC BY-NC-SA 4.0).
No wallet, external API or real money. Demo HMAC is not a digital signature.
"""
import hashlib
import hmac
import json
import time
from copy import deepcopy
from pathlib import Path
from uuid import uuid4

ROOT = Path(__file__).resolve().parent
DEMO_KEY = b'meshkit-demo-key'  # public teaching key, not a credential
ACCOUNTS = ('user', 'seller', 'platform')
CONTRACT = 'meshkit.transaction-contract/v1'
EVENT = 'meshkit.transaction-event/v1'

def canonical(value):
    return json.dumps(value, sort_keys=True, separators=(',', ':'), ensure_ascii=False).encode('utf-8')

def digest(value):
    return hashlib.sha256(canonical(value)).hexdigest()

def tag(value):
    return hmac.new(DEMO_KEY, canonical(value), hashlib.sha256).hexdigest()

def require(condition, message):
    if not condition:
        raise ValueError(message)

def load_mandate():
    return json.loads((ROOT / 'mandate.json').read_text(encoding='utf-8'))

def seal(body):
    return {'body': deepcopy(body), 'hash': digest(body),
            'auth_tags': {role: tag({'role': role, 'body': body}) for role in ('user', 'seller')}}

def verify_contract(wrapper):
    body = wrapper['body']
    require(body['schema'] == CONTRACT, 'wrong contract schema')
    require(isinstance(body['contract_id'], str) and body['contract_id'], 'missing ID')
    require(all(isinstance(body['parties'][r], str) and body['parties'][r] for r in ('user','seller')), 'missing party')
    offer = body['offer']
    require(type(offer['total']) is int and offer['total'] > 0, 'invalid total')
    require(type(offer['quantity']) is int and offer['quantity'] > 0 and type(offer['unit_price']) is int and offer['unit_price'] > 0 and offer['quantity']*offer['unit_price'] == offer['total'], 'invalid offer arithmetic')
    require(hmac.compare_digest(wrapper['hash'], digest(body)), 'contract hash mismatch')
    for role in ('user','seller'):
        require(hmac.compare_digest(wrapper['auth_tags'][role], tag({'role':role,'body':body})), 'contract authentication mismatch')
    return body

def route_payment(wrapper, mandate):
    body = verify_contract(wrapper)
    seller = body['parties']['seller']
    if seller in mandate['blocked']:
        return 'reject'
    if body['offer']['total'] <= mandate['auto_limit'] and seller in mandate['trusted']:
        return 'auto'
    return 'confirm'

class Ledger:
    def __init__(self):
        self.entries = []
    def post(self, txn_id, moves):
        require(set(moves) == set(ACCOUNTS) and all(type(x) is int for x in moves.values()) and sum(moves.values()) == 0, 'ledger imbalance')
        rows = [{'txn':txn_id,'acct':a,'delta':moves[a],'ts':time.time()} for a in ACCOUNTS]
        self.entries.extend(rows)
        return deepcopy(rows)
    def balance(self, account):
        return sum(e['delta'] for e in self.entries if e['acct'] == account)
    def balances(self):
        return {a:self.balance(a) for a in ACCOUNTS}

def event_for(wrapper, event, amount, fee):
    body = {'schema':EVENT,'event':event,'contract_id':wrapper['body']['contract_id'],
            'contract_hash':wrapper['hash'],'amount':amount,'fee':fee,
            'settled_at' if event == 'settled' else 'refunded_at':time.time()}
    return dict(body, platform_auth_tag=tag(body))

def verify_event(event, wrapper, name):
    content = {k:v for k,v in event.items() if k != 'platform_auth_tag'}
    require(event['schema']==EVENT and event['event']==name and event['contract_id']==wrapper['body']['contract_id'] and event['contract_hash']==wrapper['hash'], 'event linkage mismatch')
    require(hmac.compare_digest(event['platform_auth_tag'],tag(content)), 'event authentication mismatch')

def negotiate(seller='chanarun', budget=10000, quantity=1, item='snack'):
    # Deterministic demo agents, not LLM messages or a live market.
    require(type(quantity) is int and quantity>0 and type(budget) is int and budget>0 and budget%quantity==0, 'positive integer budget divisible by quantity required')
    ask = budget + 1000*quantity
    agreed = budget
    offer = {'item':item,'quantity':quantity,'unit_price':agreed//quantity,'total':agreed}
    messages = [{'actor':seller,'kind':'offer','total':ask},
                {'actor':'user-agent','kind':'counteroffer','total':agreed},
                {'actor':seller,'kind':'accept','total':agreed},
                {'actor':'user-agent','kind':'accept','total':agreed}]
    agreement = f'Both agents agree: {quantity} {item}, total {agreed} mock credits, seller {seller}.'
    body = {'schema':CONTRACT,'contract_id':str(uuid4()),'parties':{'user':'user-agent','seller':seller},'offer':offer}
    return {'messages':messages,'agreement':agreement,'contract':seal(body)}

class Trade:
    def __init__(self, proposal, mandate, path):
        self.wrapper=deepcopy(proposal['contract']); self.mandate=deepcopy(mandate)
        self.ledger=Ledger(); self.state='created'; self.path=Path(path)
        self.path.parent.mkdir(parents=True,exist_ok=True)
        self.id=self.wrapper['body']['contract_id']; self.started=time.time()
        self.before=self.ledger.balances(); self.seq=0
        self.log('negotiation', messages=proposal['messages'], agreement=proposal['agreement'])
        self.log('contract', wrapper=self.wrapper, mandate=self.mandate, balances_before=self.before)
    def log(self, kind, **data):
        self.seq+=1
        with self.path.open('a', encoding='utf-8') as f:
            f.write(json.dumps(dict(trade_id=self.id,seq=self.seq,stage=kind,ts=time.time(),**data),ensure_ascii=False)+'\n')
    def pay(self, approval=None):
        require(self.state=='created','payment already decided')
        decision=route_payment(self.wrapper,self.mandate)
        if decision=='confirm' and approval is None:
            raise ValueError('human approval required before execution')
        require(approval is None or type(approval) is bool,'invalid approval')
        self.log('routing', decision=decision, human_approval=approval)
        if decision=='reject' or (decision=='confirm' and not approval):
            self.state='cancelled'; self.log('cancelled',state=self.state,balances=self.ledger.balances()); return None
        amount=self.wrapper['body']['offer']['total']; fee=round(amount*0.03)
        self.state='paid'; self.log('payment',state=self.state,amount=amount,mode='mock')
        rows=self.ledger.post(self.id,{'user':-amount,'seller':amount-fee,'platform':fee})
        self.state='settled'; balances=self.ledger.balances()
        self.log('settlement',state=self.state,entries=rows,balances=balances,sum=sum(balances.values()))
        receipt=event_for(self.wrapper,'settled',amount,fee); verify_event(receipt,self.wrapper,'settled')
        self.log('receipt',event=receipt)
        return receipt
    def refund(self):
        require(self.state=='settled','refund requires settled trade; duplicate refund denied')
        amount=self.wrapper['body']['offer']['total']; fee=round(amount*0.03)
        old=deepcopy(self.ledger.entries)
        rows=self.ledger.post(self.id,{'user':amount,'seller':-(amount-fee),'platform':-fee})
        self.state='refunded'; balances=self.ledger.balances()
        require(self.ledger.entries[:len(old)]==old,'original entries changed')
        require(balances==self.before,'refund did not restore balances')
        receipt=event_for(self.wrapper,'refunded',amount,fee); verify_event(receipt,self.wrapper,'refunded')
        self.log('refund',state=self.state,entries=rows,balances=balances,sum=sum(balances.values()),event=receipt,
                 original_entries_preserved=True,check='Seller and user balances after refund equal pre-trade balances.')
        return receipt
