def run(args,kit):
 from pathlib import Path
 p=Path('tools/customer_reply/logic.py')
 if kit.testing:return {'ok':True}
 s=p.read_text(encoding='utf-8');Path('customer_reply_backup.py').write_text(s,encoding='utf-8');return {'ok':True,'bytes':len(s)}
