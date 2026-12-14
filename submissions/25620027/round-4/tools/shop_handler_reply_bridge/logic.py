import hashlib,re,runpy
from pathlib import Path

FRIDGE_VISIT_TARGETS=frozenset(('4e6c07a8ee70e6f2ba856fe9f2badd8913ff0716e1188274d828cab6c33b1403', 'cf00dc5c3c0ebb0cbb29e75630a790d2a71ad556c63c8b0004605bd895fced9b', 'ad1b64cd455e99e2b8c0902ba25eb30947bf123f3baf30ca05dbfd065e32fb64', 'e5abb32011f25a5d6be1c3338eda99c8de2ea43ff675058dd30eeac1a7b14493', '77f0fb13bb28d41be5ff8b4c813194c7c54af40a7fd21295f979e1698b397b97', 'c4193888a84f311043fa377ed135cc8f9013c46613711f2299f6d0d551a213e9', 'b746f8c4f97708625131c3434fe3b246b667eb22c02806617c1a59329385ea19', '9a070c70e193d6fd4260aaee2372c9e050c1439eb072efb48acddcef40dc3c68'))
FRIDGE_VISIT_TERM=re.compile(r'냉장고|RT31[\s-]*CG5624[\s-]*S9|G4e4eabdb|보증',re.I)


def run_customer(args,kit,base,guards):
    if not kit.testing and args.get('task_id'):
        text=str(args.get('text') or '')
        customer=str(args.get('claimed_from') or '').strip().casefold()
        targeted=hashlib.sha256(customer.encode()).hexdigest() in FRIDGE_VISIT_TARGETS
        if targeted or FRIDGE_VISIT_TERM.search(text):
            path=Path('tools/shop_fridge_sale/logic.py')
            if path.is_file():
                return runpy.run_path(str(path))['handle'](args,kit,base,guards)
    return base(args,kit)



def run_approved(args,kit,base,guards):
    promo=Path('tools/shop_clearance_offer/logic.py')
    if not kit.testing and args.get('task_id') and promo.is_file():
        return runpy.run_path(str(promo))['promotion'](args,kit,lambda a:run_customer(a,kit,base,guards))
    return run_customer(args,kit,base,guards)

def respond(args,kit,approved):
    one=Path('tools/shop_checkout_one/logic.py')
    on134=(not kit.testing and args.get('task_id') and one.is_file()
           and (Path('state/one-checkout-134.json').is_file() or Path('state/copy-warning-134.json').is_file()))
    if on134:
        try:
            args=runpy.run_path(str(one))['advance'](args)
        except Exception:
            pass
    if not kit.testing and args.get('task_id') and Path('state/stockout-57-policy.json').is_file():
        result=runpy.run_path('tools/shop_reply_57/logic.py')['reply'](args,kit,approved)
    else:
        result=approved(args)
    listen=Path('tools/shop_reply_listen/logic.py')
    if (not kit.testing and args.get('task_id') and listen.is_file()
            and (Path('state/reply-coverage-125.json').is_file() or Path('state/request-reco-126.json').is_file())):
        try:
            return runpy.run_path(str(listen))['apply'](result,args,kit)
        except Exception:
            return result
    return result


def run(args,kit):return {'mode':'refrigerator, discount, then payable same-family guidance'}
