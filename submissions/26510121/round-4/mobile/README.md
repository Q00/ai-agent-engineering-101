# 아이폰에서 상점 운영실 열기

아이폰은 iOS 16.4 이상이어야 합니다. Windows에서 Round 4 상점 운영실을 8800 포트로 실행한 상태에서 이 디렉터리의 상위 폴더에서 다음을 실행합니다.

```powershell
.\.venv\Scripts\python.exe -m pip install -r requirements-mobile.txt
powershell.exe -NoProfile -ExecutionPolicy Bypass -File .\start-mobile.ps1
```

1. 아이폰 Safari에서 스크립트가 출력한 HTTPS 주소를 엽니다.
2. 공유 메뉴에서 **홈 화면에 추가**를 누르고 홈 화면의 새 아이콘을 엽니다.
3. PC의 `.runtime/mobile/pairing.html`에 표시된 연결 코드를 입력합니다.
4. 미니앱의 **아이폰 알림**에서 **알림 켜기**를 누르고, 아이폰 안내에서 **허용**을 누릅니다. **테스트 알림 보내기**로 수신을 확인합니다.

알림 수신은 한 기기에 연결합니다. 구매 정산은 Round 4 시장 원장의 `settle` 항목으로 확인합니다. 새 결제서에 15분 동안 정산이 없으면 대기를 알리고, 자체 결제 기록에서 예약 해제가 확인되면 종료를 알립니다. 장부나 미니앱 등 감시 소스의 반복 오류와 순위 예측 기준 도달도 알립니다. 순위 알림은 순위 관측기가 발행한 검증 결과를 사용합니다.

푸시는 PC의 게이트웨이가 보냅니다. PC가 꺼져 있으면 새 알림 발송이 멈춥니다. 주소는 임시 Cloudflare 터널에 연결됩니다. 터널을 새로 만들면 새 주소로 홈 화면 등록과 알림 권한 설정을 다시 합니다. 연결 코드와 키는 `.runtime/mobile/`에만 보관합니다.
