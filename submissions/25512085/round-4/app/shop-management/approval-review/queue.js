"use strict";

(() => {
  const status = document.getElementById("status");
  const request = document.getElementById("request");
  const id = document.getElementById("request-id");
  const ttl = 600_000;
  let serverAnchor = -Infinity;
  let until = null;
  let expiryTimer;
  let inFlight = false;

  const fields = (value, names) => value !== null && typeof value === "object" &&
    !Array.isArray(value) && Object.keys(value).length === names.length &&
    names.every(name => Object.prototype.hasOwnProperty.call(value, name));
  const seconds = value => Number.isSafeInteger(value) && value >= 0;

  function valid(queue) {
    if (!fields(queue, ["schema", "checked_at", "items"]) || queue.schema !== 1 ||
        !seconds(queue.checked_at) || !Array.isArray(queue.items) || queue.items.length > 1) return false;
    return queue.items.every(item => fields(item, ["id", "created", "base_version", "basic", "extra", "trials"]) &&
      typeof item.id === "string" && item.id.length === 64 && /^[0-9a-f]+$/.test(item.id) &&
      seconds(item.created) && item.created <= queue.checked_at &&
      item.base_version === 11 && item.basic === 5 && item.extra === 4 && item.trials === 3);
  }

  function show(message, nextId = "") {
    if (status.textContent !== message) status.textContent = message;
    if (id.textContent !== nextId) id.textContent = nextId;
    request.hidden = nextId === "";
  }

  function invalidate(message) {
    clearTimeout(expiryTimer);
    until = null;
    show(message);
  }

  function expire() {
    if (until === null) return;
    const remaining = until - performance.now();
    if (remaining <= 0) invalidate("검토 요청 자료가 만료되었습니다.");
    else expiryTimer = setTimeout(expire, Math.ceil(remaining));
  }

  async function refresh() {
    if (inFlight || document.hidden) return;
    inFlight = true;
    const controller = new AbortController();
    const abortTimer = setTimeout(() => controller.abort(), 10_000);
    try {
      const response = await fetch("./data/queue.json", {
        method: "GET", mode: "same-origin", credentials: "same-origin", cache: "no-store",
        redirect: "error", signal: controller.signal,
      });
      const received = performance.now();
      if (!response.ok) {
        invalidate(response.status === 404 ? "검토 요청 자료가 없습니다." : "검토 요청 자료를 열 수 없습니다.");
        return;
      }
      const date = response.headers.get("Date");
      const serverTime = Date.parse(date);
      if (!Number.isFinite(serverTime) || new Date(serverTime).toUTCString() !== date) {
        invalidate("검토 요청 자료를 확인할 수 없습니다.");
        return;
      }
      // A repeated or regressed HTTP Date must not give an old snapshot a new lease.
      serverAnchor = Math.max(serverAnchor, serverTime - received);
      const queue = await response.json();
      if (controller.signal.aborted || !valid(queue) || queue.checked_at > serverTime / 1000) {
        invalidate("검토 요청 자료를 확인할 수 없습니다.");
        return;
      }
      clearTimeout(expiryTimer);
      until = queue.checked_at * 1000 + ttl - serverAnchor;
      if (until <= performance.now()) {
        expire();
        return;
      }
      const [item] = queue.items;
      show(item ? "검토 요청 1건" : "현재 검토 요청 0건", item ? item.id : "");
      expire();
    } catch {
      invalidate("검토 요청 자료를 열 수 없습니다.");
    } finally {
      clearTimeout(abortTimer);
      inFlight = false;
    }
  }

  function update() {
    clearTimeout(expiryTimer);
    expire();
    void refresh();
  }

  document.addEventListener("visibilitychange", update);
  window.addEventListener("pageshow", update);
  setInterval(update, 30_000);
  void refresh();
})();
