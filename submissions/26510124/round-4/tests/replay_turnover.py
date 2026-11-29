"""Replay an owner's private snapshot in a disposable clone; no real market activity.

Usage: .venv/bin/python tests/replay_turnover.py PATH_TO_EXTRACTED_SNAPSHOT
Completion timestamps below are SIMULATED, not evidence of a live reader run.
"""
import json
from pathlib import Path
import shutil
import sys
import tempfile
from unittest.mock import patch

sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from strategy.runtime import read_evidence, policy, inventory_seller_terms
from strategy.released_checkouts import record_completed_scan, release_unpaid
from strategy.sale_pricing import price_review
from strategy.reactive import read


def main():
    files=list(Path(sys.argv[1]).rglob('state/shop/evidence.json'))
    assert len(files)==1
    source=files[0].parent.parent.parent
    original=files[0].read_bytes()
    scratch=Path(__file__).resolve().parents[1]/'.local'
    with tempfile.TemporaryDirectory(prefix='turnover-replay-',dir=scratch) as directory:
        root=Path(directory)
        for folder in ('state/shop','tools'):
            shutil.copytree(source/folder,root/folder)
        for name in ('agent.json','logs/react.jsonl','.local/shop-identity.json',
                     '.local/wallet-attempts.jsonl','.local/released-checkouts.json',
                     '.local/soft-holds.json','.local/buy-plan.json'):
            path=source/name
            if path.is_file():
                (root/name).parent.mkdir(parents=True,exist_ok=True)
                shutil.copyfile(path,root/name)
        stored=read(root/'state/shop/evidence.json')
        at=stored['observed_at']
        now=max([at]+[u.get('grade_observed_at',at) for u in stored['units']])+1
        with patch('socket.socket.connect',side_effect=AssertionError('No network in replay')):
            data=read_evidence(root,'shop',now)
            assert data.get('purchase_reconciliation') and not data['errors']
            before=release_unpaid(root,data,now)
            assert not before, 'Historical slow-scan snapshot should reproduce the old block'
            record_completed_scan(root,at,now,at)  # Simulated harness completion in clone ONLY.
            released=release_unpaid(root,data,now)
            assert 'u-de7edc84c115' in released
            after=read_evidence(root,'shop',now)
            assert after['purchase_reconciliation']['reservation_states']['u-de7edc84c115']=='released_unpaid'
            reviewed=price_review(root,after,now,policy()['shop'])
            after=read_evidence(root,'shop',now)
            terms=[{'sku':u['sku'],**{k:v for k,v in inventory_seller_terms(u,after,policy()['shop'],now).items()
                                     if k in ('opening_price','price_floor','clearance','price_review')}}
                   for u in after['units'] if u.get('available')]
            print(json.dumps({'mode':'OFFLINE SIMULATION, no live trades or source snapshot changes',
                'snapshot_age_seconds':now-at,'released_units':len(released),
                'tea_released_in_clone':True,'verified_sales':len(after['sales']),
                'held_skus':after['validation_batch']['held_sku_count'],
                'free_sku_slots':after['validation_batch']['remaining_units'],
                'profitable_rebuy_skus':after['validation_batch']['profitable_rebuy_skus'],
                'reviewed_units':len(reviewed),'sale_terms':terms},ensure_ascii=False,indent=2))
    assert files[0].read_bytes()==original


if __name__=='__main__':main()
