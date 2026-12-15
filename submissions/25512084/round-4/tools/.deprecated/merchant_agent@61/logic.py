import importlib.util,sys,os,re
def _m():
    p='data/merchant_v59.py';mt=os.path.getmtime(p)
    c=sys.modules.get('mv59')
    if c is not None and getattr(c,'_MT',None)==mt:return c
    s=importlib.util.spec_from_file_location('mv59',p)
    m=importlib.util.module_from_spec(s);s.loader.exec_module(m);m._MT=mt;sys.modules['mv59']=m;return m
def run(args,kit):
    a=dict(args)
    a['text']=re.sub(r'(?<![\d.])1\s*개(?=\s|$|[,.])','한 개',str(a.get('text') or ''))
    return _m().run(a,kit)
