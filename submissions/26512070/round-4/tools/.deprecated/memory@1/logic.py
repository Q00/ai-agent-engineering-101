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
    defaults={'고정 지시':'운영자 지시와 시장 운영 원칙을 준수한다.','지금 숫자':'문의·판매·매출·재고·포럼·단골을 도구 결과로 갱신한다.','열린 문제':'story_host가 regulars의 이름·지난 이야기·할인을 첫 답에 반영하는지 확인한다.','배운 것':'카드는 짧고 명확한 약속과 실제 재고·기한·가격을 표시해야 한다.','다음 할 일':'story_host 확인 및 schedule 등록; 포럼·장부 새 기록을 루틴으로 누적한다.'}
    parts=[]
    for k,v in defaults.items(): parts.append('## '+k+'\n'+str(s.get(k,v)))
    open(path,'w',encoding='utf-8').write(('\n'.join(parts))[:3500])
    return {'written':True,'path':path,'updated':int(time.time())}
