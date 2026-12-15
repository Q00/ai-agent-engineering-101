"""Reject-only parent acceptance: an old lot's valid price must not authorize a newly stocked unit."""
import pathlib,sys,unittest
ROOT=pathlib.Path(__file__).resolve().parents[2];sys.path[:0]=[str(ROOT/'evaluation/market-pricing-claude'),str(ROOT)]
import test_price_consumers as C
class NewLotGate(C.Consumers):
 def test_new_inventory_unit_cannot_consume_old_unit_cost_and_proposal(self):
  self.good();self.activate()
  old={'u-e5500db82f4b':'C','u-dd53f4c44960':'C'}
  self.assertEqual(C.pr.price_for(self.root,C.TI,legacy=20000,grades=old),9692)
  fresh={'u-e5500db82f4b':'C','u-new-physical-restock-unit':'C'}
  self.assertIsNone(C.pr.price_for(self.root,C.TI,legacy=20000,grades=fresh))
  self.assertEqual(C.pr.price_for(self.root,C.K,legacy=7500,grades=fresh),7300)
if __name__=='__main__':unittest.main()
