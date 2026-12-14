def test(run,kit):
 r=run({'order':'o-test'},kit); assert all(k in r for k in ('sealed','ledger','bank','clearing'))