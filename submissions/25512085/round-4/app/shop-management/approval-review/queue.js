"use strict";

(() => {
  const status = document.getElementById("status");
  const request = document.getElementById("request");
  const id = document.getElementById("request-id");
  const queueTtl = 600_000;
  const proofTtl = 10_000;
  const timeout = 5_000;
  const emptyRefresh = 60_000;
  const dateSkew = 1_250; // HTTP Date has second precision.
  const needsCheck = "검토 요청 확인 필요: 최신 검증을 확인할 수 없습니다.";
  let serverAnchor = -Infinity;
  let until = null;
  let expiryTimer;
  let active = null;
  let emptyUntil = 0;

  const fields = (value, names) => value !== null && typeof value === "object" &&
    !Array.isArray(value) && Object.keys(value).length === names.length &&
    names.every(name => Object.prototype.hasOwnProperty.call(value, name));
  const timestamp = value => Number.isSafeInteger(value) && value >= 0;
  const hex = (value, length) => typeof value === "string" && value.length === length && /^[0-9a-f]+$/.test(value);

  function valid(queue) {
    if (!fields(queue, ["schema", "checked_at", "items"]) || queue.schema !== 1 ||
        !timestamp(queue.checked_at) || !Array.isArray(queue.items) || queue.items.length > 1) return false;
    return queue.items.every(item => fields(item, ["id", "created", "base_version", "basic", "extra", "trials"]) &&
      hex(item.id, 64) && timestamp(item.created) && item.created <= queue.checked_at &&
      item.base_version === 11 && item.basic === 5 && item.extra === 4 && item.trials === 3);
  }

  function isAttestation(value) {
    return fields(value, ["schema", "serial", "verified_ms", "id", "nonce"]) && value.schema === 1 &&
      hex(value.serial, 32) && timestamp(value.verified_ms) && (value.id === null || hex(value.id, 64)) &&
      (value.nonce === null || hex(value.nonce, 32));
  }

  function challenge() {
    // Independent lane byte; taking the first 16 distinct draws uniformly samples a subset.
    const random = new Uint8Array(129);
    globalThis.crypto.getRandomValues(random);
    const bytes = new Set();
    for (const byte of random.subarray(1)) {
      bytes.add(byte);
      if (bytes.size === 16) break;
    }
    if (bytes.size !== 16) throw new Error("randomness unavailable");
    const keys = [...bytes].sort((a, b) => a - b).map(byte => byte.toString(16).padStart(2, "0"));
    return {lane: random[0] & 3, keys, nonce: keys.join("")};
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

  function expire(message) {
    if (until === null) return;
    const remaining = until - performance.now();
    if (remaining <= 0) invalidate(message);
    else expiryTimer = setTimeout(() => expire(message), Math.ceil(remaining));
  }

  async function get(url, controller) {
    return fetch(url, {
      method: "GET", mode: "same-origin", credentials: "same-origin", cache: "no-store",
      redirect: "error", signal: controller.signal,
    });
  }

  function readClock(response) {
    const date = response.headers.get("Date");
    const serverTime = Date.parse(date);
    if (!Number.isFinite(serverTime) || new Date(serverTime).toUTCString() !== date) return null;
    // A repeated or regressed HTTP Date must not renew an old snapshot or proof.
    serverAnchor = Math.max(serverAnchor, serverTime - performance.now());
    return serverTime;
  }

  async function smallJson(response, cap) {
    const reader = response.body.getReader();
    const bytes = new Uint8Array(cap);
    let offset = 0;
    try {
      for (;;) {
        const {done, value} = await reader.read();
        if (done) break;
        if (offset + value.length > cap) throw new Error("oversize");
        bytes.set(value, offset);
        offset += value.length;
      }
      return JSON.parse(new TextDecoder("utf-8", {fatal: true}).decode(bytes.subarray(0, offset)));
    } finally {
      void reader.cancel().catch(() => {});
    }
  }

  async function answer(lane, controller, live) {
    const response = await get(`${lane}/answer.json`, controller);
    if (response.status !== 200 || !live()) throw new Error("unavailable");
    const stamp = readClock(response);
    if (stamp === null) throw new Error("unavailable");
    const proof = await smallJson(response, 256);
    if (!live() || !isAttestation(proof) || proof.verified_ms > stamp + dateSkew) throw new Error("invalid");
    return proof;
  }

  async function marker(lane, name, controller, live) {
    if (!live()) throw new Error("unavailable");
    const response = await get(`${lane}/${name}.json`, controller);
    if (response.status !== 200 || !live() || readClock(response) === null) throw new Error("unavailable");
    const trigger = await smallJson(response, 64);
    if (!live() || !fields(trigger, ["schema"]) || trigger.schema !== 1) throw new Error("invalid");
  }

  async function verify(item, controller, live) {
    const {lane, keys, nonce} = challenge();
    const path = `./data/proof/${lane}`;
    const watermark = await answer(path, controller, live);
    if (watermark.nonce === nonce) throw new Error("reused challenge");
    await marker(path, "begin", controller, live);
    await Promise.all(keys.map(key => marker(path, `k${key}`, controller, live)));
    const endedAt = performance.now();
    await marker(path, "end", controller, live);
    while (live()) {
      const proof = await answer(path, controller, live);
      if (proof.serial !== watermark.serial) {
        if (proof.nonce !== nonce || proof.id !== item.id || proof.verified_ms <= watermark.verified_ms ||
            proof.verified_ms < endedAt + serverAnchor - dateSkew) throw new Error("unverified");
        return proof;
      }
      if (proof.nonce !== watermark.nonce || proof.id !== watermark.id || proof.verified_ms !== watermark.verified_ms) {
        throw new Error("inconsistent answer");
      }
      await new Promise(resolve => setTimeout(resolve, 150));
    }
    throw new Error("unavailable");
  }

  async function refresh() {
    if (active || document.hidden) return;
    emptyUntil = 0;
    if (!request.hidden) invalidate("검토 요청 확인 중");
    const controller = new AbortController();
    active = controller;
    let candidate = false;
    const current = () => active === controller && !document.hidden;
    const deadline = performance.now() + timeout;
    const live = () => current() && !controller.signal.aborted && performance.now() < deadline;
    const abortTimer = setTimeout(() => {
      controller.abort();
      if (current()) {
        active = null;
        invalidate(candidate ? needsCheck : "검토 요청 자료를 열 수 없습니다.");
      }
    }, timeout);
    try {
      const response = await get("./data/queue.json", controller);
      if (!live()) throw new Error("unavailable");
      if (response.status !== 200) {
        invalidate(response.status === 404 ? "검토 요청 자료가 없습니다." : "검토 요청 자료를 열 수 없습니다.");
        return;
      }
      const serverTime = readClock(response);
      if (serverTime === null) {
        invalidate("검토 요청 자료를 확인할 수 없습니다.");
        return;
      }
      const queue = await smallJson(response, 4096);
      if (!live()) throw new Error("unavailable");
      if (!valid(queue) || queue.checked_at > serverTime / 1000) {
        invalidate("검토 요청 자료를 확인할 수 없습니다.");
        return;
      }
      const queueUntil = () => queue.checked_at * 1000 + queueTtl - serverAnchor;
      const expired = "검토 요청 자료가 만료되었습니다.";
      if (queueUntil() <= performance.now()) {
        invalidate(expired);
        return;
      }
      const [item] = queue.items;
      clearTimeout(expiryTimer);
      if (!item) {
        emptyUntil = performance.now() + emptyRefresh;
        until = queueUntil();
        show("검토 요청 자료에 0건");
        expire(expired);
        return;
      }
      candidate = true;
      invalidate("검토 요청 확인 중");
      const proof = await verify(item, controller, live);
      if (!live()) throw new Error("unavailable");
      const now = performance.now();
      until = Math.min(queueUntil(), proof.verified_ms + proofTtl - serverAnchor, now + proofTtl);
      if (until <= now) throw new Error("expired");
      show("검토 요청 1건", item.id);
      expire(needsCheck);
    } catch {
      controller.abort();
      if (current()) invalidate(candidate ? needsCheck : "검토 요청 자료를 열 수 없습니다.");
    } finally {
      clearTimeout(abortTimer);
      if (active === controller) active = null;
    }
  }

  function hide() {
    if (active) active.abort();
    active = null;
    invalidate(needsCheck);
  }

  document.addEventListener("visibilitychange", () => document.hidden ? hide() : void refresh());
  window.addEventListener("pagehide", hide);
  window.addEventListener("pageshow", refresh);
  setInterval(() => {
    if (performance.now() >= emptyUntil) void refresh();
  }, 8_000);
  void refresh();
})();
