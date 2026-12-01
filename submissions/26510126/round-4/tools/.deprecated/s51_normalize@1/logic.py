from pathlib import Path
def run(args,kit):
 p=Path('test_handler_choice_logic.py');s=p.read_text();s=s.replace("if '튀김소보로' not in t and re.search(r'결제서',t)","if '튀김소보로' not in t and re.search(r'결제서',t)");s=s.replace(",t):\n   matches=[u for u in units",",re.sub(r'조건 맞으면|없으면 없다고', '',t)):\n   matches=[u for u in units",1);p.write_text(s);return {'length':len(s)}
