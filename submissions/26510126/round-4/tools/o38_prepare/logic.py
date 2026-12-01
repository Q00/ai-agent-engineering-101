from pathlib import Path
import re
def run(args,kit):
 s=Path('tools/customer_handler/logic.py').read_text()
 a=s.index('  if re.search(r"\\b[2-9]\\s*개",t):clean += " 조건"')
 b=s.index('   def named(u):',a)
 s=s[:a]+'''  if re.search(r"결제서",t) and re.search(r"보내|발급|부탁",t) and not re.search(r"안 사고|금지|마세요|말아|보내지|발급하지|알레르기|미개봉|(?:\\d[\\d,]*\\s*(?:원|크레딧)|예산|최대|최소|이상|이하|미만|초과)|(?:유통기한|소비기한|남은)\\s*\\d|\\d+\\s*(?:시간|일)\\s*(?:이상|이내)|(?:사이즈|치수)\\s*\\d|\\d+\\s*(?:mm|호)|(?:인증|증명서)\\s*(?:필수|있어야|있는)|(?:또는|혹은|아니면|거나)",clean,re.I):
'''+s[b:]
 Path('test_o38_logic.py').write_text(s)
 return {'length':len(s),'path':'test_o38_logic.py'}
