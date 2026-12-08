import os

def run(args, kit):
    name=args.get('file')
    if name not in ('logic.py','test.py'):
        return {'error':'허용된 파일은 logic.py와 test.py뿐입니다.'}
    try:
        offset=int(args.get('offset',0)); length=int(args.get('length',7000))
    except (TypeError,ValueError):
        return {'error':'offset과 length는 정수여야 합니다.'}
    if offset<0 or length<1 or length>7000:
        return {'error':'offset은 0 이상, length는 1~7000이어야 합니다.'}
    matches=[]
    for root, dirs, files in os.walk('.'):
        dirs[:]=[d for d in dirs if d not in ('.git','__pycache__')]
        if os.path.basename(os.path.normpath(root))=='merchant_agent' and name in files:
            matches.append(os.path.join(root,name))
    if not matches:
        return {'error':'merchant_agent의 지정 파일을 찾지 못했습니다.'}
    path=matches[0]
    with open(path,'r',encoding='utf-8') as f:
        f.seek(offset); chunk=f.read(length)
    return {'file':name,'offset':offset,'length':len(chunk),'more':len(chunk)==length,'source':chunk}