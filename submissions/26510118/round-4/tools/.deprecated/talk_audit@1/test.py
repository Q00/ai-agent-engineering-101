from logic import schema

def test(run,kit):
 a=schema({'text':'비밀','at':1,'data':{'checkout_jwt':'비밀'}});assert a=={'text':'str','at':'int','data':{'checkout_jwt':'str'}}
 assert set(run({},kit))=={'logs/talk.jsonl','data/checkouts.jsonl'}
