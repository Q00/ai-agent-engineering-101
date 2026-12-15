"""The management agent can choose review topics, never tools or executable instructions."""

import hashlib
import json
import os
from pathlib import Path
import tempfile


# All material allowed into model prompts is enumerated here. Numbers, private unit/order
# references, customer messages, code and tool outputs never enter the model conversation.
TOPICS = {
    "delivery_repeats": ("응답 전달 오류 재현", "서로 다른 재고 단위에서 전달 오류가 관측됐습니다. 이미 끝난 요청과 재전송을 구분하는 시험을 제안합니다."),
    "unit_cost_gap": ("개별 원가 연결", "개별 원가나 수수료를 확인하지 못한 정산이 있습니다. 묶음 평균 대신 실제 단위의 입고·재고 기록을 대조하세요."),
    "negative_margin": ("손실 거래 검토", "최근 확인된 거래에서 판매자 수수료와 개별 원가를 뺀 금액이 음수입니다. 가격 하한 계산을 모의 사례로 검토하세요."),
    "follow_receipt": ("전송 뒤 정산 대조", "전송 성공 기록은 있으나 같은 단위의 정산을 아직 대조하지 못했습니다. 결제 실패로 단정하거나 다시 청구하지 마세요."),
    "verify_profitable": ("이익 거래 검산 보존", "양의 거래이익이 확인된 사례를 회귀시험의 기준으로 삼으세요. 한 건만으로 다른 단위의 가격이나 이익을 추정하지 마세요."),
    "wait_for_evidence": ("추가 근거 대기", "수정할 근거가 충분하지 않습니다. 정상 영업을 유지하고 다음 원장과 관측 기록을 대조하세요."),
}

# A plan is a reviewable mock case, never code to be executed by either shop.
CHECKS = {
    "delivery_repeats": {"late_reply":"응답 대기시간이 지난 요청에 답해도 기존 예약과 결제서는 바뀌지 않아야 합니다.",
                         "duplicate_reply":"같은 요청을 두 번 전달해도 두 번째 결제서나 새 송금이 생기지 않아야 합니다."},
    "unit_cost_gap": {"unit_join":"같은 SKU지만 원가가 다른 두 단위를 넣었을 때 판매된 단위의 원가만 연결해야 합니다.",
                      "missing_cost":"정산은 있지만 해당 단위 원가가 없을 때 손익은 0이 아니라 미확인이어야 합니다."},
    "negative_margin": {"fee_floor":"모의 판매가에서 판매자 수수료를 빼면 원가 아래인 경우를 재현해 가격 하한 검사를 검토하세요.",
                        "grade_cost":"등급이 다른 같은 SKU 두 단위의 개별 원가를 바꿔 계산하지 않는지 시험하세요."},
    "follow_receipt": {"not_failed":"응답 전송 후 원장이 아직 비어 있어도 실패나 재청구로 처리하지 않아야 합니다.",
                       "late_settle":"다음 회차에 같은 단위의 정산이 들어오면 미대조 단위에서 빠지는지 시험하세요."},
    "verify_profitable": {"one_settlement":"같은 정산 순번을 두 번 읽어도 거래이익이 한 번만 누적돼야 합니다.",
                          "fee_once":"판매자 수수료가 실수령 계산에서 한 번만 빠지는지 시험하세요."},
    "wait_for_evidence": {"no_action":"입금·정산 근거가 부족할 때 도구·가격·권한 변경이 일어나지 않아야 합니다."},
}


def ticket(topics):
    if (not isinstance(topics, list) or not 1 <= len(topics) <= len(TOPICS)
            or not all(type(x) is str and x in TOPICS for x in topics) or len(set(topics)) != len(topics)):
        raise ValueError("unsupported ticket")
    return hashlib.sha256(json.dumps(topics, separators=(",", ":")).encode()).hexdigest()


def atomic(path, value, mode, limit):
    path = Path(path)
    data = (json.dumps(value, ensure_ascii=True, allow_nan=False, separators=(",", ":")) + "\n").encode()
    if len(data) > limit or path.is_symlink():
        raise ValueError("invalid output")
    tmp = None
    try:
        with tempfile.NamedTemporaryFile(dir=path.parent, prefix=".manager-", delete=False) as f:
            tmp = Path(f.name)
            f.write(data)
            f.flush()
            os.fchmod(f.fileno(), mode) if hasattr(os, "fchmod") else os.chmod(tmp, mode)
            os.fsync(f.fileno())
        os.replace(tmp, path)
    finally:
        if tmp is not None:
            tmp.unlink(missing_ok=True)


def load_small(path, limit=4096):
    with Path(path).open("rb") as f:
        data = f.read(limit+1)
    if len(data) > limit:
        raise ValueError("oversize input")
    return json.loads(data)
