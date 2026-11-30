from pathlib import Path
def run(args,kit):
 p=Path('test_handler_choice_test.py');s=p.read_text();assert 'nm=kit.nm' in s;s=s.replace('nm=kit.nm','name=kit.name');compile(s,str(p),'exec');p.write_text(s);return {'length':len(s)}
