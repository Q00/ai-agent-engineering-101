import os, importlib.util
from pathlib import Path
_CACHE=None

def _load():
    global _CACHE
    for start in (Path.cwd(),Path(__file__).resolve().parent):
        for root in (start,*start.parents):
            p=root/'data'/'merchant_grade_info.py'
            if not p.is_file():continue
            stamp=(str(p),p.stat().st_mtime_ns)
            if _CACHE is not None and _CACHE[0]==stamp:return _CACHE[1]
            spec=importlib.util.spec_from_file_location('merchant_grade_info',p)
            m=importlib.util.module_from_spec(spec)
            exec(compile(p.read_text(),str(p),'exec'),m.__dict__)
            if not callable(m.run):raise RuntimeError('candidate missing run')
            _CACHE=(stamp,m);return m
    raise RuntimeError('candidate not found')

def _run(args,kit,load):
    try:return load().run(args,kit)
    except Exception:return {'reply':'지금 주문 확인이 지연되고 있습니다. 잠시 후 다시 말씀해 주세요.','state':'input_required'}

def run(args,kit):return _run(args,kit,_load)
