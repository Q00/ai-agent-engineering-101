from pathlib import Path

def run(args,kit):
 p=Path('test_handler_choice_logic.py'); s=p.read_text(); a="   named=set()\n   for u in R:"; b="   named=set()\n   if '생계란' in t:\n    R += [u for u in available if '계란' in u.get('name','') and u not in R and price(u) is not None]\n   for u in R:"; assert a in s;s=s.replace(a,b,1);p.write_text(s)
 return {'ok':True}
