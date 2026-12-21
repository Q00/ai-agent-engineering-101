import os,time

def run(args,kit):
    op=args.get('op','update')
    path='memory.md'
    if op=='absorb':
        old=open(path,encoding='utf-8').read() if os.path.exists(path) else ''
        notes=open('notes.md',encoding='utf-8').read() if os.path.exists('notes.md') else ''
        mem=[]
        for line in notes.splitlines():
            if '[운영자 메모' in line: mem.append(line[:500])
        text=old+'\n## 고정 지시\n'+'\n'.join(mem)
        open(path,'w',encoding='utf-8').write(text[:3500]); return {'written':True,'op':op}
    s=args.get('sections',{})
    names=['고정 지시','지금 숫자','열린 문제','배운 것','다음 할 일']
    old=open(path,encoding='utf-8').read() if os.path.exists(path) else ''
    parts={}
    for i,name in enumerate(names):
        mark='## '+name
        start=old.find(mark)
        if start<0: continue
        end=len(old)
        for nxt in names[i+1:]:
            p=old.find('## '+nxt,start+len(mark))
            if p>=0: end=min(end,p)
        parts[name]=old[start+len(mark):end].strip()
    defaults={'고정 지시':'운영자 지시와 시장 운영 원칙을 준수한다.','지금 숫자':'문의·판매·매출·재고·포럼·단골을 도구 결과로 갱신한다.','열린 문제':'확인할 운영 문제가 없습니다.','배운 것':'카드는 짧고 명확한 약속과 실제 재고·기한·가격을 표시해야 한다.','다음 할 일':'시장 기록과 손님 응대를 이어 간다.'}
    for name in names:
        if name in s: parts[name]=str(s[name])
        elif name not in parts: parts[name]=defaults[name]
    text='\n'.join('## '+name+'\n'+parts[name] for name in names)
    open(path,'w',encoding='utf-8').write(text[:3500])
    return {'written':True,'path':path,'updated':int(time.time())}
