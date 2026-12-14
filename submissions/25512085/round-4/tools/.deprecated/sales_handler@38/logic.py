def run(args, kit):
 # Always answer the A2A handler directly: deferring can reach the sales model.
 return {
  'reply': '결제 오류를 확인 중이라 결제서 발급과 재전송을 일시 중단했습니다. 추가 결제하지 마세요. 기존 결제 건은 거래 기록 확인이 필요합니다.',
  'state': 'input_required',
 }
