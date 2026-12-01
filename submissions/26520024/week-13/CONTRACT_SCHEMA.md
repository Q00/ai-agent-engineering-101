# 계약 스키마: `meshkit.transaction-contract/v1`

13주차 강의의 `mock_payment.py`가 읽는 필드(`body.schema`, `body.contract_id`, `body.parties.seller`,
`body.offer.total`, `hash`)를 그대로 따르고, 거래를 다시 확인하는 데 필요한 필드를 더했다. 만드는 코드는
`contract.py`의 `build_contract`, 검사하는 코드는 `check_contract`다.

```json
{
  "body": {
    "schema": "meshkit.transaction-contract/v1",
    "contract_id": "c-<합의 내용 해시의 앞 16자>",
    "created_at": "<합의 시각, ISO 8601>",
    "parties": {"buyer": "<구매자>", "seller": "<판매자>"},
    "offer": {
      "item": {"sku": "...", "name": "...", "grade": "A|B|C", "unit": "<단위 id>"},
      "quantity": 1,
      "unit_price": 17500,
      "total": 17500,
      "currency": "credits"
    },
    "terms": {"refund": "<환불은 같은 계약 id로 반대 항목을 추가한다>", "warranty_hours": 0},
    "negotiation_hash": "<협상 대화 전체의 sha256>"
  },
  "hash": "<body의 정규 JSON에 대한 sha256>",
  "auth_tags": {"alg": "HMAC-SHA256", "buyer": "<hex>", "seller": "<hex>"}
}
```

| 필드 | 규칙 |
|---|---|
| `body.schema` | 항상 `meshkit.transaction-contract/v1`. 다르면 결제 레이어가 거절한다. |
| `body.contract_id` | 합의 내용에서 계산한다. 같은 합의는 같은 id가 된다. 원장의 거래 id로도 쓴다. |
| `body.offer.total` | 양의 정수. 결제 금액은 이 값 하나에서만 읽는다. |
| `body.parties.seller` | mandate의 `trusted`, `blocked`와 비교하는 이름. |
| `body.negotiation_hash` | 계약이 어느 협상에서 나왔는지 묶는다. 대화가 바뀌면 값이 달라진다. |
| `hash` | 정규 JSON(키 정렬, 공백 없음, UTF-8)의 sha256. 본문을 한 글자라도 고치면 달라진다. |
| `auth_tags` | 구매자와 판매자의 실습용 키로 만든 HMAC. 변조 여부를 확인하는 용도이고, 부인 방지 전자서명이 아니다. 제3자가 재생할 수 있도록 키를 `contract.py`에 공개했다. |

계약은 한 번 만들면 고치지 않는다. 결제, 정산, 환불은 모두 계약 id와 해시를 가리키는
`meshkit.transaction-event/v1` 이벤트를 추가하는 방식으로 기록한다.
