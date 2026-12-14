import os, glob

def run(args,kit):
 paths=glob.glob('tools/.deprecated/**/answer_buyer*/logic.py',recursive=True)+glob.glob('tools/.deprecated/**/logic.py',recursive=True)
 needle='첫 구매·회원 10% 할인. '
 for path in paths:
  try:
   with open(path,encoding='utf-8') as f: source=f.read()
   if needle not in source or "replied.json" not in source: continue
   source=source.replace(needle,'')
   ns={'__file__':path}
   exec(compile(source,path,'exec'),ns)
   return ns['run'](args,kit)
  except FileNotFoundError:
   continue
 return {'error':'이전 도구 원본을 찾지 못해 게시하지 않았습니다.'}
