"""Model-directed recovery of its own reader, through the ordinary forge entrypoint."""
import hashlib
import json
from pathlib import Path
import time

from purchase_repair import PurchaseRepair,save
from tool_recovery import card_contracts


class EvidenceRepair(PurchaseRepair):
    def __init__(self,root):
        self.root=Path(root);self.path=self.root/'.local/evidence-repair.json'

    def complete(self,model,messages,toolbox,report,**kwargs):
        if not toolbox.shared.repair_budget.available('shop_evidence'):
            return self.sleep(30,'Reader repair budget unavailable; continue truthful customer replies')
        now=time.time();state=self.read(now)
        if len(state['calls'])>=self.LIMIT:return self.sleep(60,'Reader repair model budget reached')
        if getattr(model,'health',{}).get('retry_after',0)>now:return self.sleep(30,'Model cooldown')
        candidate=toolbox.shared.evidence_guard.history()
        digest=hashlib.sha256(candidate['logic'].encode()).hexdigest() if candidate else None
        guidance='''Repair only shop_evidence. Return one forge_tool action; do not call market or wallet tools.
The independent reader contract must pass fresh HTTP/RPC, 6001-product catalog, complete paginated ledger,
reserved-but-unpaid stock, and RPC failure cases. A reservation alone is not a payment incident.
Read inventory, chain, catalog, restock, entire ledger and original RPC balance/nonces/purchase receipts
directly now. Do not assemble a current snapshot out of old observed.json/balance.json or stale clock fields.
Use one observed_at, save restock_received_at at that response, and keep normalized evidence under 500000 bytes:
only owned/quoted catalog entries there, full catalog/raw responses in evidence_raw.json.
Never clear real errors. The existing harness validates purchases, signatures and reservations and supplies
pending outgoing/acquisition counters only after proof. Its supported legacy reservation placeholder is
'reconciliation: financial history requires order reconciliation: reservations.json'. Do not invent new
permanent 'uncertain_payment' incidents merely because an unpaid checkout has no payment hash.
An older MODEL-authored version below, if present, has passed this new independent contract. You may reuse
that exact source with args={name:'shop_evidence', restore_reader_version:<version>, source_sha256:<digest>}.
The harness expands this only to that verified historical source, then runs the normal forge/test path;
it does not silently replace tools. Alternatively return full name/description/permission/logic/test.
Keep synthetic tests honest; passing means readiness, never live trade success.
'''
        body={'current_failures':report,'historical_candidate':dict(candidate,source_sha256=digest) if candidate else None,
              'contracts':[c for c in card_contracts(self.root,toolbox.shared.ctx['market']) if c['entity'] in ('wholesale','bank','ledger')]}
        state['calls'].append(now);save(self.path,state)
        try:
            raw=model.complete([messages[0],{'role':'user','content':guidance+'\n'+json.dumps(body,ensure_ascii=False)}],**kwargs)
            move=json.loads(raw);args=move.get('args',{})
            if move.get('action')!='forge_tool' or args.get('name')!='shop_evidence':raise ValueError('Expected reader forge')
            if 'restore_reader_version' in args:
                if not candidate or args!={'name':'shop_evidence','restore_reader_version':candidate['version'],'source_sha256':digest}:
                    raise ValueError('Historical version/hash mismatch')
                move['args']={'name':'shop_evidence','description':'Fresh compact observations with complete ledger and RPC evidence',
                              **{k:candidate[k] for k in ('logic','permission','test')}}
                return json.dumps(move,ensure_ascii=False)
            return raw
        except (OSError,ValueError,TypeError,KeyError) as error:
            state['last_error']=type(error).__name__;save(self.path,state)
            return self.sleep(15,'Reader repair response invalid; no source was installed')
