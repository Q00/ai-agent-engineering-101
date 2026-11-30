from pathlib import Path
def run(args,kit):
 s=Path('test_handler_choice_test.py').read_text(encoding='utf-8'); a=int(args.get('offset',0)); n=int(args.get('limit',700)); return {'length':len(s),'text':s[a:a+n]}
