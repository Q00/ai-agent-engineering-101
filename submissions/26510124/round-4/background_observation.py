"""Run the admitted read-only tool in an isolated snapshot; commit under a short lock."""
import hashlib
import json
from pathlib import Path
import shutil
import tempfile
import time

from shop_flow import read, finish_observation, ShopFlow
from purchase_repair import save

OUTPUTS=('evidence_raw.json','evidence.json','observed.json','balance.json','rpc_diagnostic.json')
CONTROLS=('purchases.json','intents.json','refunds.json','payments.json','settlements.json',
          'reservations.json','checkout_events.json','forum_votes.json')
PRIVATE=('.local/wallet-attempts.jsonl','.local/released-checkouts.json','.local/soft-holds.json')


def fingerprints(root):
    return {name:hashlib.sha256((root/name).read_bytes()).hexdigest() if (root/name).is_file() else None
            for name in [*('state/shop/'+n for n in CONTROLS),*PRIVATE]}


class NoSigner:
    url=None
    def grant(self,name,permission,seconds):
        if permission.get('wallet'):raise PermissionError('Background reader has no wallet')
        return None


def refresh(shared):
    from observation_refresh import verified_reader
    from role_runtime import BaseToolbox
    root=Path(shared.root)
    scratch=root/'.local/observation-work';scratch.mkdir(parents=True,exist_ok=True)
    with tempfile.TemporaryDirectory(dir=scratch) as directory:
        stage=Path(directory)
        with shared.execution_lock:
            tool=shared.tools.get('shop_evidence')
            if not verified_reader(shared,tool):return {'ok':False,'error':'reader_not_verified'}
            control=fingerprints(root)
            source={n:(tool['dir']/n).read_bytes() for n in ('logic.py','test.py','permission.yml','forge.json')}
            folder=stage/'tools/shop_evidence';folder.mkdir(parents=True)
            for n,content in source.items():(folder/n).write_bytes(content)
            dest=stage/'state/shop';dest.mkdir(parents=True)
            for n in (*CONTROLS,*OUTPUTS,'supply_quote.json'):
                p=root/'state/shop'/n
                if p.is_file() and not p.is_symlink():shutil.copyfile(p,dest/n)
            ctx=dict(shared.ctx,signer=NoSigner(),tokens={'shop':shared.ctx['tokens']['shop']})
        # No shared registry, credentials on disk, or shared execution lock during HTTP/RPC.
        box=BaseToolbox(stage,ctx)
        started=time.time();out=box.run('shop_evidence','run',{})
        if not isinstance(out,dict) or out.get('ok') is not True:return out
        with shared.execution_lock:
            current=shared.tools.get('shop_evidence')
            if (not verified_reader(shared,current) or fingerprints(root)!=control
                    or any((current['dir']/n).read_bytes()!=content for n,content in source.items())):
                return {'ok':False,'error':'observation_conflict_retry'}
            fresh=read(dest/'evidence.json');raw=read(dest/'evidence_raw.json')
            previous=read(root/'state/shop/evidence.json',{})
            if (not isinstance(fresh,dict) or not isinstance(raw,dict)
                    or fresh.get('observed_at')!=raw.get('observed_at')
                    or fresh.get('observed_at',0)<=previous.get('observed_at',0)):
                return {'ok':False,'error':'observation_not_new'}
            # Commit related files under the same lock as sale/purchase gates.
            for n in OUTPUTS:
                p=dest/n
                if p.is_file():save(root/'state/shop'/n,read(p))
            finish_observation(root,previous,started,time.time())
            ShopFlow(root).feedback('shop_evidence',out)
            shared.repair_budget.observed('shop_evidence')
        return out
