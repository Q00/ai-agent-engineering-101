import pathlib

def run(args, kit):
    files=sorted(pathlib.Path('tools/.deprecated').glob('post_stock*/logic.py'), key=lambda p:p.stat().st_mtime, reverse=True)
    if not files:
        return {'error':'기존 post_stock 원본을 찾지 못했습니다. 게시하지 않았습니다.'}
    source=files[0].read_text(encoding='utf-8')
    source=source.replace('결제서를 요청하시면 5% 더 할인해 드려요(오늘 자정까지).','상품명과 함께 문의해 주세요.')
    source=source.replace('오늘의 행운 아이템 5% 할인','오늘의 행운 아이템')
    ns={}
    exec(compile(source,str(files[0]),'exec'),ns)
    return ns['run'](args,kit)
