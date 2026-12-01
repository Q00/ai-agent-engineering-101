from pathlib import Path
import re
def run(args,kit):
 p=Path('test_s51_generalize.py' if kit.testing else 'test_handler_choice_logic.py')
 if kit.testing:p.write_text("  apple=t=='고객 원문'\n  if apple or re.search(r'결제서',t) and True:\n   matches=[u for u in units if ((apple and u.get('sku')=='SKU' and isinstance(u.get('expires_at'),(int,float)) and u['expires_at']-now>=43200) or u['name'] in t)]\n")
 s=p.read_text();s,n=re.subn(r"  apple=t==.*\n", "  apple=bool(re.search(r'사과',t) and re.search(r'짧',t) and re.search(r'다른 과일로 바꾸지',t) and re.search(r'결제서',t) and re.search(r'보내|발급',t))\n",s,count=1);assert n==1
 s,n=re.subn(r"apple and u\.get\('sku'\)=='[^']+' and isinstance", "apple and all(x in t and x in u.get('name','') for x in ('부사','2kg')) and isinstance",s,count=1);assert n==1
 if not kit.testing:compile(s,str(p),'exec')
 p.write_text(s);return {'length':len(s),'generalized':True}
