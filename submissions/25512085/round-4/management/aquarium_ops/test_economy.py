import unittest
import onj_economy as econ


class Economics(unittest.TestCase):
    def test_no_double_carry(self):
        self.assertEqual(econ.estimate("goods",10000,2000,0,6,0,0,1400),1400)
        self.assertEqual(econ.estimate("goods",10000,2000,0,6,0,0,None),1505)
        self.assertLess(econ.estimate("goods",10000,1000,0,0,0,0,None),0)
        self.assertLess(econ.estimate("food",2400,600,36,2,2,5000,None),0)
        self.assertLess(econ.estimate("food",2400,160,36,2,0,0,None),0)

    def test_new_target_is_within_owner_ceiling(self):
        for base in (1,2,3):
            for sold in range(8):
                h=dict(sold=sold,expired=0,missing=0,views=0,wins=0)
                target,_=econ.decide(base,"food",0,300,h,3)
                self.assertTrue(1<=target<=base)
                self.assertEqual(econ.decide(base,"food",0,-2,h,3)[0],0)
                self.assertEqual(econ.decide(base,"food",0,500,dict(h,views=4),2)[0],1)

    def test_reserved_clearance_is_excluded(self):
        row=dict(sku="G12345678",name="sample",grade="C",kind="goods",available_quantity=1,
                 quantity=1,sell_price=150000)
        catalog=dict(rows=[row],goods_carry=[dict(sku=row["sku"],hourly=1000)])
        owner=dict(goods_clearance_prices={row["sku"]:150000})
        evidence=econ.history([],{},[],None,10)
        offer=econ.clearance(catalog,evidence,[],owner,10)[0]
        self.assertEqual(offer["break_even_h"],6)
        self.assertEqual(offer["price"],150000)
        self.assertLess(offer["review_price"],offer["price"])
        row["available_quantity"]=0
        self.assertEqual(econ.clearance(catalog,evidence,[],owner,10),[])
