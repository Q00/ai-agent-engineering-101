from pathlib import Path
def run(args,kit):
 p=Path('test_handler_choice_test.py'); s=p.read_text(); s=s.replace("p.get('item')=='Ga3762b06'", "p.get('item')=='Ga3762b06' and '907g' in u.get('name','') and '1통' in u.get('name','')"); s=s.replace("p.get('item')=='G97c3d80d' and '튀김소보로'", "p.get('item')=='G97c3d80d' and all(x in u.get('name','') for x in ('찌개용','돼지고기','1kg')) and '튀김소보로'"); compile(s,str(p),'exec'); p.write_text(s); return {'test_length':len(s),'logic_length':len(Path('test_handler_choice_logic.py').read_text())}
