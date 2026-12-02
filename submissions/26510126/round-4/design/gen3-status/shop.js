// 가게 탭(재고·장부) 첫 화면. 숫자는 사실만, 판정 색 없이. 손실만 빨강(app/DESIGN.md 장부 규칙).
(function () {
  "use strict";
  const $ = (id) => document.getElementById(id);
  const esc = (s) => String(s ?? "").replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
  const fmt = (n) => (n == null ? "—" : Math.round(n).toLocaleString("ko-KR"));
  const num = (n) => `<span class="num">${fmt(n)}</span>`;
  const left = (h) => (h < 1 ? `${Math.round(h * 60)}분` : h < 24 ? `${Math.floor(h)}시간${Math.round((h % 1) * 60) ? ` ${Math.round((h % 1) * 60)}분` : ""}` : `${Math.floor(h / 24)}일 ${Math.round(h % 24)}시간`);
  const tile = (k, v, sub, cls = "") => `<div class="${cls}"><dt>${k}</dt><dd>${v}${sub ? `<span class="tsub">${sub}</span>` : ""}</dd></div>`;

  document.addEventListener("shopdata", (e) => {
    const d = e.detail;
    if (!d) { document.querySelector("main").insertAdjacentHTML("beforeend", '<p class="failed" role="alert">가게 자료를 읽지 못했어요. 잠시 뒤 새로 고쳐 보세요.</p>'); return; }
    if (d.sample) { $("sample").hidden = false; $("sampletext").textContent = d.sample_note; }

    if ($("shelf")) {
      const s = d.shelf_summary;
      $("tiles").innerHTML = tile("선반", `${num(s.units)}개`) + tile("12시간 안 만료", `${num(s.expiring_12h)}개`) +
        tile("결제서에 묶임", `${num(s.held)}개`) + tile("다음 도매 창", `<span class="num">${esc(s.next_window)}</span>`);
      $("shelf").innerHTML = d.shelf.map((u) => `<li class="row">
          <span class="cap g${esc(u.grade)}">${esc(u.grade)}<span class="sr-only">등급</span></span>
          <span class="rn">${esc(u.name)}${u.held ? ' <span class="tag">결제서에 묶임</span>' : ""}</span>
          <span class="rm"><span class="num">${left(u.left_h)}</span> 남음<br><span class="rsub">${u.price == null ? "값 아직 없음" : num(u.price) + " credits"}</span></span>
        </li>`).join("");
    }
    if ($("receipts")) {
      const t = d.days[0];
      $("dayh").innerHTML = `오늘 <span class="num">${esc(t.date)}</span>`;
      $("tiles").innerHTML = tile("판매", num(t.settle), "credits") + tile("매입", num(t.restock), "credits") + tile("폐기", num(t.expire), "credits 원가") +
        tile("순이익", `<span class="num ${t.profit < 0 ? "loss" : ""}">${t.profit < 0 ? "−" + fmt(-t.profit) : fmt(t.profit)}</span>`, "credits");
      $("days").innerHTML = `<caption class="sr-only">날마다 판매·매입·폐기·순이익 (credits)</caption>
        <thead><tr><th scope="col">날</th><th scope="col">판매</th><th scope="col">매입</th><th scope="col">폐기</th><th scope="col">순이익</th></tr></thead><tbody>` +
        d.days.map((x) => `<tr><th scope="row" class="num">${esc(x.date)}</th><td class="num">${fmt(x.settle)}</td><td class="num">${fmt(x.restock)}</td><td class="num">${fmt(x.expire)}</td>
          <td class="num ${x.profit < 0 ? "loss" : ""}">${x.profit < 0 ? "−" + fmt(-x.profit) : fmt(x.profit)}</td></tr>`).join("") + "</tbody>";
      const kind = { settle: "판매", expire: "폐기", restock: "매입" };
      $("receipts").innerHTML = d.receipts.map((r) => `<li class="row">
          <span class="cap k-${esc(r.kind)}">${kind[r.kind]}</span>
          <span class="rn">${esc(r.name)}${r.buyer ? `<br><span class="rsub">${esc(r.buyer)}</span>` : ""}</span>
          <span class="rm">${num(r.amount)}<br><span class="rsub"><span class="num">${esc(r.at)}</span>${r.fee ? `, 수수료 ${num(r.fee)}` : ""}</span></span>
        </li>`).join("");
    }
  });
})();
