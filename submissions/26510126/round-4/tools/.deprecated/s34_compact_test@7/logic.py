from pathlib import Path
def run(args,kit):
 p=Path('test_handler_choice_test.py'); s=p.read_text(); a='    if i==114:'; assert s.count(a)==1
 s=s.replace(a,"    if i==108: valid=valid and '찌개용' in u.get('name','') and '1kg' in u.get('name','') and u.get('grade')=='B' and p.get('price')==8068 and isinstance(exp,(int,float)) and abs((exp-time.time())/3600-(16.4-(time.time()-float(row['ts']))/3600))<=.2\n"+a)
 p.write_text(s); return {'test_length':len(s)}