"""Test-only: load the STAGED sale_native / sale_service / candidate_hold_maintenance bytes under their real module
names AND real file paths (SALE/...), so HERE-relative constants and the HOLD class-file checks behave exactly as after
adoption. Live files are never written. Must be imported before any module that imports them."""
import importlib.abc, importlib.util, sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
SALE = HERE.parent / 'OWNER_BATCH_1575881874717548565' / 'SALE_NATIVE_OPUS_20261201'
STAGED = {'sale_native': 'sale_native.py', 'sale_service': 'sale_service.py',
          'candidate_hold_maintenance': 'candidate_hold_maintenance.py'}


class _Loader(importlib.abc.SourceLoader):
    def __init__(self, real, staged):
        self.real, self.staged = str(real), staged

    def get_filename(self, fullname):
        return self.real

    def get_data(self, path):
        return self.staged.read_bytes() if path == self.real else Path(path).read_bytes()


def install():
    sys.path[:0] = [str(SALE), str(SALE.parent), str(HERE)]
    for name in ('sale_native', 'sale_service', 'sale_bootstrap', 'candidate_hold_maintenance'):
        if name in sys.modules:
            raise RuntimeError(name + ' already imported')
        real = SALE / (name + '.py')
        staged = HERE / 'staged' / STAGED[name] if name in STAGED else real
        spec = importlib.util.spec_from_loader(name, _Loader(real, staged), origin=str(real))
        mod = importlib.util.module_from_spec(spec); mod.__file__ = str(real)
        sys.modules[name] = mod
        spec.loader.exec_module(mod)
    for name in ('rolling', 'rolling_select'):           # r5: staged offer builder / selection under real HERE paths
        if name in sys.modules:
            raise RuntimeError(name + ' already imported')
        real, staged = HERE / (name + '.py'), HERE / 'staged' / (name + '.py')
        spec = importlib.util.spec_from_loader(name, _Loader(real, staged), origin=str(real))
        mod = importlib.util.module_from_spec(spec); mod.__file__ = str(real)
        sys.modules[name] = mod
        spec.loader.exec_module(mod)
    assert hasattr(sys.modules['sale_service'], 'SCHEMA_V2') and hasattr(sys.modules['candidate_hold_maintenance'], 'phase_unit_problem')
    assert 'held' in sys.modules['sale_native'].gate.__code__.co_varnames


install()
