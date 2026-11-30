"""Apply reviewed model-authored reader/handler repairs through normal forge gates.

Only the exact inspected source version is eligible. Startup never runs the tool
against the market, changes a wallet permission, or overwrites a newer repair.
"""
import hashlib
import json
from pathlib import Path
import time

from purchase_repair import save


def apply(shared, bundle=None):
    from role_runtime import RoleToolbox
    from sale_handler import verify as verify_handler
    path=Path(__file__).parent/'strategy/customer_repairs.json' if bundle is None else Path(bundle)
    if not path.is_file(): return []
    proposals=json.loads(path.read_text())
    extra=path.with_name('inventory_repairs.json')
    if bundle is None and extra.is_file():proposals+=json.loads(extra.read_text())
    results=[]
    for proposal in proposals:
        name=proposal['name'];args=proposal['args'];tool=shared.tools.get(name)
        if name not in ('shop_evidence','shop_sale_handler','shop_quote_evaluate') or args.get('name')!=name:
            raise ValueError('Unexpected repair tool')
        if not tool: continue  # A new shop still forges its own tools normally.
        row={'at':time.time(),'tool':name,'status':'source_changed'}
        try:
            if tool['dir'].is_symlink() or any((tool['dir']/f).is_symlink() for f in ('logic.py','test.py','permission.yml')):
                raise ValueError('Symlink tool source')
            files={f:hashlib.sha256((tool['dir']/f).read_bytes()).hexdigest()
                   for f in ('logic.py','test.py','permission.yml')}
            if files['logic.py']==hashlib.sha256(args['logic'].encode()).hexdigest() and tool['perm']==args['permission']:
                row['status']='already_applied'
            elif files in [proposal['expected_sha256'], *proposal.get('also_replaces_sha256',[])] and tool['perm']==args['permission']:
                if name=='shop_evidence': report=shared.evidence_guard.verify(args,latency=True)
                elif name=='shop_quote_evaluate':
                    from evaluator_contract import verify
                    report=verify(args)
                else: report=verify_handler(args)
                if not report.get('passed'):
                    row['status']='contract_failed'
                else:
                    result=RoleToolbox(shared,'inventory' if name in ('shop_evidence','shop_quote_evaluate') else 'shop').forge(args)
                    row.update(status=result.get('test','failed'),version=result.get('version'))
        except (OSError,ValueError,TypeError,KeyError) as error:
            row.update(status='failed',error=type(error).__name__)
        results.append(row)
    if results:
        save(shared.root/'.local/customer-repairs.json',results)
        log=shared.root/'logs/customer-repairs.jsonl';log.parent.mkdir(parents=True,exist_ok=True)
        with log.open('a') as stream:
            for row in results:stream.write(json.dumps(row)+'\n')
    return results
