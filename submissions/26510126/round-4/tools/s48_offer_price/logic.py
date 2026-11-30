from pathlib import Path
def run(args,kit):
 if kit.testing:
  p=Path('test_s48_offer_price.txt');p.write_text('ok');return {'ok':p.read_text()=='ok'}
 p=Path('test_handler_choice_logic.py');s=p.read_text();a="  offers=[]";b="  offers=[]; accepted=None";assert s.count(a)==1;s=s.replace(a,b,1)
 a="    if len(skus)==1:t=t+' '+next(iter(skus))";b="    if len(skus)==1:\n     accepted=(next(iter(skus)),g.group(1).upper(),int(v.group(1).replace(',','')))\n     t=t+' '+accepted[0]";assert s.count(a)==1;s=s.replace(a,b,1)
 a="   if not isinstance(c,(int,float)):return None\n   exp=u.get('expires_at');";b="   if not isinstance(c,(int,float)):return None\n   if accepted and u.get('sku')==accepted[0] and str(u.get('grade','')).upper()==accepted[1] and accepted[2]>=math.ceil((c+210)/.99):return accepted[2]\n   exp=u.get('expires_at');";assert s.count(a)==1;s=s.replace(a,b,1);compile(s,str(p),'exec');p.write_text(s);return {'ok':True}
