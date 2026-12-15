def test(run,kit):
 c=run.__globals__['change']
 s="SYN={'쌀':['쌀']}\n"
 t=c(s)
 assert "'가자미':['가자미']" in t and c(t)==t
 assert c("SYN={'쌀':['쌀']}")!=s
 try:c('x=1')
 except ValueError:pass
 else:assert False
