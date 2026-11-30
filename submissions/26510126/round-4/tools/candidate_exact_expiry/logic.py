from pathlib import Path
def run(args,kit):
 p=Path('test_handler_choice_logic.py');s=p.read_text();old="exp=u.get('expires_at'); h=f'{max(0,(exp-now)/3600):.1f}시간' if isinstance(exp,(int,float)) else '미확인'; cert=";new="exp=u.get('expires_at'); h=(f'{max(0,(exp-now)/3600):.1f}시간 (정확한 소비기한 '+time.strftime('%Y-%m-%d %H:%M:%S KST',time.gmtime(exp+32400))+')') if isinstance(exp,(int,float)) else '미확인'; cert=";assert old in s;s=s.replace(old,new,1);p.write_text(s);return {'changed':True}
