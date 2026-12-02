// 세 탭 공통: 머리말의 상태 한 줄, 채팅 탭 배지(기다리는 허락), 표본 띠. 각 페이지의 머리말 마크업은 정적이라 스크립트 없이도 탭은 동작한다.
(function () {
  "use strict";
  const $ = (id) => document.getElementById(id);
  const ally = new URLSearchParams(location.search).get("view") === "ally";
  if (ally) {
    document.body.classList.add("ally");
    document.querySelectorAll(".tabs a, .seg a").forEach((a) => { const u = new URL(a.href); u.searchParams.set("view", "ally"); a.href = u.pathname.split("/").pop() + u.search + u.hash; });
  }
  const menu = $("menu");
  if (menu) {
    $("morebtn").addEventListener("click", () => menu.showModal());
    $("menuclose").addEventListener("click", () => menu.close());
    menu.addEventListener("click", (e) => { if (e.target === menu) menu.close(); });
    $("copyurl").addEventListener("click", async () => {
      try { await navigator.clipboard.writeText(location.origin + "/"); $("copied").textContent = "복사했어요. 접속 코드는 따로 전해 주세요."; }
      catch (err) { $("copied").textContent = "복사하지 못했어요. 주소: " + location.origin + "/"; }
    });
  }
  const get = (u) => fetch(u, { cache: "no-store" }).then((r) => { if (!r.ok) throw new Error("HTTP " + r.status); return r.json(); });
  get("status-gen3.sample.json").then((d) => {
    const p = d.pulse;
    $("hstate").textContent = p.can_sell ? "팔 수 있어요" : "지금은 팔지 못해요";
    document.body.classList.toggle("stopped", !p.can_sell);
  }).catch(() => { $("hstate").textContent = "상태를 읽지 못했어요"; });
  get("shop.sample.json").then((d) => {
    const n = (d.consents || []).length, b = $("chatbadge");
    if (b && n && !ally) { b.hidden = false; b.innerHTML = `<span aria-hidden="true">${n}</span><span class="sr-only">, 기다리는 허락 ${n}건</span>`; }
    if ($("menurows") && d.menu) $("menurows").innerHTML = d.menu.map((r) => `<div><dt>${r.k}</dt><dd><b>${r.v}</b><span>${r.sub}</span></dd></div>`).join("");
    window.shopData = d;
    document.dispatchEvent(new CustomEvent("shopdata", { detail: d }));
  }).catch(() => document.dispatchEvent(new CustomEvent("shopdata", { detail: null })));
})();
