from pathlib import Path
import ast
def run(args,kit):
 p=Path('test_handler_choice_logic.py');s=Path('tools/customer_handler/logic.py').read_text()
 needle='  clean=re.sub(r"다른'
 i=s.index(needle)
 insert='''  def excluded(q):
   return bool(re.search(re.escape(q)+r"\\s*(?:은|는|이|가|을|를)?\\s*(?:말고|제외|빼고|아닌)",t))
  positive=[q for q in asked if not excluded(q)]
  generic_match=[]
  if re.search(r"결제서",t) and re.search(r"부탁|보내|발급",t):
   for u in units:
    name=u.get('name',''); terms=[q for q in positive if len(q)>=2 and q in name]
    weights=re.findall(r"(\\d+(?:\\.\\d+)?)\\s*(kg|g)",t,re.I)
    nweights=re.findall(r"(\\d+(?:\\.\\d+)?)\\s*(kg|g)",name,re.I)
    def grams(x):return float(x[0])*(1000 if x[1].lower()=='kg' else 1)
    if terms and (not weights or nweights and any(grams(a)==grams(b) for a in weights for b in nweights)):
     generic_match.append(u)
'''
 s=s[:i]+insert+s[i:]
 s=s.replace('  short=bool(re.search(r"짧",clean))','  clean=re.sub(r"[가-힣]+\\s*(?:은|는|이|가|을|를)?\\s*(?:말고|제외|빼고|아닌)","",clean)\n  short=bool(re.search(r"짧",clean))',1)
 s=s.replace('matches=[u for u in units if named(u) and', 'matches=[u for u in units if (named(u) or u in generic_match and len({v.get(\'sku\') for v in generic_match})==1) and',1)
 ast.parse(s);Path('test_s54_general_checkout.py' if kit.testing else str(p)).write_text(s);return {'ok':True,'bytes':len(s)}
