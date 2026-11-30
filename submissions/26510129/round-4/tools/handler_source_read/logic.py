from pathlib import Path
def run(args,kit):
 p=args['file'];assert p in ('handler_v16_logic.py','handler_v16_test.py');s=Path(p).read_text(encoding='utf8');return {'length':len(s),'text':s[args.get('start',0):args.get('end',3000)]}
