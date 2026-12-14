import hashlib,runpy
from pathlib import Path

DIGEST='b277fbd71dd669a1dc22252818eb0f31c2db5a84cb850d9c3c46e054bd75a50d'

def approved():
    path=Path('tools/.deprecated/market_coin@2/logic.py')
    if hashlib.sha256(path.read_bytes()).hexdigest()!=DIGEST:raise ValueError('unapproved market coin predecessor')
    return runpy.run_path(str(path))

def cash(*args,**kwargs):return approved()['cash'](*args,**kwargs)
def supply(*args,**kwargs):return approved()['supply'](*args,**kwargs)
def reconcile(*args,**kwargs):return approved()['reconcile'](*args,**kwargs)

def validate(args):
    if args.get('op')!='cash':raise ValueError('expected op=cash')

def run(args,kit):
    validate(args)
    return approved()['run'](args,kit)
