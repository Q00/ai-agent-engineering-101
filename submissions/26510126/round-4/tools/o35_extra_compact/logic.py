from pathlib import Path
import ast,re,tokenize,io
def run(args,kit):
 p=Path('test_handler_choice_test.py');s=p.read_text();before=len(s)
 # Replace frequent string literals with local aliases only where beneficial.
 tree=ast.parse(s);counts={}
 for n in ast.walk(tree):
  if isinstance(n,ast.Constant) and isinstance(n.value,str) and len(n.value)>=5:counts[n.value]=counts.get(n.value,0)+1
 pairs=sorted(((len(repr(k))-2)*(v-1)-8,k) for k,v in counts.items() if v>1)
 aliases=['Z'+str(i) for i in range(20)]; selected=[k for gain,k in reversed(pairs) if gain>0][:len(aliases)]
 toks=list(tokenize.generate_tokens(io.StringIO(s).readline));lookup={k:aliases[i] for i,k in enumerate(selected)}
 for i,t in enumerate(toks):
  if t.type==tokenize.STRING:
   try:v=ast.literal_eval(t.string)
   except Exception:continue
   if v in lookup:toks[i]=tokenize.TokenInfo(tokenize.NAME,lookup[v],t.start,t.end,t.line)
 out=tokenize.untokenize(toks)
 insert=';'.join(lookup[v]+'='+repr(v) for v in selected)
 if insert:out=out.replace('def test(run,kit):\n','def test(run,kit):\n '+insert+'\n',1)
 ast.parse(out)
 if len(out)<before:p.write_text(out)
 return {'before':before,'after':min(before,len(out)),'aliases':selected}
