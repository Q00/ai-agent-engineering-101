from pathlib import Path
def run(args,kit):
 p=Path('test_handler_choice_test.py'); s=p.read_text(); old=s
 s=s.replace("u.get('name','')","n").replace("p.get('item')","item").replace("out.get('reply','')","reply")
 s=s.replace("    if i==57:","    n=u.get('name',''); item=p.get('item'); reply=out.get('reply','')\n    if i==57:")
 # All early uses of item precede initialization; restore those.
 a=s.index("    n=u.get('name','')"); s=s[:a].replace('item in accepted',"p.get('item') in accepted").replace("==item", "==p.get('item')")+s[a:]
 p.write_text(s); return {'before':len(old),'after':len(s)}
