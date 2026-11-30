# 예약 파일 ACL 재발 방지안 (운영 미적용)

- Shop만 현재 `project\reserved_units.json`을 읽는다. 모델 턴과 독립된 상태 갱신 루프에서 3초마다 `tool-forge\approved-forge\shop-state\reservations.json`에 `{schema, sampled_at, active}`만 원자 교체한다. 원본 오류·교체 중 판독은 `active:null`이다. 원본 ID·행·내용은 내보내지 않는다.
- `shop-state`는 운영자/SYSTEM 전체 권한, Shop 작업 SID 쓰기·교체, 승인 작업자 SID 읽기 전용으로 한정한다. 각 재작성 파일에서도 작업자 읽기 권한이 상속되게 한다. 프로젝트 부모나 다른 파일의 읽기 권한은 늘리지 않는다.
- 승인 작업자는 요약 없음·10초 초과·미래 시각·형식 오류·예약 양수일 때 보류한다. 공식 입고창, 마지막 문의, 활성 A2A, 사입 꺼짐을 기존처럼 다시 검사하고, 격리 시험 뒤와 포인터 쓰기 직전에 요약도 다시 확인한다.
- `approved_forge_reservation_summary.py`는 아직 Shop이나 작업자에 연결하지 않은 준비 코드다. 다음 승인 창에 Shop 상태 갱신 루프와 승인 작업자 게이트를 함께 교체해야 하므로 Shop 재시작 1회가 필요하다. 적용 전 복제 SID로 여러 번의 파일 교체 후 ACL 유지, 원본 접근 거부, 갱신 중 신규 예약과 요약 만료를 검증한다.
