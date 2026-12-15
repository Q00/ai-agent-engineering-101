"""Recorded genuine inventory schema; historical numbers are fixtures, not current liabilities."""
from pathlib import Path
import sys,json,unittest
D=Path(__file__).resolve().parents[1]
ROOT=D.parents[2]
sys.path[:0]=[str(D),str(ROOT),str(ROOT.parents[2]/'scripts/round4')]
import decision_transport_launch as dt

class ProjectionContract(unittest.TestCase):
 def test_documented_cost_and_storage_facts_survive_projection(self):
  raw={'round':4,'storage_due_with_next_lot':5238,'storage_per_day':0.12,
       'storage_charged_every_seconds':3600,'authorization':'secret-fixture',
       'units':[{'unit':'fixture-u','sku':'fixture-s','kind':'goods','cost':7742,'grade':'C',
                 'token':'secret-fixture'}]}
  got=dt.public_inventory(raw)
  self.assertEqual(got.get('storage_due_with_next_lot'),5238)
  self.assertEqual(got.get('storage_per_day'),0.12)
  self.assertEqual(got.get('storage_charged_every_seconds'),3600)
  self.assertEqual(got['units'][0].get('kind'),'goods')
  self.assertEqual(got['units'][0].get('cost'),7742)
  self.assertNotIn('secret-fixture',json.dumps(got))

if __name__=='__main__':unittest.main()
