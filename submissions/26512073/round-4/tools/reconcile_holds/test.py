def test(run,kit):
 a=run({'action':'record','hold':{'unit':'test-u','checkout_hash':'test-c','price':100}},kit); assert a['ok']
 assert run({'action':'get'},kit)['holds'][-1]['status']=='issued'
 r=run({'action':'reconcile','unit':'test-u','checkout_hash':'test-c','ledger_entries':[{'kind':'payment','checkout_hash':'test-c','tx_hash':'test-t'}]},kit); assert r['status']=='paid_unsettled'
 r=run({'action':'reconcile','unit':'test-u','checkout_hash':'test-c','ledger_entries':[{'kind':'settlement','unit':'test-u','checkout_hash':'test-c'}]},kit); assert r['status']=='settled'
 assert run({'action':'reconcile','unit':'none','checkout_hash':'none','ledger_entries':[]},kit)['status']=='unmatched'
