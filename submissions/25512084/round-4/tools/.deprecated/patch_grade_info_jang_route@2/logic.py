import ast,os,re,tempfile
P='data/merchant_grade_info.py'
OLD="    if ('G65142db1' in raw or len(raw)>300 or not re.search(r'장류|된장|고추장|간장|청국장|우렁강된장',raw)):\n        return args\n"
NEW="    if ('G65142db1' in raw or len(raw)>300 or not re.search(r'장류|된장|고추장|간장|청국장|우렁강된장',raw) or re.search(r'김치|쌀|계란|달걀|생수|두부|치약|칫솔|결제서|체크아웃|구매|주문|살게|사겠|(?i:g[0-9a-f]{8})',raw)):\n        return args\n"
def run(args,kit):
    src=open(P,encoding='utf-8').read()
    if OLD not in src:
        return {'ok':NEW in src,'already':NEW in src,'applied':False}
    candidate=src.replace(OLD,NEW,1)
    tree=ast.parse(candidate)
    fn=next(n for n in tree.body if isinstance(n,ast.FunctionDef) and n.name=='_generic_jang_alias')
    ns={'re':re};exec(compile(ast.Module(body=[fn],type_ignores=[]),'<isolated>','exec'),ns)
    f=ns['_generic_jang_alias']
    mixed='한상궁김치 총각김치 2kg 서명된 결제서를 부탁합니다. 치약이나 청국장 장류도 재고 알려주세요.'
    tests={'mixed_preserved':f({'text':mixed})['text']==mixed,'purchase_preserved':f({'text':'청국장 구매 결제서 부탁합니다'})['text']=='청국장 구매 결제서 부탁합니다','pure_routed':'G65142db1' in f({'text':'청국장 장류 재고 있나요?'})['text'],'sku_preserved':f({'text':'G02f9f99c와 청국장'})['text']=='G02f9f99c와 청국장'}
    if not all(tests.values()):return {'ok':False,'tests':tests}
    if args.get('mode','dry_run')!='apply':return {'ok':True,'applied':False,'tests':tests}
    open('data/merchant_grade_info_jang_backup.py','w',encoding='utf-8').write(src)
    fd,tmp=tempfile.mkstemp(dir='data',prefix='.jang_',suffix='.tmp')
    with os.fdopen(fd,'w',encoding='utf-8') as out:out.write(candidate)
    os.replace(tmp,P)
    return {'ok':True,'applied':True,'tests':tests}
