def run(args,kit):
 p='notes.md'
 try:
  with open(p,encoding='utf-8') as f: old=f.read()
 except FileNotFoundError: old=''
 heading='지금까지 배운 것\n- 공개 장부의 같은 등급 거래와 원가·수수료·폐기 위험을 확인하고, 수익이 불확실하면 매입하지 않는다.\n- 재고의 실제 등급과 기한을 알리고 서명된 인증서와 결제서를 그대로 전달한다.\n- 임박 재고를 우선 정리하고 불량·미인도는 환불한다.\n- 대화 로그에 실제 고객이 없으면 미구매 원인을 단정하지 않는다. 걸이·패드 미인식 및 임박 재고 후순위는 확인된 개선점이다.\n\n'
 if not old.startswith('지금까지 배운 것\n'):
  with open(p,'w',encoding='utf-8') as f:f.write(heading+old)
 return {'updated':not old.startswith('지금까지 배운 것\n')}
