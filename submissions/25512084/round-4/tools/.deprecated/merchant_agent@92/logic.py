import importlib.util,os,sys

def _find():
    here=os.path.dirname(os.path.abspath(__file__))
    for start in (os.getcwd(),here):
        d=start
        for _ in range(7):
            for cand in (os.path.join(d,'data','merchant_core.py'),os.path.join(d,'merchant_core.py')):
                if os.path.exists(cand):return cand
            d=os.path.dirname(d)
    return None

def _core():
    c=sys.modules.get('mcore')
    if c is not None:
        p=getattr(c,'__file__',None)
        try:
            if p and os.path.exists(p) and getattr(c,'_MT',None)==os.path.getmtime(p):return c
        except OSError:
            return c
    p=_find()
    if not p:raise RuntimeError('core missing')
    s=importlib.util.spec_from_file_location('mcore',p)
    m=importlib.util.module_from_spec(s);s.loader.exec_module(m);m._MT=os.path.getmtime(p);sys.modules['mcore']=m;return m

def run(args,kit):
    try:
        return _core().answer(args,kit)
    except Exception:
        return {'reply':'지금 주문 확인이 지연되고 있습니다. 잠시 후 다시 말씀해 주세요.','state':'input_required'}
