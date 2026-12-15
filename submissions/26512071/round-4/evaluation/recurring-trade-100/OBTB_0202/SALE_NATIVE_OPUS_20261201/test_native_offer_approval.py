"""Rejected V1 diagnostic fixture (negative-only), plus replacement V2 genuine producer/reader suite.
Original stand-in tests preserved in completion_receipts/boot_composition/REJECTED_STANDIN_TESTS_V1.py.txt."""
import io
import json
import shutil
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

HERE = Path(__file__).resolve().parent
D = HERE.parent
ROOT = D.parents[2]
KIT = ROOT.parents[2] / 'scripts' / 'round4'
sys.path[:0] = [str(HERE), str(D), str(ROOT), str(KIT)]
import agent_kit  # noqa: E402
import native_offer_approval as noa  # noqa: E402

REAL_STAGE = Path('C:/Users/qkrgk/AppData/Local/hermes/cache/scratch/native-price-staging-1796087591891812000')
P = 15000           # FIXTURE native value only; not a claim about any real producer output
NOW = 1796087800.0


class Resp(io.BytesIO):
    def __enter__(self):
        return self

    def __exit__(self, *a):
        return False


def fixture_stage(td, price=P, fetched_at=NOW - 100, grade='C', reader_src=REAL_STAGE / 'price_reader.py'):
    st = Path(td) / 'stage'
    st.mkdir()
    shutil.copyfile(reader_src, st / 'price_reader.py')
    shutil.copyfile(REAL_STAGE / 'adaptive_price_bounds.json', st / 'adaptive_price_bounds.json')
    inv = {'ok': True, 'fetched_at': fetched_at,
           'raw': {'ok': True, 'units': [{'unit': noa.UNIT, 'sku': noa.SKU, 'grade': grade, 'qty': 1}]}}
    (st / 'authenticated_inventory_private.json').write_text(json.dumps(inv), encoding='utf-8')
    res = {'private_stage': str(st), 'publication': False, 'root_activation_changed': False,
           'native_price': price, 'native_basis': 'market', 'proposal_status': 'accepted',
           'private_reader_mode': 'active', 'private_reader_price': price, 'ledger_complete': True,
           'ledger_error': None, 'cost_upper': 14555.175, 'original_rule_sha256': noa.PRODUCER_SHA,
           'fresh_runtime_handoff_cost_check': {'acquisition_paid_plus_gas': 8757.175, 'due_upper': 5729,
                                                'future_storage_upper': 69}}
    (st / 'RESULT.json').write_text(json.dumps(res), encoding='utf-8')
    return st


from test_native_candidate_evidence import EvidenceTests

if __name__ == "__main__":
    unittest.main()
