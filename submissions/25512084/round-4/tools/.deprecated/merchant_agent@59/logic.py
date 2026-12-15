import importlib.util,sys
def _m():
    if 'mv59' in sys.modules:return sys.modules['mv59']
    s=importlib.util.spec_from_file_location('mv59','data/merchant_v59.py')
    m=importlib.util.module_from_spec(s);s.loader.exec_module(m);sys.modules['mv59']=m;return m
def run(args,kit):
    return _m().run(args,kit)
