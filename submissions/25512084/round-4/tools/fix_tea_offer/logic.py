def run(args,kit):
 p='data/merchant_v59.py'
 s=open(p,encoding='utf-8').read()
 old="if op<=p and op>=int(p*0.70) and net(op)>0 and (urgent or net(op)>=int(u.get('cost',0) or 0) or (s=='g0746760c' and ug=='C' and op>=2200)):"
 new="if op<=p and net(op)>0 and ((s=='g0746760c' and ug=='C' and op>=1900) or (op>=int(p*0.70) and (urgent or net(op)>=int(u.get('cost',0) or 0)))):"
 if old in s:
  s=s.replace(old,new);open(p,'w',encoding='utf-8').write(s);return {'updated':True}
 return {'updated':False,'already':new in s}
