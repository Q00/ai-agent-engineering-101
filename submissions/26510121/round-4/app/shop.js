"use strict";

const byId = (id) => document.getElementById(id);
const chat = byId("chat");
const feedback = byId("feedback");
const connection = byId("connection");
const input = byId("message");
const send = byId("send");
const refreshStatus = byId("refresh-status");
const operator = "운영자";
const signatures = new Map();
let lastStateAt = 0;
let sending = false;

const statusFields = [
  ["available_units", "판매 가능 재고", "개"], ["pending_trades", "확인 중인 거래", "건"],
  ["settled_trades", "정산 완료", "건"], ["net_cash", "확인된 순현금", " credits"],
  ["p95_ms", "응답 시간 p95", " ms"], ["recent_errors", "최근 오류", "건"],
];

function renderStatus(data) {
  if (data?.type !== "shop_status_v1" || !Number.isSafeInteger(data.observed_at)
      || data.observed_at <= 0 || data.observed_at > Date.now() / 1000 + 60) return false;
  const list = byId("shop-status");
  const timestamp = new Date(data.observed_at * 1000).toLocaleString("ko-KR");
  byId("status-time").textContent = `확인 시각 ${timestamp}`;
  list.replaceChildren(...statusFields.flatMap(([field, label, suffix]) => {
    const value = data[field];
    const valid = Number.isSafeInteger(value) && (field === "net_cash" || value >= 0);
    return [textNode("dt", label), textNode("dd", valid ? `${value.toLocaleString("ko-KR")}${suffix}` : "확인 대기")];
  }));
  list.hidden = false;
  return true;
}

function renderChanged(element, values, render) {
  const signature = JSON.stringify(values);
  if (signatures.get(element) === signature) return;
  signatures.set(element, signature);
  render();
}

function textNode(tag, text, className) {
  const node = document.createElement(tag);
  node.textContent = text;
  if (className) node.className = className;
  return node;
}

function renderChat(messages) {
  const rows = messages.slice(-100);
  renderChanged(chat, rows, () => {
    const atEnd = chat.scrollHeight - chat.clientHeight - chat.scrollTop < 40;
    if (!rows.length) {
      chat.replaceChildren(textNode("p", "재고나 진행 중인 거래를 물어보세요.", "empty"));
      return;
    }
    chat.replaceChildren(...rows.map((row) => {
      const message = textNode("article", "", row.who === operator ? "message operator" : "message");
      message.append(textNode("small", row.who === "agent" ? "Shop" : row.who), textNode("p", row.text));
      return message;
    }));
    if (atEnd) chat.scrollTop = chat.scrollHeight;
  });
}

function renderList(id, rows, empty) {
  const list = byId(id);
  renderChanged(list, rows, () => list.replaceChildren(...(rows.length ? rows : [empty])
    .map((row) => textNode("li", row))));
}

function renderConsent(calls) {
  const container = byId("consent");
  renderChanged(container, calls, () => {
    container.hidden = calls.length === 0;
    container.replaceChildren(...calls.map((call) => {
      const row = document.createElement("div");
      row.append(textNode("p", call.name), textNode("p", JSON.stringify(call.args ?? {})));
      for (const [label, approved] of [["허용", true], ["거절", false]]) {
        const button = textNode("button", label, approved ? "" : "secondary");
        button.addEventListener("click", async () => {
          for (const child of row.querySelectorAll("button")) child.disabled = true;
          try {
            const response = await miniapp.consent(call.id, approved);
            if (!response.ok || !(await response.json()).ok) throw new Error("consent request failed");
            feedback.textContent = "승인 요청을 처리했습니다.";
          } catch {
            feedback.textContent = "승인 결과를 확인하지 못했습니다. 화면을 새로 열어 상태를 확인하세요.";
          }
        });
        row.append(button);
      }
      return row;
    }));
  });
}

if (window.miniapp) {
  miniapp.onState((state) => {
    lastStateAt = Date.now();
    connection.textContent = "연결됨";
    byId("agent").textContent = state.agent;
    renderChat(state.chat ?? []);
    const moves = (state.moves ?? []).slice(0, 12).map((move) =>
      [move.action, move.text ?? move.summary ?? move.detail ?? move.observation].filter(Boolean).join(" · "));
    renderList("moves", moves, "아직 기록된 활동이 없습니다.");
    const tools = Object.keys(state.forged ?? {}).sort();
    byId("tool-summary").textContent = `등록 도구 ${tools.length}개`;
    renderList("tools", tools, "아직 등록된 도구가 없습니다.");
    renderConsent(state.consents ?? []);
  });

  setInterval(() => {
    if (!lastStateAt || Date.now() - lastStateAt > 8500) connection.textContent = "연결 대기 중";
  }, 2500);

  async function sendMessage(text, status = false) {
    if (sending || !text) return;
    sending = true;
    send.disabled = true;
    refreshStatus.disabled = true;
    feedback.textContent = "답변을 기다리는 중입니다.";
    try {
      const result = await miniapp.chat(text, operator);
      if (result && typeof result.reply === "string" && result.reply.trim()) {
        if (!status && input.value.trim() === text) input.value = "";
        const updated = renderStatus(result.data);
        feedback.textContent = status && !updated ? "운영 지표를 확인하지 못했습니다. 대화에 남은 응답을 확인하세요." : "";
      } else {
        feedback.textContent = "아직 답변을 받지 못했습니다. 대화 기록을 확인한 뒤 다시 보내세요.";
      }
    } catch {
      feedback.textContent = "전송 결과를 확인하지 못했습니다. 대화 기록을 먼저 확인하세요.";
    } finally {
      sending = false;
      send.disabled = false;
      refreshStatus.disabled = false;
    }
  }
  byId("compose").addEventListener("submit", (event) => {
    event.preventDefault();
    void sendMessage(input.value.trim());
  });
  refreshStatus.addEventListener("click", () => void sendMessage("운영 현황 확인", true));
} else {
  send.disabled = true;
  refreshStatus.disabled = true;
  connection.textContent = "연결 없음";
  feedback.textContent = "공식 키트가 출력한 미니앱 주소에서 접속하세요.";
}
