from pathlib import Path

def run(args,kit):
 p=Path('test_s34_edit.py' if kit.testing else 'test_handler_choice_logic.py')
 if kit.testing: p.write_text("cg=cert.get('grade') if isinstance(cert,dict) else None\nbuy=len(codes)==1 and '결제서' in text\n",encoding='utf-8')
 s=p.read_text(encoding='utf-8')
 s=s.replace("cg=cert.get('grade') if isinstance(cert,dict) else None", "cg=(cert.get('cert',cert).get('grade') if isinstance(cert.get('cert',cert),dict) else None) if isinstance(cert,dict) else None")
 s=s.replace("buy=len(codes)==1 and '결제서' in text", "buy=not re.search(r'맞으면|괜찮으면|안팎|정도|원|크레딧|등급|사이즈|크기|기한|시간|신선|fresh',text,re.I) and len(codes)==1 and '결제서' in text")
 p.write_text(s,encoding='utf-8'); return {'length':len(s),'path':str(p)}
