from pathlib import Path
def run(args,kit):
 s='11/30 KST 포럼 429: 오늘 게시 금지. cutover held 판매 금지.\n잠금 u-26f6e7e669c5 정산 보류, 지갑 상승 관련 주인 통지 완료.\n책상 u-44a9f6a40130 재고, 실측 A·비용 26495·만료 없음.\n다음 도매창 1796044831~1796045011, 시작 전 호출 금지.\n열린 지시: #37 확인 필요. 고객 우선.\n'
 p=Path('test_notes.md' if kit.testing else 'notes.md'); p.write_text(s,encoding='utf-8'); return {'chars':len(s),'file':str(p),'text':p.read_text(encoding='utf-8')}
