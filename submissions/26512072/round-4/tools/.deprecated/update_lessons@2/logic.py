def run(args,kit):
    p='notes.md'
    try:
        with open(p,encoding='utf-8') as f: old=f.read()
    except FileNotFoundError:
        old=''
    heading='지금까지 배운 것\n'
    lessons='- 요청 상품·포장·등급·기한이 정확히 일치하는 실제 재고만 안내하고 결제서를 발급한다. 없거나 조건이 다르면 대체품을 억지로 권하지 않는다.\n- 앱 주인 승인과 응답 없이는 신규 매입하지 않는다.\n- 쌀·계란·채소·생활용품 문의가 반복되어도 현재 부재 품목에는 허위 재고나 결제서를 만들지 않는다.\n'
    if old.startswith(heading):
        body=old[len(heading):]
        new=heading+lessons+body
    else:
        new=heading+lessons+'\n'+old
    if new!=old:
        with open(p,'w',encoding='utf-8') as f:f.write(new)
    return {'updated':new!=old}
