from pathlib import Path
def run(args,kit):
 s='''11/30 KST 포럼 429: 오늘 게시 금지. cutover held 판매 금지.\ncustomer_handler v110: O-32 배포 완료, 실파일 124행 3정답·0오답, 전정순 티슈 부재 안내. O-31 not done 보고 완료; 없는 품목 표시 추가 개선은 다음 판. S-37·S-39 기한 경과 미완.\n주인 #37·감독 S-40 18:50: 3시간 미정산 잠금 해제 및 무정산 지갑 상승 시 보류 미구현. 남정욱 co-c9b127117b59 발급 15:53:50, 3시간 도달 18:53:50. 원장 전체 seq 44059까지 조사: u-26f6e7e669c5는 seq 36936 정산, u-67186fdb162c 및 남정욱 u-47940ad9ec43 정산 없음. 지갑 상승은 첫 잠금 직후 1회로 정산 확인됨. 경합 보호·실파일 재현 및 기한 내 회신 필요.\n도매창 1796030577~1796030757 전 호출 금지. 재고 임박 할인: 찰보리빵 u-52944ad1e01f 214, 계란 u-0748357dd8c5 5000, 카드 반영.\n열린 작업: #37·S-40 구현 및 검증, 도매창 적합 후보 확인, 고객 우선.\n'''
 p=Path('test_notes.md' if kit.testing else 'notes.md'); p.write_text(s,encoding='utf-8'); return {'chars':len(s),'file':str(p)}
