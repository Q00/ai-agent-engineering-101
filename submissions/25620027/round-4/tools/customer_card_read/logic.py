import json,re
from pathlib import Path

ID=re.compile(r'[가-힣A-Za-z]{1,24}-[0-9a-f]{4}',re.I)

def profile_policy(policy,profile,now):
    if (not isinstance(profile,dict) or profile.get('variant') not in ('V1','V3')
            or (profile.get('arm')!='B' and not (profile.get('variant')=='V3' and profile.get('hide_c')))):
        return policy
    def qualifies(row):
        grade=row.get('grade')
        if profile.get('hide_c') and grade=='C':return False
        end=row.get('expires_at')
        return type(end) not in (int,float) or end>=profile.get('earliest_expiry',now)
    def allowed(row,request,clock):
        return qualifies(row) and policy['allowed'](row,request,clock)
    def rank(row,request,holds,task,prices):
        previous=policy['choice_rank'](row,request,holds,task,prices)
        if profile.get('prefer_c'):
            return (row.get('grade')!='C',*previous)
        if profile.get('prefer_long_life'):
            expiry=row.get('expires_at')
            return (row.get('grade')=='C',-(expiry if type(expiry) in (int,float) else float('inf')),*previous)
        return previous
    return {**policy,'allowed':allowed,'choice_rank':rank,'next_window':lambda *_:'',
            'describe':lambda rows,prices,clock:policy['describe']([u for u in rows if qualifies(u)],prices,clock)}

def run(args,kit):
    name=args.get('customer')
    if not isinstance(name,str) or not ID.fullmatch(name):return {}
    try:
        card=json.loads((Path('state/customer-cards')/(name+'.json')).read_bytes())
    except (OSError,ValueError):return {}
    if not isinstance(card,dict) or card.get('id')!=name:return {}
    return {key:card.get(key) for key in ('segment','never_c','c_tolerant','arms','conds')}
