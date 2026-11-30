from pathlib import Path

def run(args,kit):
 p=Path('test_ambiguous_fix.txt' if kit.testing else 'test_handler_choice_logic.py')
 if kit.testing:
  p.write_text('    if re.search(r\'사이즈|치수|\n',encoding='utf-8')
 s=p.read_text(encoding='utf-8')
 marker="    if re.search(r'사이즈|치수|"
 i=s.index(marker)
 add="    if re.search(r'조건\\s*맞으면|괜찮으면', text):\n        return completed(message + ' 조건과 구매할 상품을 명확히 확인해 주세요.' + unchecked)\n"
 if add not in s: s=s[:i]+add+s[i:]
 p.write_text(s,encoding='utf-8')
 return {'ok':True,'inserted':add in s}
