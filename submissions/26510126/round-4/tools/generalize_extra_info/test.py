from pathlib import Path
def test(run,kit):
 Path('test_extra_info_copy.txt').write_text("x='a'+' 결제서를 보내드립니다.'+' 보관·포장 상태는 확인하지 않았습니다.'\n")
 assert run({},kit)['length']>0