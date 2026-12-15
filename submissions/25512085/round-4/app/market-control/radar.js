(() => {
  const root = document.getElementById("market-control");
  if (!root) return; // Loaded on store-presence as lightweight summary hook

  const filterInput = root.querySelector('[data-mc="filter"]');
  const statusEl = root.querySelector('[data-mc="status"]');
  const dataWrap = root.querySelector('[data-mc="data"]');
  const salesBox = root.querySelector('[data-mc="sales"]');
  const demandBox = root.querySelector('[data-mc="demand"]');
  const villagePill = document.getElementById("mcVillagePill");
  const gapsBox = document.getElementById("mcNicheGaps");
  const gapsTime = document.getElementById("mcGapsTime");
  const townBox = document.getElementById("mcTownThinking");
  const townTime = document.getElementById("mcTownTime");
  const buyersBox = document.getElementById("mcTrackedBuyers");
  const buyersCount = document.getElementById("mcBuyersCount");

  let oppData = null;
  let sumData = null;
  const fmt = new Intl.NumberFormat("ko-KR");
  const fmtTime = new Intl.DateTimeFormat("ko-KR", { hour: "2-digit", minute: "2-digit", hour12: false });
  const balanceTime = new Intl.DateTimeFormat("ko-KR", { timeZone: "Asia/Seoul", hour: "2-digit", minute: "2-digit", second: "2-digit", hour12: false });

  function esc(s) {
    return String(s ?? "").replace(/[&<>"']/g, c => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
  }

  function capacity(g) {
    if (g.seekers_count === 0 && g.town_seekers_count > 0) return "직접 문의 없음 · 구매 여력 별도 집계 안 함";
    const {can_afford_count: yes, cannot_afford_count: no, balance_unknown_count: unknown} = g;
    if (![yes, no, unknown].every(n => Number.isInteger(n) && n >= 0)) return "잔고 세부 집계 미제공";
    if (!yes && !no && unknown) return `잔고 미확인 <b>${fmt.format(unknown)}명</b> · 구매 여력 판단 보류`;
    return `여력 있음 <b>${fmt.format(yes)}명</b> · 부족 <b>${fmt.format(no)}명</b> · 잔고 미확인 <b>${fmt.format(unknown)}명</b>`;
  }

  function renderAll() {
    const q = (filterInput ? filterInput.value : "").trim().toLowerCase();

    // 1. Opportunity Radar + Customer Tracker
    if (oppData) {
      const v = oppData.village || {};
      if (villagePill) {
        const flags = [v.market_day ? "🛍️ 장날" : "", v.payday ? "💰 월급날" : ""].filter(Boolean).join(" · ");
        villagePill.textContent = `${v.weekday || ""} ${v.part || ""} · ${v.weather || ""} · 장터 출현 ${v.in_town_count || 0}가구${flags ? " · " + flags : ""}`;
      }
      if (gapsTime && oppData.updated_at) {
        gapsTime.textContent = `갱신 ${fmtTime.format(oppData.updated_at * 1000)}`;
      }
      const town = oppData.town_thinking;
      if (townTime) townTime.textContent = Number.isFinite(town?.observed_at)
        ? `타운 관측 ${balanceTime.format(town.observed_at * 1000)} KST` : "자료 미확인";
      if (townBox) {
        const list = Array.isArray(town?.top_items) ? town.top_items.filter(x =>
          !q || `${x.item} ${x.category || ""} ${x.sku || ""}`.toLowerCase().includes(q)) : [];
        townBox.innerHTML = list.length ?
          `<table class="mc-table"><thead><tr><th>품목</th><th class="mc-num">언급 주민</th><th class="mc-num">미충족 신호</th><th>우리 재고</th></tr></thead><tbody>${list.slice(0, 10).map(x =>
              `<tr><td>${esc(x.item)}${x.category ? `<br><small>${esc(x.category)}</small>` : ""}</td><td class="mc-num">${fmt.format(x.residents_count)}명</td><td class="mc-num">${fmt.format(x.unmet_count)}명</td><td>${x.our_stock === true ? "있음" : "없음"}</td></tr>`
            ).join("")}</tbody></table>` :
          `<p class="mc-note">${town?.input_status?.state === "ok" ? "조건에 맞는 타운 수요가 없습니다." : "타운 생각 자료 미확인"}</p>`;
      }

      const gaps = (oppData.niche_gaps || []).filter(g => !q || `${g.item} ${g.sku || ""} ${g.action_tag} ${(g.seekers_sample || []).join(" ")}`.toLowerCase().includes(q));
      if (gapsBox) {
        if (!gaps.length) {
          gapsBox.innerHTML = '<p class="mc-note">일치하는 틈새 기회 상품이 없습니다.</p>';
        } else {
          gapsBox.innerHTML = gaps.map(g => {
            const cls = g.monopoly ? "monopoly" : g.tier === "blue" ? "blue" : "";
            const bcls = g.monopoly ? "monopoly" : g.tier === "blue" ? "blue" : g.in_town_count > 0 ? "hot" : "wait";
            return `<article class="mc-gap-item ${cls}">
              <div class="mc-gap-top">
                <span class="mc-gap-name">${g.kind === "goods" ? "🔌 " : "🥬 "}${esc(g.item)}</span>
                <span class="mc-badge ${bcls}">${esc(g.action_tag)}</span>
              </div>
              <div class="mc-gap-stats">
                <span>포럼 수요 <b>${g.seekers_count}명</b></span>
                ${g.town_seekers_count > 0 ? `<span>· 타운 생각 <b>${fmt.format(g.town_seekers_count)}명</b> (미충족 ${fmt.format(g.town_unmet_count)}명)</span>` : ""}
                <span>· 장터 출현 <b>${g.in_town_count}명</b></span>
                <span>· 공급 가게 <b>${g.market_holders}곳</b></span>
                <span>· 예상가 <b>${g.est_price > 0 ? `${fmt.format(g.est_price)}원` : "미확인"}</b></span>
              </div>
              <div class="mc-gap-stats">${capacity(g)}</div>
              ${g.seekers_sample && g.seekers_sample.length ? `<div class="mc-gap-stats">주요 손님: <b>${esc(g.seekers_sample.slice(0, 4).join(", "))}</b></div>` : ""}
            </article>`;
          }).join("");
        }
      }

      const buyers = (oppData.tracked_buyers || []).filter(b => !q || `${b.buyer} ${b.item} ${b.sku || ""} ${b.lives_in || ""} ${b.excerpt || ""}`.toLowerCase().includes(q));
      if (buyersCount) buyersCount.textContent = `${buyers.length}건 추적 중`;
      if (buyersBox) {
        if (!buyers.length) {
          buyersBox.innerHTML = '<p class="mc-note">조건에 맞는 추적 고객이 없습니다.</p>';
        } else {
          buyersBox.innerHTML = buyers.slice(0, 18).map(b => {
            const rCls = b.readiness === "hot" ? "hot" : b.readiness === "saving" ? "saving" : b.readiness === "ready_wait" ? "blue" : "wait";
            const target = b.est_price > 0 ? `목표 약 ${fmt.format(b.est_price)}원` : "목표가 미확인";
            const walletHtml = b.balance_credits !== null && b.balance_credits !== undefined
              ? `<div class="mc-wallet-bar">
                   <span>💰 관측 지갑 잔고 <b>${fmt.format(b.balance_credits)}원</b> (${target}${Number.isFinite(b.afford_pct) ? ` · <b>${b.afford_pct}%</b>` : ""})${Number.isFinite(b.balance_observed_at) ? ` · ${balanceTime.format(b.balance_observed_at * 1000)} KST 관측` : ""}</span>
                   ${Number.isFinite(b.afford_pct) ? `<span class="mc-bar-track"><span class="mc-bar-fill ${b.afford_pct < 100 ? "low" : ""}" style="width:${Math.min(100, b.afford_pct)}%"></span></span>` : ""}
                 </div>`
              : `<div class="mc-wallet-bar"><span>💰 지갑 잔고 미확인 (${target}${b.recent_orders ? ` · 최근 구매 ${b.recent_orders}건` : ""})</span></div>`;
            const sigs = (b.signals || []).map(s => `<span class="mc-badge">${esc(s)}</span>`).join("");
            const stockTag = b.monopoly
              ? `<span class="mc-badge monopoly">🏆 우리 독점 보유</span>`
              : b.our_qty > 0
                ? `<span class="mc-badge hot">✅ 우리 보유 ${b.our_qty}개</span>`
                : `<span class="mc-badge wait">공급 ${b.market_holders}곳</span>`;
            return `<article class="mc-buyer ${b.readiness === "hot" ? "is-hot" : ""}">
              <div class="mc-buyer-head">
                <div class="mc-buyer-id">
                  <span>${b.in_town ? "🟢" : "⚪"} ${esc(b.buyer)}${b.lives_in ? ` (${esc(b.lives_in)})` : ""}</span>
                  <span class="mc-badge ${rCls}">${esc(b.readiness_label)}</span>
                </div>
                 <span class="mc-badge">${esc(b.item)}${b.mentions > 0 ? ` · 포럼 ${fmt.format(b.mentions)}회` : ""}${b.town_mentions > 0 ? ` · 타운 생각 ${fmt.format(b.town_mentions)}회${b.town_unmet ? " · 미충족 신호" : ""}` : ""}</span>
                 ${Number.isFinite(b.last_mention_age_h) ? `<span class="mc-badge wait">마지막 언급 ${b.last_mention_age_h.toFixed(2)}시간 전</span>` : ""}
              </div>
              <div class="mc-buyer-meta">${stockTag}${sigs}</div>
              ${walletHtml}
              ${b.excerpt ? `<p class="mc-excerpt">“${esc(b.excerpt)}”</p>` : ""}
            </article>`;
          }).join("");
        }
      }
    }

    // 2. Existing summary.json Sales & Demand tables
    if (sumData) {
      if (dataWrap) dataWrap.hidden = false;
      if (statusEl && sumData.generated_at) {
        statusEl.textContent = `관측 원장 #${sumData.through_seq || "-"} · ${fmtTime.format(sumData.generated_at * 1000)} 기준`;
      }
      const sales = (sumData.market_sales || []).filter(s => !q || `${s.name} ${s.sku}`.toLowerCase().includes(q));
      const spMap = (oppData && oppData.sku_prices) || {};
      if (salesBox) {
        salesBox.innerHTML = sales.length
          ? `<table class="mc-table"><thead><tr><th>상품</th><th class="mc-num">시장가(중앙)</th><th class="mc-num">체결</th><th class="mc-num">가구</th></tr></thead><tbody>${sales.map(s => {
              const sp = spMap[s.sku];
              const ptxt = sp ? `${fmt.format(sp.median)}원<br><small style="color:var(--mc-muted);font-weight:500">${fmt.format(sp.min)}~${fmt.format(sp.max)}</small>` : "—";
              return `<tr><td>${esc(s.name)}</td><td class="mc-num">${ptxt}</td><td class="mc-num">${s.settled}</td><td class="mc-num">${s.households}</td></tr>`;
            }).join("")}</tbody></table>`
          : '<p class="mc-note">일치하는 체결 기록이 없습니다.</p>';
      }
      const demand = (sumData.demand || []).filter(d => !q || `${d.name} ${d.sku}`.toLowerCase().includes(q));
      if (demandBox) {
        demandBox.innerHTML = demand.length
          ? `<table class="mc-table"><thead><tr><th>상품</th><th class="mc-num">수요 가구</th><th class="mc-num">우리 재고</th></tr></thead><tbody>${demand.slice(0, 8).map(d => `<tr><td>${esc(d.name)}</td><td class="mc-num">${d.households}</td><td class="mc-num">${d.public_stock ?? 0}</td></tr>`).join("")}</tbody></table>`
          : '<p class="mc-note">일치하는 수요 전망이 없습니다.</p>';
      }
    }
  }

  async function refresh() {
    const [r1, r2] = await Promise.allSettled([
      fetch("/market-control/opportunities.json", { cache: "no-store" }).then(r => r.ok ? r.json() : null),
      fetch("/market-control/summary.json", { cache: "no-store" }).then(r => r.ok ? r.json() : null),
    ]);
    if (r1.status === "fulfilled" && r1.value) oppData = r1.value;
    if (r2.status === "fulfilled" && r2.value) sumData = r2.value;
    renderAll();
  }

  if (filterInput) filterInput.addEventListener("input", renderAll);
  refresh();
  setInterval(refresh, 30000);
})();
