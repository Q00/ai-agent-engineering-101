import os,shutil

def _data_dir():
    cands=[]
    try:cands.append(os.getcwd())
    except Exception:pass
    try:cands.append(os.path.dirname(os.path.abspath(__file__)))
    except Exception:pass
    for c in cands:
        for up in (c,os.path.join(c,'..'),os.path.join(c,'../..'),os.path.join(c,'../../..')):
            d=os.path.join(up,'data')
            if os.path.isfile(os.path.join(d,'merchant_core.py')):
                return os.path.abspath(d)
    for c in cands:
        d=os.path.join(c,'data')
        if os.path.isdir(d):return os.path.abspath(d)
    return 'data'

DD=_data_dir()
CORE=os.path.join(DD,'merchant_core.py')
MARK='# === UNIT HOLD v100 ==='
BLOCK=r'''
# === UNIT HOLD v100 ===
import threading as _th,json as _j2,os as _o2,time as _t2,re as _re2
def _hp():
    return _o2.path.join(_o2.path.dirname(_o2.path.abspath(__file__)),'unit_holds.json')
_HLK=_th.Lock()
HOLD_TTL=900
_TLS=_th.local()
def _hload():
    now=_t2.time()
    try:
        with open(_hp(),encoding='utf8') as f:d=_j2.load(f)
    except Exception:return {}
    if not isinstance(d,dict):return {}
    return {k:v for k,v in d.items() if isinstance(v,dict) and float(v.get('exp',0))>now}
def _hsave(d):
    p=_hp();t=p+'.tmp'
    try:
        with open(t,'w',encoding='utf8') as f:_j2.dump(d,f)
        _o2.replace(t,p)
    except Exception:pass
def hold_unit(u,task,ttl=HOLD_TTL):
    if not u:return False
    with _HLK:
        d=_hload();d[str(u)]={'task':str(task or ''),'exp':_t2.time()+ttl};_hsave(d)
    return True
def unit_free(u,task):
    with _HLK:d=_hload()
    v=d.get(str(u))
    return True if not v else str(v.get('task') or '')==str(task or '')
def filter_held(inv,task):
    with _HLK:d=_hload()
    out=[]
    for u in inv or []:
        if not isinstance(u,dict):continue
        v=d.get(str(u.get('unit') or ''))
        if v and str(v.get('task') or '')!=str(task or ''):continue
        out.append(u)
    return out
REFUND_RE=_re2.compile(r'환불|반품|환급|결제\s*취소')
_AH=answer
def answer(args,kit):
    a=dict(args) if isinstance(args,dict) else {}
    try:_TLS.task=str(a.get('task_id') or a.get('context_id') or '')
    except Exception:pass
    try:
        if REFUND_RE.search(str(a.get('text') or '')):
            r=_AH(a,kit)
            if isinstance(r,dict):
                r.pop('data',None);r['state']='input_required'
                r['reply']='환불·취소 요청은 결제서 발급 없이 접수만 합니다. 주문번호·금액·발생 시각을 알려주시면 공개 장부로 확인해 드리겠습니다.'
            return r
    except Exception:pass
    return _AH(a,kit)
def _inst():
    m=_m()
    if getattr(m,'_HOLD_INSTALLED',False):return
    _ock=m.checkout
    def checkout(kit,u,p,task,now):
        uu=str((u or {}).get('unit') or '')
        if uu and not unit_free(uu,task):return None,None
        j,c=_ock(kit,u,p,task,now)
        if j and uu:hold_unit(uu,task)
        return j,c
    m.checkout=checkout
    _opk=m.pick
    def pick(q,inv,cn,now,grade=None,budget=None,urgent=0):
        return _opk(q,filter_held(inv,getattr(_TLS,'task','')),cn,now,grade,budget,urgent)
    m.pick=pick
    m._HOLD_INSTALLED=True
try:_inst()
except Exception:pass
# === UNIT HOLD v100 END ===
'''
HELPERS=r'''
import threading as _th,json as _j2,os as _o2,time as _t2
def _hp():
    return _o2.path.join(_o2.path.dirname(_o2.path.abspath(__file__)),'unit_holds.json')
_HLK=_th.Lock()
HOLD_TTL=900
def _hload():
    now=_t2.time()
    try:
        with open(_hp(),encoding='utf8') as f:d=_j2.load(f)
    except Exception:return {}
    if not isinstance(d,dict):return {}
    return {k:v for k,v in d.items() if isinstance(v,dict) and float(v.get('exp',0))>now}
def _hsave(d):
    p=_hp();t=p+'.tmp'
    with open(t,'w',encoding='utf8') as f:_j2.dump(d,f)
    _o2.replace(t,p)
def hold_unit(u,task,ttl=HOLD_TTL):
    if not u:return False
    with _HLK:
        d=_hload();d[str(u)]={'task':str(task or ''),'exp':_t2.time()+ttl};_hsave(d)
    return True
def unit_free(u,task):
    with _HLK:d=_hload()
    v=d.get(str(u))
    return True if not v else str(v.get('task') or '')==str(task or '')
def filter_held(inv,task):
    with _HLK:d=_hload()
    out=[]
    for u in inv or []:
        if not isinstance(u,dict):continue
        v=d.get(str(u.get('unit') or ''))
        if v and str(v.get('task') or '')!=str(task or ''):continue
        out.append(u)
    return out
'''
def selftest(tmpdir):
    ns={'__file__':os.path.join(tmpdir,'x.py')}
    exec(compile(HELPERS,'h','exec'),ns)
    ns['hold_unit']('u-1','t1')
    assert ns['unit_free']('u-1','t1') is True
    assert ns['unit_free']('u-1','t2') is False
    inv=[{'unit':'u-1'},{'unit':'u-2'}]
    assert [u['unit'] for u in ns['filter_held'](inv,'t2')]==['u-2']
    assert len(ns['filter_held'](inv,'t1'))==2
    ns['hold_unit']('u-1','t1',-1)
    assert ns['unit_free']('u-1','t9') is True
    return 'ok'
def run(args,kit):
    mode=str(args.get('mode') or 'dry_run')
    core=str(args.get('path') or CORE)
    out={'ok':True,'applied':False,'compile_error':None,'backup':None,'selftest':None,'core':core}
    try:out['selftest']=selftest(DD)
    except Exception as e:out['selftest']='fail:'+repr(e)[:100]
    try:src=open(core,encoding='utf8').read()
    except OSError as e:
        out['ok']=False;out['compile_error']='read:'+repr(e)[:80];return out
    if MARK in src:
        out['already']=True;return out
    new=src.rstrip('\n')+'\n\n'+BLOCK
    try:compile(new,core,'exec')
    except SyntaxError as e:
        out['ok']=False;out['compile_error']='syntax:'+str(e)[:150];return out
    if mode!='apply':
        out['dry_run']=True;return out
    bk=core+'.bak_hold'
    shutil.copy2(core,bk);out['backup']=bk
    t=core+'.tmp'
    with open(t,'w',encoding='utf8') as f:f.write(new)
    os.replace(t,core)
    out['applied']=True;out['bytes']=len(new)
    return out
