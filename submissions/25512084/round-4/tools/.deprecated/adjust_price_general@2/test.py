def test(run,kit):
 import time
 g=run.__globals__;transform=g['transform'];now=time.time();src="CAP={'g78043c87':6990,'g02f9f99c':6400}\ndef f(s,ug,p):\n        if s in CAP:p=min(p,CAP[s])\n        return p\n"
 units=[{'sku':'G78043c87','grade':'B','expires_at':now+30000,'cost':6233},{'sku':'G02f9f99c','grade':'C','expires_at':now+30000,'cost':10456}]
 assert g['rows']({'body':{'units':units}})==units
 a=transform(src,'g78043c87','B',7000,units,now);a=transform(a,'g02f9f99c','C',6400,units,now)
 ns={};exec(a,ns);assert ns['f']('g78043c87','B',10000)==7000;assert ns['f']('g78043c87','C',10000)==6990;assert ns['f']('g02f9f99c','C',14500)==6400
 for sku,grade,price in [('g78043c87','B',1),('g02f9f99c','B',6400),('g02f9f99c','C',4699)]:
  try:transform(src,sku,grade,price,units,now);assert False
  except ValueError:pass
 units[0]['expires_at']=now+200000;units[0]['cost']=7000
 try:transform(src,'g78043c87','B',6508,units,now);assert False
 except ValueError:pass
