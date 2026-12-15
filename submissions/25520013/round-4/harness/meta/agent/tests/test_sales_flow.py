import sales_flow as sf,json,unittest
class Sales(unittest.TestCase):
    def test_unmet_prefix(self):
        texts=["조건에 맞는 재고가 없습니다.","환불 확인: 확인 중. 조건에 맞는 재고가 없습니다.","환불 확인: 확인 중. 쌀 5kg",None]
        self.assertEqual(sf.period([dict(ts=1,reply=t) for t in texts],[],[],2)["stockouts"],2)
    def test_match(self):
        talk=[{"ts":20,"from":"x","reply":"조건에 맞는 재고가 없습니다."},{"ts":21,"from":"x"},{"ts":30}]
        demand=[{"ts":21,"order_signed":True,"skus_offered":["G"],"ct":["a"]}]
        ledger=[dict(ts=t,kind="settle",data=dict(shop="lee-sungsoo",checkout_hash=k,amount=100)) for t,k in [(19,"a"),(22,"a"),(23,"b"),(30,"a")]]
        p=sf.period(talk,demand,ledger,30,10)
        self.assertEqual([p[k] for k in ("visitors","inquiries","stockouts","signed","matched","sales","revenue")],[1,2,1,1,1,2,200])
        self.assertIsNone(sf.period([],[],[],10)["share_pct"])
    def test_audit(self):
        r=[dict(action=t,ts=ts,observation=json.dumps(dict(result=f'G08f8a849 B 현재 {p} · 마감판매 0 n0'))) for t,ts,p in [('look',10,20),('price',12,30),('look',150,20)]]
        a=sf.audit(r,200)
        self.assertEqual(len(a["examples"]),1)
        self.assertEqual(len(a["flags"]),2)
    def test_card(self):
        stock=dict(units=[dict(unit=i,sku=i,grade="B",expires_at=exp) for i,exp in [('a',10),('b',20),('c',None)]])
        k=sf.coverage(stock,{x:dict(price=20) for x in 'abc'},{"b":dict(until=11)},{"products":[dict(sku="c",grade="B",price=19)]},10)
        self.assertEqual((k["available"],k["missing"],k["stale"]),(1,1,1))
    def test_revisit_margin(self):
        def event(t,who):
            return dict(ts=t,kind="settle",data=dict(shop="lee-sungsoo",buyer=who,amount=500,shop_fee=215,unit=who))
        book=[dict(sold=[dict(unit='A',cost=300)])]
        events=[event(10,'A'),event(22,'A'),event(24,'B')]
        r=sf.customer_outcomes([{"ts":21,"from":"A"}],events,book,30,10)
        self.assertEqual((r["prior_buyers"],r["returning"],r["repeat"],r["nonpositive"],r["margin"],r["margin_n"]),(1,1,1,1,-15,1))
    def test_queue(self):
        q={"entries":[1]}
        for ts,ok in [(1,True),(2,False),(10800,True)]:
            self.assertEqual(sf.enqueue(q,dict(candidate='판매 점검'),ts),ok)
        self.assertEqual(q["entries"],[1])
        self.assertEqual(len(q["candidates"]),2)
if __name__=='__main__':unittest.main()
