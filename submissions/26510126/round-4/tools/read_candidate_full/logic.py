from pathlib import Path
def run(args,kit):
 p='test_handler_choice_logic.py' if args.get('part')=='logic' else 'test_handler_choice_test.py'
 s=Path(p).read_text(encoding='utf-8'); a=int(args.get('offset',0)); n=int(args.get('limit',12000)); return {'length':len(s),'text':s[a:a+n]}
