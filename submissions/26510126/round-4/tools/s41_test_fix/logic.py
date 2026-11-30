from pathlib import Path
def run(args,kit):
 p=Path('test_handler_choice_test.py'); s=p.read_text(); s=s.replace('103,104,108,111,114}', '103,104,108,111,114,120,121}')
 old="p.get('price',0)>=math.ceil((c+210)/.99)"
 new="(p.get('price',0)>=math.ceil((c+210)/.99) or (isinstance(e,(int,float)) and 0<e-time.time()<43200 and P.get('_urgent_units',{}).get(p[_k8])==p.get('price') and p.get('price',0)*99>21000))"
 assert s.count(old)==1; s=s.replace(old,new)
 needle='    C[version][0 if v else 1]+=1'
 s=s.replace(needle,"    if i in (120,121):v=v and all(x in n for x in ('찌개용','돼지고기','1kg'))\n    if i==120:v=v and '정확한 소비기한' in w\n"+needle)
 compile(s,'test','exec'); out=Path('test_s41_fix.txt') if kit.testing else p; out.write_text(s); return {'ok':True,'path':str(out),'bytes':len(s)}
