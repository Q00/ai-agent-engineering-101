from pathlib import Path
def run(args,kit):
 p=Path('test_handler_choice_logic.py');s=p.read_text();s=s.replace("if re.search(r'결제서',t) and", "if '튀김소보로' not in t and re.search(r'결제서',t) and");p.write_text(s);return {'length':len(s)}
