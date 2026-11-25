def test(run,kit):
 a=run({'action':'record','hold':{'unit':'u','checkout_hash':'c'}},kit); assert a['ok']
 assert run({'action':'get'},kit)['holds'][-1]['unit']=='u'
 e=[{'seq':1,'kind':'transfer','data':{'unit':'u','checkout_hash':'c','tx_hash':'t'}},{'seq':2,'kind':'settle','data':{'unit':'u','checkout_hash':'c','tx_hash':'t'}}]
 assert run({'action':'reconcile','unit':'u','checkout_hash':'c','tx_hash':'t','ledger_entries':e},kit)['status']=='unresolved'
 assert run({'action':'reconcile','unit':'u','checkout_hash':'c','tx_hash':'t','ledger_entries':e,'complete_coverage':True},kit)['status']=='settled'
 e2=[{'seq':3,'kind':'transfer','data':{'unit':'u','checkout_hash':'c','tx_hash':'t'}}]
 assert run({'action':'reconcile','unit':'u','checkout_hash':'c','tx_hash':'t','ledger_entries':e2,'complete_coverage':True},kit)['status']=='paid_unsettled'
 assert run({'action':'reconcile','unit':'u','checkout_hash':'c','tx_hash':'x','ledger_entries':e,'complete_coverage':True},kit)['status']=='unmatched'
