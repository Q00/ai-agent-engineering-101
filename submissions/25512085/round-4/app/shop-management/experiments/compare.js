"use strict";

(() => {
  const states = {
    wait_advice: "시험 대상으로 삼을 제안을 기다렸습니다.",
    unsupported_source: "비교 대상의 원본이 검토된 범위에 없었습니다.",
    capacity_wait: "시험에 필요한 자원이 부족해 대기했습니다.",
    sales_busy: "판매 처리를 우선해 시험을 보류했습니다.",
    baseline_running: "비교 전 모의시험을 진행하던 시점입니다.",
    not_reproduced: "비교 전 모의 조건에서 문제를 재현하지 못했습니다.",
    environment_unverified: "시험 환경 또는 판정을 확인하지 못했습니다.",
    awaiting_model: "후보 작성을 위한 모델 호출을 기다리던 시점입니다.",
    drafting: "후보 작성 단계가 진행되던 시점입니다.",
    model_unconfirmed: "모델 응답 또는 후보 작성을 확인하지 못했습니다.",
    candidate_running: "후보 모의시험을 진행하던 시점입니다.",
    compared_pass: "후보가 고정 모의 조건의 비교를 통과했습니다.",
    compared_fail: "후보가 고정 모의 조건의 비교를 통과하지 못했습니다.",
    stale_source: "비교 대상의 원본이 달라져 결과를 확정하지 않았습니다.",
    interrupted: "모의시험이 중단되었습니다.",
    budget_wait: "모델 호출 예산 제한으로 대기했습니다.",
    storage_limit: "시험 기록 저장 한도에 도달했습니다.",
  };
  const cases = {
    normal: "정상 구매 (첫 요청): 결제 안내·서명·예약을 한 번 생성",
    late_retry: "늦은 재시도 (+81초): 추가 결제 안내 발급·서명 없이 기존 예약 유지",
    replay: "같은 요청 재전송 (+1초): 추가 결제 안내 발급·서명 없이 기존 예약 유지",
    independent: "독립 구매 (+1초): 별도 작업에서 남은 재고로 정상 구매",
    changed_request: "상품 변경 (+1초): 같은 작업이라도 다른 상품은 정상 구매",
  };
  const outcomes = {pass: "통과", fail: "실패", unverified: "미검증"};
  const fields = ["schema", "updated", "state", "suite", "baseline", "candidate",
    "before", "after", "model", "effort", "called", "applied"];
  const caseIds = Object.keys(cases);
  const get = id => document.getElementById(id);
  const record = value => value !== null && typeof value === "object" && !Array.isArray(value);
  const exact = (value, keys) => record(value) && Object.keys(value).length === keys.length &&
    keys.every(key => Object.hasOwn(value, key));
  const enumValue = (map, value) => typeof value === "string" && Object.hasOwn(map, value);
  const hash = value => value === null ||
    (typeof value === "string" && value.length === 64 && /^[0-9a-f]+$/i.test(value));
  const results = value => exact(value, caseIds) && caseIds.every(id => enumValue(outcomes, value[id]));

  function valid(report) {
    return exact(report, fields) && report.schema === 1 &&
      Number.isSafeInteger(report.updated) && report.updated > 0 && report.updated <= 8_640_000_000_000 &&
      enumValue(states, report.state) && typeof report.suite === "string" &&
      hash(report.baseline) && hash(report.candidate) &&
      results(report.before) && (exact(report.after, []) || results(report.after)) &&
      (report.model === null || report.model === "gpt-6.2-sol") &&
      (report.effort === null || report.effort === "medium") &&
      typeof report.called === "boolean" && report.applied === false;
  }

  function show(report) {
    const timestamp = report.updated * 1_000;
    const formatted = new Intl.DateTimeFormat("ko-KR", {
      timeZone: "Asia/Seoul", dateStyle: "medium", timeStyle: "medium",
    }).format(timestamp);
    const elapsed = Math.floor((Date.now() - timestamp) / 60_000);
    const age = elapsed >= 0 ? `열람 시점 기준 ${elapsed}분 전` : "기기 시계 기준 경과 분 확인 불가";
    get("observed").textContent = `${formatted} (한국 표준시 · ${age})`;
    get("stage").textContent = states[report.state];
    get("suite").textContent = report.suite === "onjongil-sales-reservation-v1" ?
      "판매 예약 비교 v1" : "비교 묶음 이름 미확인";
    const model = report.model === "gpt-6.2-sol" ? "gpt-6.2-sol" : "모델 미기록";
    const effort = report.effort === "medium" ? "medium" : "추론 강도 미기록";
    get("model").textContent = report.called ?
      `호출 시도 기록 있음 (${model} · ${effort}). 시도 자체는 성공을 뜻하지 않습니다.` :
      "호출 기록 없음";
    get("baseline").textContent = report.baseline ?? "미기록";
    get("candidate").textContent = report.candidate ?? "미기록";
    for (const id of caseIds) {
      const row = document.createElement("tr");
      const label = document.createElement("th");
      label.scope = "row";
      label.textContent = cases[id];
      row.append(label);
      for (const result of [outcomes[report.before[id]],
        Object.hasOwn(report.after, id) ? outcomes[report.after[id]] : "기록 없음"]) {
        const cell = document.createElement("td");
        cell.textContent = result;
        row.append(cell);
      }
      get("cases").append(row);
    }
    get("status").textContent = "과거 모의시험 보고서";
    get("report").hidden = false;
  }

  async function load() {
    try {
      const response = await fetch("./data/report.json", {
        method: "GET", mode: "same-origin", credentials: "same-origin",
        cache: "no-store", redirect: "error",
      });
      if (response.ok) {
        const report = await response.json();
        if (valid(report)) {
          show(report);
          return;
        }
      }
    } catch {
      // Missing, inaccessible, or malformed: do not show any report fields.
    }
    get("status").textContent = "모의시험 보고서를 열 수 없습니다.";
  }

  load();
})();
