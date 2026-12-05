import importlib.util, sys, os
D, W = sys.argv[1], sys.argv[2]
os.chdir(W)
def load(n, p):
    s = importlib.util.spec_from_file_location(n, p); m = importlib.util.module_from_spec(s); s.loader.exec_module(m); return m
L = load('l', os.path.join(D, 'logic.py')); T = load('t', os.path.join(D, 'test.py'))
class K:
    testing = True; name = 'choo-chu'; shop_url = 'x'; market = 'x'
    def sign_jwt(self, p, r): return 'h.' + str(p['price']) + '.s'
    def token(self, r): return ''
T.test(L.run, K())
print('PASS', D, 'in', W)
