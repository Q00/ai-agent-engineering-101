"""Student mini-app wiring around the lecturer's MOCK payment code.

The seller is explicitly rule-based. Real mini-app actions produce the submitted
negotiation; tests use isolated temporary logs and are not claimed as real users.
Refund movements are supplied by the student's refund.py function.
"""
import hmac
import json
import os
from pathlib import Path
import time
import uuid

from contract import make_body, seal, verify
from course_support.mock_payment import Ledger, auth_tag, digest, route_payment, settle_and_receipt
from refund import refund_moves


class LampLab:
    def __init__(self, root, *, actor='mini_app_user', scenario=None, mandate=None):
        self.root = Path(root)
        self.scenario = scenario or json.loads((self.root/'scenario.json').read_text(encoding='utf-8'))
        self.mandate = mandate or json.loads((self.root/'mandate.json').read_text(encoding='utf-8'))
        self.actor = actor
        self.id = 'lamp-' + uuid.uuid4().hex
        self.state = 'new'
        self.ledger = Ledger()
        self.messages = []
        self.contract = None
        self.receipt = None
        self.refund_receipt = None
        self.baseline = self.balances()
        self.route = None
        self.started = time.monotonic()
        self.sequence = 0
        self.previous_hash = None
        self.path = self.root/'logs'/('trade-'+self.id+'.jsonl')
        self.path.parent.mkdir(parents=True, exist_ok=True)
        with self.path.open('x',encoding='utf-8'):
            pass
        self.record('session_started', {'scenario':self.scenario,'mandate':self.mandate,
                    'seller_mode':'rule_based_mock','actor':actor,'payment_mode':'mock_only',
                    'balances_before':self.balances()})

    @classmethod
    def resume(cls,root,path):
        from replay import verify_log
        root=Path(root).resolve();path=Path(path)
        if not path.is_absolute():path=root/path
        path=path.resolve()
        if path.parent!=(root/'logs').resolve():raise ValueError('Resume only a saved homework log in this folder')
        saved=verify_log(path)
        if saved['state'] not in ('settled','refunded'):raise ValueError('Resume requires a completed and verified trade')
        self=cls.__new__(cls)
        self.root=root;self.path=path;self.id=saved['contract_id'];self.actor='mini_app_user'
        for field in ('scenario','mandate','messages','contract','receipt','refund_receipt','route','state','baseline'):
            setattr(self,field,saved[field])
        self.ledger=Ledger();self.ledger.entries=saved['entries']
        self.sequence=len(saved['records']);self.previous_hash=saved['records'][-1]['entry_hash']
        self.started=time.monotonic()-max(saved['records'][-1]['elapsed_seconds'],time.time()-saved['records'][0]['at'])
        self.record('session_resumed',{'reason':'Connect the student refund function; original trade retained','actor':'coding_assistant_maintenance'})
        return self

    def record(self, event, data):
        entry = {'sequence':self.sequence+1,'at':time.time(),'elapsed_seconds':round(time.monotonic()-self.started,6),
                 'contract_id':self.id,'event':event,'data':data,'previous_hash':self.previous_hash}
        entry['entry_hash'] = digest(entry)
        with self.path.open('a',encoding='utf-8') as stream:
            stream.write(json.dumps(entry,ensure_ascii=False)+'\n')
            stream.flush()
            os.fsync(stream.fileno())
        self.sequence += 1
        self.previous_hash = entry['entry_hash']

    def balances(self):
        return {role:self.ledger.balance(role) for role in ('user','seller','platform')}

    def message(self, role, text):
        self.messages.append({'role':role,'text':text})
        self.record('negotiation_message',self.messages[-1])

    def action(self, name, text=''):
        allowed = {'ask':{'new'},'accept':{'offered'},'pay':{'agreed'},'approve':{'awaiting_confirmation'},
                   'decline':{'awaiting_confirmation'},'refund':{'settled'}}
        if name not in allowed or self.state not in allowed[name]:
            raise ValueError('That action is not available in state '+self.state)
        if name=='ask' and (not isinstance(text,str) or not text.strip() or len(text)>1000):
            raise ValueError('Write a short buyer request first')
        self.record('human_intervention',{'actor':self.actor,'action':name,'reason':'Buyer operated the mock mini app'})
        if name=='ask':
            self.message('buyer',text.strip())
            self.message('rule_based_seller',f"I offer one {self.scenario['item']} for {self.scenario['total']:,} mock credits. Do you accept this exact offer?")
            self.state='offered'
        elif name=='accept':
            agreement=f"I accept one {self.scenario['item']} for {self.scenario['total']:,} mock credits from {self.scenario['seller']}."
            self.message('buyer',agreement)
            self.record('agreement',{'text':agreement,'messages':self.messages})
            self.contract=seal(make_body(self.scenario,self.id),accepted=True)
            verify(self.contract)
            self.record('contract',self.contract)
            self.state='agreed'
        elif name=='pay':
            verify(self.contract)
            self.route=route_payment(self.contract,self.mandate)
            self.record('routing_decision',{'decision':self.route,'mandate':self.mandate,'contract_hash':self.contract['hash']})
            if self.route=='reject':self.state='rejected'
            elif self.route=='confirm':self.state='awaiting_confirmation'
            else:self.settle()
        elif name=='approve':
            self.record('payment_confirmation',{'approved':True,'actor':self.actor})
            self.settle()
        elif name=='decline':
            self.record('payment_confirmation',{'approved':False,'actor':self.actor})
            self.state='cancelled'
        elif name=='refund':self.refund()
        self.record('state',{'state':self.state})
        return self.view()

    def settle(self):
        # Prevent a repeated click from repeating settlement, including after an
        # incomplete write. A disk failure needs review, not another pay attempt.
        self.state='processing'
        self.record('settlement_started',{'balances_before':self.balances(),'contract_hash':self.contract['hash']})
        verify(self.contract)
        receipt=settle_and_receipt(self.ledger,self.contract)
        unsigned=dict(receipt)
        tag=unsigned.pop('platform_auth_tag')
        if not hmac.compare_digest(tag,auth_tag(unsigned)):
            raise ValueError('Settlement receipt authentication failed')
        if receipt['contract_id']!=self.id or receipt['contract_hash']!=self.contract['hash']:
            raise ValueError('Receipt does not refer to this exact agreement')
        balances=self.balances()
        if sum(balances.values())!=0:raise ValueError('Ledger is not balanced')
        self.record('settlement_ledger',{'entries':self.ledger.entries,'balances':balances,'sum':sum(balances.values())})
        self.record('settlement_event',receipt)
        self.receipt=receipt
        self.state='settled'

    def refund(self):
        verify(self.contract)
        amount=self.receipt['amount'];fee=self.receipt['fee']
        moves=refund_moves(amount,fee)
        expected={'user':amount,'seller':-(amount-fee),'platform':-fee}
        if moves!=expected or any(type(v) is not int for v in moves.values()):
            raise ValueError('Refund must reverse exactly the original three movements')
        original=json.loads(json.dumps(self.ledger.entries))
        self.state='refund_processing'
        self.record('refund_started',{'contract_hash':self.contract['hash'],'reason':'Buyer requested the mock full-refund case'})
        self.ledger.post(self.id,moves)
        balances=self.balances()
        if self.ledger.entries[:len(original)]!=original or balances!=self.baseline:
            raise ValueError('Refund altered the original ledger or failed to restore balances')
        self.record('refund_ledger',{'entries':self.ledger.entries,'balances':balances,'sum':sum(balances.values()),
                                    'restored_to_before_trade':True})
        receipt={'schema':'meshkit.transaction-event/v1','event':'refunded','contract_id':self.id,
                 'contract_hash':self.contract['hash'],'amount':amount,'fee':fee,'refunded_at':time.time(),
                 'settlement_event_hash':digest(self.receipt)}
        receipt['platform_auth_tag']=auth_tag(receipt)
        self.record('refund_event',receipt)
        self.refund_receipt=receipt;self.state='refunded'

    def view(self):
        return {'state':self.state,'scenario':self.scenario,'mandate':self.mandate,'messages':self.messages,
                'contract':self.contract,'route':self.route,'balances':self.balances(),
                'balance_sum':sum(self.balances().values()),'receipt':self.receipt,'refund_receipt':self.refund_receipt,
                'log_file':str(self.path.relative_to(self.root)),
                'notice':'Rule-based seller and mock credits only. No market, OpenAI or blockchain call. Original payment stays in the log after refund.'}
