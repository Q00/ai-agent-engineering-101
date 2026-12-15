def test(run,kit):
    import time
    g=run.__globals__;apply=g['apply'];now=time.time()
    src="CAP={'g78043c87':6990}\ndef p(s,ug,p):\n        if s in CAP:p=min(p,CAP[s])\n        return p\ndef allowed(s,ug,urgent,cost,p):\n    for x in [1]:\n        if not urgent and cost and net(p)<cost:continue\n        return True\n    return False\ndef net(p):return p-p//100-210\n"
    units=[{'sku':'G0746760c','grade':'C','expires_at':now+5000,'cost':3000,'list_price':5000},{'sku':'G0746760c','grade':'B','expires_at':now-1,'cost':3000,'list_price':5000}]
    out,ap,sk=apply(src,[{'sku':'g0746760c','grade':'C','price':1790}],units,now)
    assert len(ap)==1 and not sk,sk
    ns={};exec(out,ns)
    assert ns['p']('g0746760c','C',5000)==1790
    assert ns['allowed']('g0746760c','C',False,3000,1790)
    out2,ap2,sk2=apply(src,[{'sku':'g0746760c','grade':'C','price':100},{'sku':'bad','grade':'C','price':2000},{'sku':'g0746760c','grade':'B','price':2000},{'sku':'g0746760c','grade':'C','price':6000}],units,now)
    assert ap2==[],ap2
    assert {s['why'] for s in sk2}=={'no_recovery','sku','no_live_inventory','above_list'},sk2
    out3,ap3,_=apply(out,[{'sku':'g0746760c','grade':'C','price':1500}],units,now)
    ns3={};exec(out3,ns3)
    assert ns3['p']('g0746760c','C',5000)==1500
