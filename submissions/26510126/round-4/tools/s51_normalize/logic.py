from pathlib import Path
def run(args,kit):
 p=Path('test_handler_choice_logic.py');s=p.read_text().replace('조건 맞으면|없으면 없다고', '조건 맞으면|없으면 없다고|남은 시간');p.write_text(s);return {'length':len(s)}