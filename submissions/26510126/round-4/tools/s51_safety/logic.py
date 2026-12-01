from pathlib import Path
def run(args,kit):
 p=Path('test_handler_choice_logic.py');s=p.read_text().replace('말고|제외|않|','말고|제외|안 사고|이나|않|').replace("return {'reply':info(u)+' 결제서를 보내드립니다.","return {'reply':info(u)+(' · 정확한 소비기한 '+time.strftime('%Y-%m-%d %H:%M KST',time.gmtime(ex+32400)) if isinstance(ex,(int,float)) else '')+' 결제서를 보내드립니다.");p.write_text(s);return {'length':len(s)}