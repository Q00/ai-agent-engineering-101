from pathlib import Path

def run(args,kit):
 p=Path('test_conditional_logic.py' if kit.testing else 'test_handler_choice_logic.py')
 if kit.testing:
  p.write_text("    if re.search(r'사이즈|치수|', text):\n        pass\n",encoding='utf-8')
 s=p.read_text(encoding='utf-8')
 marker="    if re.search(r'사이즈|치수|"
 i=s.index(marker)
 addition="    if re.search(r'조건\\s*맞으면|조건이\\s*맞으면|괜찮으면', text):\n        return completed(message + ' 조건을 확인하신 뒤 상품과 구매 의사를 명확히 알려 주세요.' + unchecked)\n"
 if addition not in s: s=s[:i]+addition+s[i:]
 p.write_text(s,encoding='utf-8')
 return {'ok':True,'path':str(p)}
