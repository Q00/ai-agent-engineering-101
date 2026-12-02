# 1단계 검토 기록 (12/02)

디자인 삼총사(impeccable critique: 디자인 리뷰와 detector를 따로 돌림, hallmark audit, impeccable-finish-reviewer)와 kwcag를 돌렸다. 캡처는 `review/`에 있다(390·820·1280, 라이트·다크, 마지막 수정 뒤에 찍음).

## 고친 것

| 출처 | 지적 | 고친 방법 |
|---|---|---|
| critique A | 3절이 2세대 실패 점수판처럼 읽히고, 표본 숫자가 그대로라 "안 고쳐졌다"로 보임 | 3세대 장치를 제목으로, 2세대는 흐린 한 줄. 3세대 값이 없으면 "3세대 측정 전"(2세대 값은 괄호) |
| critique A | 매일 바뀌는 교훈이 6~10번째 화면에 묻힘 | 지금 칸에 "지난 함께 읽기 이후 교훈" 줄 + 링크. 구조 네 덩어리는 한 줄 요약이 붙은 접기 |
| critique A | V2가 점수로 두 번 나옴 | 숫자 흐름에서 V2 제거, 합계는 흐린 보통 굵기 |
| critique A | IA가 약속한 2세대 기준선 점선이 없음 | 2세대는 점선, 3세대 값이 생기면 실선과 범례가 나타남 |
| critique A | 칸마다 "자료:" 줄 | 아래쪽 "자료 출처" 접기 하나로 모음. 상단에 "12/2 12:00 기준" |
| critique A | 자료를 못 읽으면 빈 칸만 남음 | 실패 문장을 띄우고 빈 절을 숨김 |
| critique A | Poor Story의 라틴 글자, 바뀐 것 먼저가 아닌 교훈 순서, 값 없는 단위 | 본문 글꼴로, 새로·굳어짐·옅어짐·빠짐·그대로 순, "—"만 |
| detector | 11.5px 글자 4곳 | 12px |
| hallmark | `.btn` 색 리터럴, `:active` 없음, h2마다 형광펜, `text-wrap`, meta description, 헤더 `1fr` 트랙 | 토큰, `:active`, 형광펜은 목적 문장 하나만, balance, description, `minmax(0,1fr)` |
| finish | 손그림 테두리가 CSS 둥근 상자로만 보임 | `app/sketch.js`·`vendor/rough.js` 사본을 불러 rough.js 테두리. 스크립트가 없으면 CSS 테두리 |
| finish | goal 줄이 "1,579자 (목표 1,500자 안)"이라고 거짓으로 말함 | "1,579 / 1,500자 (한도 넘음)" |
| finish | 한국어 단어가 중간에 끊김 | `word-break:keep-all` |
| finish | 하나·둘·셋·넷 번호 | 지움(질문 칩이 순서를 줌) |
| finish | 카드 안에 카드, 같은 크기 카드 더미 | 접기·바뀐 것·숫자 흐름은 한 테두리 안의 점선 줄로 |
| finish | 주황 원문자 ①②③, 범례 위치, 끝 여백, 칩 줄바꿈, 영어 원문 상시 노출 | 흐린 색, 범례를 제목 아래로, 여백 축소, 390에서 2열 칩, 영어 원문은 눌러서 |
| kwcag | V2 표 `th-has-data-cells` | 능력마다 `tbody` + `scope="rowgroup"` |
| 직접 | 형광펜 그리기 애니메이션이 줄바꿈된 둘째 줄을 가림 | 애니메이션 제거, `box-decoration-break: clone` |

## 남긴 것 (오탐 또는 의도)

- hallmark FAIL 20(스탬프 없음): Hallmark 빌드가 아니다. app/DESIGN.md 11/24 검토와 같은 판단.
- hallmark REFLEX 24b(4px 단위 밖 간격): app/sketch.css와 ui.css가 같은 간격 체계를 쓴다. 2단계에서 app/에 옮길 때 그쪽 체계를 따른다.
- hallmark WARN 41(.panel 글자색): 토큰으로 색이 정해져 있다.
- kwcag: 자동 검사 위반 0(데스크톱·모바일), Tab 27회 초점 표시 모두 보임. "사람 확인 필요" color-contrast는 점 격자와 rough.js 배경을 axe가 계산하지 못한 것이다. 토큰 쌍을 직접 셌다: 라이트 본문·흐린 글자 ≥4.88:1, 다크 ≥6.86:1, 판매 멈춤 칩 5.46:1, 주황 버튼 5.68:1, 차트 선 4.3:1(비텍스트 3:1 기준).
- kwcag `th-has-data-cells` 1건: 능력 이름 행(`scope="rowgroup"`)은 데이터 칸이 없는 그룹 머리글이라 맞는 마크업이다.

## 못 본 것

- 접기를 연 상태의 캡처는 찍지 않았다(rough.js 테두리는 ResizeObserver로 다시 그린다).
- 탭 링크(티켓·채팅·재고·장부)는 로컬 미리보기에서 404다. app/에 반영하면 살아난다.
- 스크린리더 실기 확인은 하지 않았다.
