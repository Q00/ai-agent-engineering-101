def run(args,kit):
 p='data/merchant_v59.py'
 s=open(p,encoding='utf8').read()
 old="(s=='g0746760c' and ug=='C' and op>=1900)"
 new="((s=='g0746760c' and ug=='C' and op>=1900) or (s=='g02f9f99c' and ug=='C' and op>=4700))"
 if old in s and new not in s:
  s=s.replace(old,new);open(p,'w',encoding='utf8').write(s);return {'updated':True}
 return {'updated':False,'already':new in s}
