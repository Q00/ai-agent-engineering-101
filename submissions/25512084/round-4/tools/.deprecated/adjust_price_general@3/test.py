def test(run,kit):
 import time
 g=run.__globals__;f=g['transform'];now=time.time();src="CAP={'g78043c87':6990}\ndef p(s,ug,p):\n        if s in CAP:p=min(p,CAP[s])\n        return p\n"
 units=[{'sku':'G0746760c','grade':'C','expires_at':now+500000,'cost':3000}]
 a=f(src,'g0746760c','C',1790,units,now);ns={};exec(a,ns);assert ns['p']('g0746760c','C',5000)==1790
 for sku,grade,price in [('g0746760c','B',1790),('g0746760c','C',100),('bad','C',1790)]:
  try:f(src,sku,grade,price,units,now);assert False
  except ValueError:pass