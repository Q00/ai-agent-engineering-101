import sys,json,tiktoken,re,hashlib
enc=tiktoken.get_encoding('o200k_base')
for d in sys.argv[1:]:
    lg=open(d+'/logic.py',encoding='utf-8').read().replace('\r\n','\n'); ts=open(d+'/test.py',encoding='utf-8').read().replace('\r\n','\n')
    ds=re.search(r'^description: (.*)$',open(d+'/permission.yml',encoding='utf-8').read(),re.M).group(1)
    j=json.dumps({'thought':'참조 코드를 그대로 이어 붙여 한 번만 forge한다.','action':'forge_tool','args':{'name':'shop_handler','description':ds,'logic':lg,'test':ts}},ensure_ascii=False)
    print(d.split('/')[-1],'logic',len(lg),'test',len(ts),'tokens',len(enc.encode(j)),'sha',hashlib.sha256(lg.encode()).hexdigest()[:16],hashlib.sha256(ts.encode()).hexdigest()[:16],'backslash' if chr(92) in lg+ts else '')
