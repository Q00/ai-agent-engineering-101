def run(args, kit):
 s=open('tools/deskops/logic.py',encoding='utf-8').read(); n=args.get('needle','def pick_reply'); i=s.find(n)
 return {'found':i>=0,'text':s[max(0,i-300):i+6500] if i>=0 else '', 'test':open('tools/deskops/test.py',encoding='utf-8').read()[:3000]}
