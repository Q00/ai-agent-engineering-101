from pathlib import Path
def run(args,kit):
 p=Path('test_handler_choice_logic.py');s=p.read_text(encoding='utf-8');old="p=entry.get('price') if isinstance(entry,dict) and entry.get('grade')==grade else None";new="p=(entry.get(grade) or {}).get('price') if isinstance(entry,dict) and isinstance(entry.get(grade),dict) else None";assert s.count(old)==1;s=s.replace(old,new);compile(s,'candidate','exec')
 if not kit.testing:p.write_text(s,encoding='utf-8')
 return {'ok':True}
