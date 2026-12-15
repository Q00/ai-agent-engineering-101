"""Restore the inspected broken checkout from preserved model-authored source.

This is an offline forge, never a customer call. The exact broken source must
match; original state/logs and deprecated tool versions remain intact.
"""
import hashlib
import json
from pathlib import Path
import time

from purchase_repair import save


def apply(shared, bundle=None):
    from role_runtime import RoleToolbox
    path = Path(__file__).parent/'strategy/checkout_restore.json' if bundle is None else Path(bundle)
    if not path.is_file() or 'shop_checkout' not in shared.tools: return None
    proposal = json.loads(path.read_text()); args = proposal['args']
    if (args.get('name') != 'shop_checkout'
            or args.get('permission', {}).get('wallet') != ['sign_jwt']
            or args.get('safety') != {'kind':'checkout','suite':'checkout_reservation_v1'}):
        raise ValueError('Unexpected checkout restoration contract')
    row = {'at':time.time(), 'tool':'shop_checkout', 'status':'source_changed'}
    with shared.execution_lock:
        tool = shared.tools['shop_checkout']
        try:
            names = ('logic.py','test.py','permission.yml')
            if tool['dir'].is_symlink() or any((tool['dir']/n).is_symlink() for n in names):
                raise ValueError('Symlink tool source')
            hashes = {n:hashlib.sha256((tool['dir']/n).read_bytes()).hexdigest() for n in names}
            if (hashes['logic.py'] == hashlib.sha256(args['logic'].encode()).hexdigest()
                    and hashes['test.py'] == hashlib.sha256(args['test'].encode()).hexdigest()
                    and tool['perm'] == args['permission']):
                row['status'] = 'already_applied'
            elif hashes == proposal['expected_sha256']:
                report = shared.safety.verify(args)
                if not report.get('passed'):
                    row['status'] = 'contract_failed'
                else:
                    # v4 was incorrectly admitted as a reader. Its durable wait
                    # cannot be satisfied by calling a disabled financial tool.
                    # Remove only that classification after independent checks;
                    # preserve attempt counts, cooldowns and all financial state.
                    shared.repair_budget.reclassify_financial('shop_checkout')
                    result = RoleToolbox(shared,'shop').forge(args)
                    row.update(status=result.get('test','failed'), version=result.get('version'))
        except (OSError,ValueError,TypeError,KeyError) as error:
            row.update(status='failed', error=type(error).__name__)
    save(shared.root/'.local/checkout-restore.json',row)
    log = shared.root/'logs/checkout-restore.jsonl'; log.parent.mkdir(parents=True,exist_ok=True)
    with log.open('a') as stream: stream.write(json.dumps(row)+'\n')
    return row
