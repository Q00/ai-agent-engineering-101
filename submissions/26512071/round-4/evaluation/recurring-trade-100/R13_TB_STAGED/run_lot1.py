import sys, unittest, importlib
sys.path.insert(0, '.')
import owner_batch as ob
ob.LOT_MAX = 1                       # single-unit path must behave exactly as before r13
for name in sys.argv[1:]:
    m = importlib.import_module(name)
    r = unittest.TextTestRunner(verbosity=0).run(unittest.defaultTestLoader.loadTestsFromModule(m))
    print(name, 'run', r.testsRun, 'fail', len(r.failures), 'err', len(r.errors))
    for t, tb in r.failures + r.errors: print('  ', t, tb.strip().splitlines()[-1][:160])
