from pathlib import Path

def run(args,kit):
 p=Path('test_handler_choice_logic.py'); s=p.read_text()
 s=s.replace("  grade=re.findall(r'([ABC])\\s*등급',t,re.I)","  excluded=re.findall(r'([ABC])\\s*등급(?:은|는|을|를)?\\s*(?:제외|말고|빼고|아닌|아니)',t,re.I)\n  clean=re.sub(r'[ABC]\\s*등급(?:은|는|을|를)?\\s*(?:제외|말고|빼고|아닌|아니)', '', t, flags=re.I)\n  short=bool(re.search(r'(?:짧은|짧게|짧|short)[^.!?]{0,15}(?:안|말고|제외|싫|not|nothing)|nothing short-dated',t,re.I))\n  grade=re.findall(r'([ABC])\\s*등급',clean,re.I)")
 s=s.replace("  bad=re.search(r'안팎", "  bad=re.search(r'안팎")
 s=s.replace(",t,re.I)\n  buy=not bad", ",re.sub(r'(?:짧은|짧게|짧)[^.!?]{0,15}(?:안|말고|제외|싫)', '', clean) if short else clean,re.I)\n  buy=not bad",1)
 s=s.replace("   if len(grade)>1", "   if u.get('grade','').upper() in [x.upper() for x in excluded]:return False\n   if short and (not isinstance(u.get('expires_at'),(int,float)) or u['expires_at']-now<43200):return False\n   if len(grade)>1",1)
 p.write_text(s); return {'ok':True,'excluded': 'excluded=re.findall' in s, 'short': 'if short and' in s}
