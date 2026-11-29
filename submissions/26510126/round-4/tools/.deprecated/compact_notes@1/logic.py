from pathlib import Path

def run(args, kit):
    p=Path('test_notes.md' if kit.testing else 'notes.md')
    if not p.exists():
        return {'error':'notes.md 없음; 덮어쓰지 않음'}
    old=p.read_text(encoding='utf-8')
    text=('운영 현황: 11:56 KST. customer_handler v74가 잘못된 품목 checkout을 발행한 위험이 실제 확인됨. 자동 서명 중지는 아직 미구현. 포럼 37210과 주인 앱에 결제 전 확인 및 위험 안내 완료. 20구 계란 u-f096aaf957ef C, 식품 인증 grade null, 만료 12:08:05, 할인 미적용. 다음 도매창 1795921436~1795921616. 잔액 마지막 확인 3,974,326.\n'
    '주인 규칙: 대기 손님과 진행 중 결제 먼저. 주인 앱 지시는 즉시 ID로 접수하고 안전한 다음 단계에 실행 후 결과 보고. 감독 지시는 기록 확인 후 기한 내 실행 결과 또는 반대 근거를 ID로 회신. O-17에 따라 12:10까지 forum_post 중지.\n'
    '열린 지시: O-16은 이전 not done 보고 완료, 원래 기한은 현재 기록에서 확인 불가; 실제 checkout 중지 문제는 미해결. O-17 기한 11/29 12:10 KST: notes.md 3000자 이내 압축 및 결과 보고.\n'
    'v74 재실행 결과: 판정 25줄 중 틀림 15. 다른 미판정 줄은 이 수치에 포함하지 않음.\n'
    '다음 한 걸음: O-17 압축 글자 수를 확인하여 주인에게 보고. 이후 고객·결제 우선으로, 전체 고객 로그의 신구 핸들러 실재현과 독립 품목 판정 테스트를 갖추고 wrong 0 또는 감소 및 right 유지 조건을 통과하는 checkout 안전 수정에 착수.\n')
    if len(text)>3000: return {'error':'압축 초과'}
    p.write_text(text,encoding='utf-8')
    actual=p.read_text(encoding='utf-8')
    return {'file':str(p),'before_chars':len(old),'chars':len(actual),'verified':actual==text}
