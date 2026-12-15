def test(run,kit):
 import time
 g=run.__globals__;f=g['transform'];now=time.time();src="CAP={'g78043c87':6990}\ndef p(s,ug,p):\n        if s in CAP:p=min(p,CAP[s])\n        return p\ndef allowed(s,ug,urgent,cost,p):\n        if not urgent and cost and net(p)<cost:continue\n"
 src=src.replace('continue','return False')
 src=src.replace('if not urgent and cost and net(p)<cost:return False','if not urgent and cost and net(p)<cost:continue')
 src=src[:src.index('def allowed')]+"def allowed(s,ug,urgent,cost,p):\n    for x in [1]:\n        if not urgent and cost and net(p)<cost:continue\n        return True\n    return False\ndef net(p):return p-p//100-210\n"
 units=[{'sku':'G0746760c','grade':'C','expires_at':now+500000,'cost':3000}]
 a=f(src,'g0746760c','C',1790,units,now);ns={};exec(a,ns);assert ns['p']('g0746760c','C',5000)==1790;assert ns['allowed']('g0746760c','C',False,3000,1790);assert not ns['allowed']('g0746760c','B',False,3000,1790)
 for sku,grade,price in [('g0746760c','B',1790),('g0746760c','C',100)]:
  try:f(src,sku,grade,price,units,now);assert False
  except ValueError:pass