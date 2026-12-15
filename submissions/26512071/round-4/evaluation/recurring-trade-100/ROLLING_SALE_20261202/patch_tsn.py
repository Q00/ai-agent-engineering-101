import sys
sys.path.insert(0, '.')
from patchlib import patch
patch('staged/test_sale_native.py', [(
"""        other['unit'] = 'u-0000000000aa'
        self.market.units = [other, real_unit()]                   # native would pick the first one""",
"""        other['unit'] = 'u-0000000000aa'
        other['cert']['cert']['unit'] = 'u-0000000000aa'           # bound to its own unit: native WOULD pick it first
        self.market.units = [other, real_unit()]                   # (ROLLING_SALE: gate mirrors the issuer's pick)""")])
