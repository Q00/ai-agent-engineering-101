def test(run,kit):
 import re
 p=run.__globals__['patch'];s="x='된장\\s*/\\s*청국장\\s*/\\s*우렁강된장|된장찌개'\n";o=p(s);assert p(o)==o
 assert re.fullmatch('(?:'+eval(o[2:].strip())+')','된장 청국장')
 assert run({},kit)['ok']