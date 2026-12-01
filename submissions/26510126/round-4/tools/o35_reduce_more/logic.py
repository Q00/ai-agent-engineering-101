from pathlib import Path
import ast

def run(args,kit):
 p=Path('test_handler_choice_test.py');s=p.read_text();Path('test_o35_test_backup.txt').write_text(s)
 replacements=[("'test_handler_inventory.json'","F"),("'checkout_jwt'","J"),("'expires_at'","X"),("'name'","Y"),("'not_name'","Z"),("str(i)","str(i)"),("g(u,A1)","u.get(A1)"),("g(p,'id')","p.get('id')")]
 prefix=" F='test_handler_inventory.json';J='checkout_jwt';X='expires_at';Y='name';Z='not_name'\n"
 for a,b in replacements:s=s.replace(a,b)
 s=s.replace(" A0=",prefix+" A0=",1)
 ast.parse(s);p.write_text(s);return {'before':len(Path('test_o35_test_backup.txt').read_text()),'after':len(s)}