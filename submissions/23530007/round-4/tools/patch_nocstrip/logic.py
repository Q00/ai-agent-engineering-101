import re,os
def run(args,kit):
    p='state/a2a_new_v11.py'
    s=open(p,encoding='utf-8').read()
    old="        a = dict(a, _units=units)\n    except Exception:\n        units = []; sc = []; cheap = False\n"
    new="        if noc_on:\n            text = re.sub(r'C\\s*(등급)?\\S*?\\s*(은|는|라|도)?\\s*(안|말고|빼|싫|제외)\\S*', ' ', text).strip() or text\n            a = dict(a, text=text)\n        a = dict(a, _units=units)\n    except Exception:\n        units = []; sc = []; cheap = False\n"
    if s.count(old)!=1: return {'ok':False,'why':'anchor %d'%s.count(old)}
    n=s.replace(old,new)
    compile(n,p,'exec')
    if kit.testing or not args.get('apply'): return {'ok':True,'dry':True}
    open('state/a2a_new_v11_bak_nocstrip.py','w',encoding='utf-8').write(s)
    open(p+'.tmp','w',encoding='utf-8').write(n); os.replace(p+'.tmp',p)
    return {'ok':True,'applied':True}
