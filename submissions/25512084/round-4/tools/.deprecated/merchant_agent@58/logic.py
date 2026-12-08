import importlib.util,sys
def _m():
    if 'mv58' in sys.modules:return sys.modules['mv58']
    s=importlib.util.spec_from_file_location('mv58','data/merchant_v58.py')
    m=importlib.util.module_from_spec(s);s.loader.exec_module(m);sys.modules['mv58']=m;return m
def run(args,kit):
    return _m().run(args,kit)
