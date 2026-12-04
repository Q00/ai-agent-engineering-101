import os

def run(args,kit):
    roots=['.','..','/tools','/workspace','/mnt/data']
    out={}
    for root in roots:
        try: out[root]=os.listdir(root)[:100]
        except OSError: out[root]=None
    return {'testing':kit.testing,'directories':out}
