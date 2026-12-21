import os,time

def run(args,kit):
    op=args.get('op','update')
    path='memory.md'
    if op=='archive_notes':
        if kit.testing: return {'archived':False,'testing':True}
        if not os.path.exists('notes.md') or os.path.getsize('notes.md')<=100*1024: return {'archived':False,'reason':'100KB 이하'}
        with open('notes.md','rb') as f: raw=f.read()
        cut=raw.find(b'\n',len(raw)-20*1024)
        if cut<0: return {'archived':False,'error':'안전한 줄 경계 없음'}
        cut+=1
        os.makedirs('data/memory',exist_ok=True)
        backup='data/memory/notes-%s-%d.md'%(time.strftime('%Y-%m-%d'),time.time_ns())
        with open(backup,'xb') as f:
            f.write(raw[:cut]); f.flush(); os.fsync(f.fileno())
        with open('notes.md','wb') as f:
            f.write(raw[cut:]); f.flush(); os.fsync(f.fileno())
        return {'archived':True,'path':backup,'archived_bytes':cut,'remaining_bytes':len(raw)-cut}
    if op=='absorb':
        old=open(path,encoding='utf-8').read() if os.path.exists(path) else ''
        notes=open('notes.md',encoding='utf-8').read() if os.path.exists('notes.md') else ''
        mem=[line for line in notes.splitlines() if '[운영자 메모' in line and line not in old]
        marker='## 고정 지시'
        if not mem: return {'written':False,'op':op,'reason':'새 메모 없음'}
        if marker not in old: return {'written':False,'error':'고정 지시 섹션 없음'}
        start=old.find(marker)+len(marker)
        end=old.find('\n## ',start)
        if end<0: end=len(old)
        return run({'op':'update','sections':{'고정 지시':old[start:end].strip()+'\n'+'\n'.join(mem)}},kit)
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
    if len(text)>3500: return {'written':False,'error':'3500자 초과: 내용을 명시적으로 요약해야 합니다','length':len(text)}
    if old and old!=text:
        os.makedirs('data/memory',exist_ok=True)
        backup='data/memory/memory-%d-%d.md'%(time.time_ns(),os.getpid())
        open(backup,'w',encoding='utf-8').write(old)
    open(path,'w',encoding='utf-8').write(text)
    return {'written':True,'path':path,'updated':int(time.time())}
