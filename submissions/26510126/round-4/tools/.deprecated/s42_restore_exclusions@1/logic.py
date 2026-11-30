from pathlib import Path

def run(args,kit):
 p=Path('test_s42_restore.txt' if kit.testing else 'test_handler_choice_logic.py')
 if kit.testing:p.write_text("  grade=re.findall(r'([ABC])\\s*등급',t,re.I)\n  bad=re.search(r'안팎|사이즈|크기|신선|fresh|제외|말고|빼고|않|아니|마세요|등급만|안\\s*(?:할|사|구매)|하지 않|구매하지|짧|대체|냉동',t,re.I)\n  def meets(u):\n   if len(grade)>1: return False\n")
 s=p.read_text();a="  grade=re.findall(r'([ABC])\\s*등급',t,re.I)";b="  excluded=re.findall(r'([ABC])\\s*등급(?:은|는|을|를)?\\s*(?:제외|말고|빼고|아닌|아니)',t,re.I)\n  clean=re.sub(r'[ABC]\\s*등급(?:은|는|을|를)?\\s*(?:제외|말고|빼고|아닌|아니)', '', t, flags=re.I)\n  grade=re.findall(r'([ABC])\\s*등급',clean,re.I)"
 assert s.count(a)==1;s=s.replace(a,b,1)
 s=s.replace("bad=re.search(r'안팎|사이즈|크기|신선|fresh|제외|말고|빼고|않|아니|마세요|등급만|안\\s*(?:할|사|구매)|하지 않|구매하지|짧|대체|냉동',t,re.I)","bad=re.search(r'안팎|사이즈|크기|신선|fresh|제외|말고|빼고|않|아니|마세요|등급만|안\\s*(?:할|사|구매)|하지 않|구매하지|대체|냉동',re.sub(r'(?:짧은|짧게|짧|short.dated)\\s*(?:기한|상품|제품|물건)?\\s*(?:은|는|이|가)?\\s*(?:말고|제외|빼고|싫|안|아니|없|금지|no|not)?','',clean,flags=re.I),re.I)")
 marker='  def meets(u):\n';assert s.count(marker)==1;s=s.replace(marker,marker+"   if u.get('grade','').upper() in [x.upper() for x in excluded]:return False\n   if re.search(r'짧|short.dated',t,re.I) and (not isinstance(u.get('expires_at'),(int,float)) or u['expires_at']-now<43200):return False\n",1)
 if not kit.testing:compile(s,str(p),'exec')
 p.write_text(s);return {'ok':True,'file':str(p)}