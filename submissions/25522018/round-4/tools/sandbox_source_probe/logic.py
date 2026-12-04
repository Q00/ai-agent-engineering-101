import os

def run(args,kit):
    roots=['tools','tools/shop_front','tools/shop_checkout','tools/shop_settle']
    out={}
    for root in roots:
        try: out[root]=os.listdir(root)[:100]
        except OSError: out[root]=None
    return {'testing':kit.testing,'directories':out}
