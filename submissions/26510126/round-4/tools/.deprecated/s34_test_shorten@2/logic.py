from pathlib import Path
import tokenize,io
def run(args,kit):
 p=Path('test_handler_choice_test.py');s=p.read_text(); before=len(s); mapping={'accepted':'ac','candidate':'candidate','counts':'cs','elapsed':'dt','updated':'up','valid':'v','prices':'pr','locks':'lk','labels':'lb','units':'us','held':'hd','start':'st','reply':'reply','item':'item','rows':'rs','path':'pa','name':'nm','cost':'co','testing':'testing'}
 tokens=list(tokenize.generate_tokens(io.StringIO(s).readline)); lines=s.splitlines(keepends=True)
 for t in reversed(tokens):
  if t.type==tokenize.NAME and t.string in mapping:
   (row,col),(er,ec)=t.start,t.end; line=lines[row-1];lines[row-1]=line[:col]+mapping[t.string]+line[ec:]
 out=''.join(lines);compile(out,str(p),'exec');p.write_text(out);return {'before':before,'after':len(out)}
