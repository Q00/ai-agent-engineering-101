from pathlib import Path
import tokenize,io
def run(args,kit):
 p=Path('test_s34_logic_fixture.py' if kit.testing else 'test_handler_choice_logic.py')
 if kit.testing:p.write_text('def f(args):\n text=args.get("text"); return text\n')
 s=p.read_text(); m={'testing':'T','prices':'P','excluded':'X','words':'W','quantities':'Q','ignored':'I','terms':'M','codes':'C','rows':'R','held':'H','locks':'L','issued':'D','payload':'Y','token':'Z','found':'F','extra':'E','more':'B','term':'v','price':'p','info':'h','text':'t','name':'n','cert':'c','cost':'k','exp':'e'}; lines=s.splitlines(keepends=True); changes=[]; prev=None
 for z in tokenize.generate_tokens(io.StringIO(s).readline):
  if z.type==tokenize.NAME and z.string in m and not(prev and prev.string=='.'): changes.append((z.start[0]-1,z.start[1],z.end[1],m[z.string]))
  if z.type not in (tokenize.NL,tokenize.NEWLINE,tokenize.INDENT,tokenize.DEDENT,tokenize.COMMENT):prev=z
 for line,a,b,v in reversed(changes):lines[line]=lines[line][:a]+v+lines[line][b:]
 out=''.join(lines);compile(out,str(p),'exec');p.write_text(out);return {'before':len(s),'after':len(out)}
