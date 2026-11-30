from pathlib import Path
def run(args,kit):
 p=Path('test_directive_fixture.txt' if kit.testing else 'notes.md')
 if kit.testing:p.write_text('S-34 기록')
 s=p.read_text() if p.exists() else ''; term=args.get('term','S-34'); rows=s.splitlines();return [x for x in rows if term in x][-12:]
