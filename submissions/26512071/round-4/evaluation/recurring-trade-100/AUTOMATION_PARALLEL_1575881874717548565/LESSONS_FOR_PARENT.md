# 이 단계에서 검증한 재사용 교훈 (부모 skill 반영용; 다른 profile/skill 수정 없음)
- 새 stage로 복제한 테스트는 `__file__`뿐 아니라 `sys.path`, SourceTransport `REL/ALLOWLIST`, 실제 gate config, fixture 출력 경로를 명시적으로 재결합한다. immutable launcher bytes 보존과 새 후보 SHA 사용을 동시에 검증한다.
- Windows fixture 절대경로 260자는 실제 FileNotFoundError를 낸다. 원문 guard/test를 고치지 말고 소유 stage 내부 fixture prefix만 짧게 한다. 초기 실패 영수증은 보존한다.
- SDK forge 양성(dummy), 실제 SDK signer/FakeRPC seam 양성, 공식 business artifact 양성은 다른 주장이다. 앞의 둘이 통과해도 삭제된 공식 artifact가 복원되거나 생성된 것은 아니다.
- facts 오류는 최상위 wrapper → frozen-forum3의 실제 문자열 patch 목록 → frozen-v1 SHA까지 추적한다. target missing은 mismatch, target expired는 invalid facts이며 둘 다 다른 valid SKU와 무관하게 legacy facts 전체를 실패시킨다.
- 실제22:29 log scan은 coverage_gap=false인데도 facts unavailable이었다. inner observation은 기존 runtime에서 truncated JSON이므로 원문을 보존하고 parsed complete로 위장하지 않는다. 그 시점 다른 valid 재고가 있었다는 주장은 별도 inventory capture 없이는 하지 않는다.
- 원본+correction 소진 이후에는 새 gate/카운터 reset 없이 bounded raw-artifact 후속요청만 미승인 상태로 준비한다.
