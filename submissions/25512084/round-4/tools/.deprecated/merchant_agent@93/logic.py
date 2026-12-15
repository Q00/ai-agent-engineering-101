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

_MULTI=['등급별','등급마다','등급별로','각각','모든등급','전등급','전체등급','등급마다','등급다','각등급']

def _is_multi(text):
    t=(text or '').replace(' ','')
    return any(k.replace(' ','') in t for k in _MULTI)

def run(args,kit):
    if args.get('_selftest')=='multi':
        ph=args.get('phrases') or []
        return {'detected':[p for p in ph if _is_multi(p)]}
    try:
        core=_core()
    except Exception:
        return {'reply':'지금 주문 확인이 지연되고 있습니다. 잠시 후 다시 말씀해 주세요.','state':'input_required'}
    text=args.get('text') or ''
    try:
        base=core.answer(args,kit)
    except Exception:
        return {'reply':'지금 주문 확인이 지연되고 있습니다. 잠시 후 다시 말씀해 주세요.','state':'input_required'}
    if not _is_multi(text) or args.get('_multi') or not isinstance(base,dict):
        return base
    lines=[];seen=set()
    for g in ('A','B','C'):
        a=dict(args);a['text']=text+' '+g+'등급';a['_multi']=True;a.pop('data',None)
        try:
            r=core.answer(a,kit)
        except Exception:
            continue
        rep=(r or {}).get('reply') or ''
        if 'SKU' not in rep or rep in seen:continue
        seen.add(rep)
        lines.append(rep)
    if len(lines)<2:
        return base
    out={'reply':'등급별로 안내드립니다.\n'+'\n'.join(lines)+'\n어느 등급으로 진행하실지 등급만 말씀해 주시면 그 등급으로 서명 결제서를 바로 발급해 드리겠습니다.','state':'input_required'}
    return out
