from pathlib import Path
def run(args,kit):
 p=Path('test_s51_guard.py' if kit.testing else 'test_handler_choice_logic.py')
 if kit.testing:p.write_text("s=\"말고|제외|않|없으면|짧\"\nt=\"결제서 발급을 일시 중지하고 있습니다. \"\n")
 s=p.read_text().replace('말고|제외|않|없으면|짧',r'말고|제외|않|아닌|아니|금지|마세요|말아|보내지|발급하지|없이|없으면|짧|신선|fresh|시간|일\s*(?:이상|이내)|유통기한\s*\d|소비기한\s*\d|\d[\d,]*\s*(?:원|크레딧)|예산|최대|최소|미개봉|인증|무항생제|알레르기')
 s=s.replace('결제서 발급을 일시 중지하고 있습니다. ','조건을 확인해 주세요. ').replace('결제서 발급을 일시 중지했습니다. 재고와 상태를 확인하지 못했습니다.','재고와 결제 가능 여부를 확인하지 못했습니다.')
 compile(s,str(p),'exec');p.write_text(s);return {'length':len(s)}