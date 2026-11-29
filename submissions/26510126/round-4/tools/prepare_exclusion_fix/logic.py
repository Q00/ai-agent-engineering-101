from pathlib import Path
def run(args,kit):
 p=Path('customer_handler_v93_impl.py').read_text(encoding='utf-8')
 old='not isinstance(exp,(int,float)) or exp<=now'
 new="((not isinstance(exp,(int,float)) or exp<=now) if u.get('kind')!='goods' else (exp is not None and (not isinstance(exp,(int,float)) or exp<=now)))"
 assert old in p
 p=p.replace(old,new,1).replace('and exp-now<43200','and (not isinstance(exp,(int,float)) or exp-now<43200)')
 p=p.replace("else '미확인'\n  return f", "else ('기한 없음' if u.get('kind')=='goods' and exp is None else '미확인')\n  return f")
 p=p.replace('만료까지 {left}시간','만료까지 {left}'+"{'시간' if isinstance(left,(int,float)) else ''}")
 p=p.replace('보관 상태 등 기타 사항은 확인하지 않았습니다.','사이즈, 보관 상태 등 기타 사항은 확인하지 않았습니다.')
 Path('test_handler_choice_logic.py').write_text(p,encoding='utf-8')
 return {'ok':True}
