"""Test-only: load the STAGED sale_native/sale_service bytes under their real module names AND real file paths
(SALE/...), so HERE-relative constants and the HOLD class-file check behave exactly as after adoption. Live files are
never written. Must be imported before any module that imports sale_native/sale_service."""
import importlib.abc, importlib.util, sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
SALE = HERE.parent / 'OWNER_BATCH_1575881874717548565' / 'SALE_NATIVE_OPUS_20261201'


class _Loader(importlib.abc.SourceLoader):
    def __init__(self, real, staged):
        self.real, self.staged = str(real), staged

    def get_filename(self, fullname):
        return self.real

    def get_data(self, path):
        return self.staged.read_bytes() if path == self.real else Path(path).read_bytes()


def install():
    sys.path[:0] = [str(SALE), str(SALE.parent)]
    for name in ('sale_native', 'sale_service', 'sale_bootstrap'):
        if name in sys.modules:
            raise RuntimeError(name + ' already imported')
        real, staged = SALE / (name + '.py'), HERE / 'staged' / (name + '.py')
        spec = importlib.util.spec_from_loader(name, _Loader(real, staged), origin=str(real))
        mod = importlib.util.module_from_spec(spec); mod.__file__ = str(real)
        sys.modules[name] = mod
        spec.loader.exec_module(mod)
    assert Path(sys.modules['sale_service'].__file__).resolve() == (SALE / 'sale_service.py').resolve()
    assert hasattr(sys.modules['sale_service'], 'clearance_terms') and 'clearance' in sys.modules['sale_native'].gate.__code__.co_varnames


install()
