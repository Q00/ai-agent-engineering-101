"""Run the existing sale/HOLD regression modules either against LIVE code (`live`) or with the STAGED rolling bytes
loaded under the real paths (`staged`). Output: one line per module with counts, then failure ids."""
import sys, types, unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
SALE = HERE.parent / 'OWNER_BATCH_1575881874717548565' / 'SALE_NATIVE_OPUS_20261201'
MODS = ['test_sale_native', 'test_sale_service', 'test_sale_service_slices', 'test_service_composition',
        'test_hold_identity_dispatch', 'test_parent_hold_http', 'test_parent_sdk_boot', 'test_parent_scope_boot',
        'test_parent_scope_negatives', 'test_parent_start_entry', 'test_hermes_correction', 'test_boundary_ownership',
        'test_boundary_toolbox', 'test_clearance_start']

mode = sys.argv[1]
if len(sys.argv) > 2:
    MODS = sys.argv[2:]
if mode == 'staged':
    sys.path.insert(0, str(HERE))
    import rolling_staged_import  # noqa: F401
    sys.modules['staged_import'] = types.ModuleType('staged_import')          # clearance test: use OUR staged bytes
    sys.modules['staged_import'].SALE = SALE
else:
    sys.path[:0] = [str(SALE), str(SALE.parent)]
    sys.modules['staged_import'] = types.ModuleType('staged_import')
    sys.modules['staged_import'].SALE = SALE
sys.path[:0] = [str(SALE / 'SALE_ACTIVATION_OPUS_20261201'), str(SALE), str(HERE.parent / 'CLEARANCE_KLEENEX_20261201')]
fails = []
for m in MODS:
    try:
        suite = unittest.defaultTestLoader.loadTestsFromName(m)
    except Exception as e:
        print(m, 'IMPORT_ERROR', type(e).__name__, str(e)[:150]); continue
    r = unittest.TextTestRunner(stream=open(HERE / ('reg_%s_%s.txt' % (mode, m)), 'w', encoding='utf-8'), verbosity=1).run(suite)
    print(m, 'ran', r.testsRun, 'fail', len(r.failures), 'err', len(r.errors), 'skip', len(r.skipped))
    fails += [t.id() for t, _ in r.failures + r.errors]
print('FAILED_IDS', fails)
