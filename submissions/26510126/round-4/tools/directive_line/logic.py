from pathlib import Path
def run(args,kit):
 if kit.testing:
  p=Path('test_directive_line.jsonl');p.write_text('ok\n');return {'text':p.read_text().strip()}
 f=args.get('file'); n=int(args.get('line',0));
 if f not in ('logs/nudges.jsonl','logs/talk.jsonl'):return {'error':'file'}
 a=Path(f).read_text().splitlines();return {'text':a[n-1] if 0<n<=len(a) else None}
