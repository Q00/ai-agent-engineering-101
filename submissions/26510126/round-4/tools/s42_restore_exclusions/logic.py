from pathlib import Path

def run(args,kit):
 p=Path('test_s42_restore.txt' if kit.testing else 'test_handler_choice_logic.py')
 if kit.testing:p.write_text("def f():\n  unresolved=re.sub(r'nothing short-dated','',clean,flags=re.I) if short else clean\n")
 s=p.read_text(); anchor="  unresolved=re.sub(r'nothing short-dated','',clean,flags=re.I) if short else clean"
 assert anchor in s
 if '  short=bool(' not in s:s=s.replace(anchor,"  short=bool(re.search(r'짧|short.dated',t,re.I))\n"+anchor,1)
 compile(s,str(p),'exec');p.write_text(s);return {'ok':True,'file':str(p)}