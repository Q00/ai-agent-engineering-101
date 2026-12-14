import hashlib, runpy
from pathlib import Path

DIGEST='120e71a4d9d1a959ae497bbdf7d633201a6193a3a8fe5479cabc2730c3c23fc0'

def plan_scope(root,now,facts,policy):
    return policy['scope'](facts,policy['live_candidates'](root,now))

def governance(root,now,facts):
    p=Path('tools/.deprecated/market_governance@1/logic.py')
    if hashlib.sha256(p.read_bytes()).hexdigest()!=DIGEST:raise ValueError('unapproved governance predecessor')
    previous=runpy.run_path(str(p))
    policy=runpy.run_path('tools/market_policy_r10/logic.py')
    return previous['governance'](root,now,plan_scope(root,now,facts,policy))

def run(args,kit):
    return governance(Path('state'),args['now'],args.get('facts') or {})
