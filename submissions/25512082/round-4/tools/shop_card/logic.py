import json, os, fcntl

def run(args, kit):
    if not isinstance(args,dict) or set(args)-{'skills'}:
        return {'error':'invalid arguments'}
    skills=args.get('skills')
    if 'skills' in args:
        if not isinstance(skills,list) or not 1 <= len(skills) <= 100:
            return {'error':'invalid skills'}
        ids=set()
        for s in skills:
            if not isinstance(s,dict) or set(s)!={'id','name','description','tags','examples'}:
                return {'error':'invalid skill'}
            if any(not isinstance(s[k],str) or not s[k].strip() or len(s[k])>2000 for k in ('id','name','description')):
                return {'error':'invalid text'}
            if s['id'] in ids:
                return {'error':'duplicate id'}
            ids.add(s['id'])
            for k in ('tags','examples'):
                if not isinstance(s[k],list) or not 1 <= len(s[k]) <= 50 or any(not isinstance(v,str) or not v.strip() or len(v)>2000 for v in s[k]):
                    return {'error':'invalid list'}
    with open('card.json.lock','a') as lock:
        fcntl.flock(lock,fcntl.LOCK_EX)
        try:
            with open('card.json',encoding='utf-8') as f:
                card=json.load(f)
        except (OSError,ValueError):
            return {'error':'missing or invalid card'}
        if not isinstance(card,dict) or not card:
            return {'error':'invalid card'}
        if 'skills' not in args:
            return {'published':False,'skills':card.get('skills')}
        card['skills']=skills
        try:
            with open('card.json.tmp','w',encoding='utf-8') as f:
                json.dump(card,f,ensure_ascii=False,indent=2)
                f.flush()
                os.fsync(f.fileno())
            os.replace('card.json.tmp','card.json')
        finally:
            if os.path.exists('card.json.tmp'):
                os.unlink('card.json.tmp')
        return {'published':True,'skills_count':len(skills)}
