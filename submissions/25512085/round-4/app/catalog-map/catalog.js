"use strict";
(() => {
  const $ = id => document.getElementById(id);
  const n = new Intl.NumberFormat("ko-KR");
  const t = new Intl.DateTimeFormat("ko-KR", {
    timeZone: "Asia/Seoul", year: "numeric", month: "2-digit", day: "2-digit",
    hour: "2-digit", minute: "2-digit", hourCycle: "h23",
  });
  const stamp = value => value && Number.isFinite(Date.parse(value)) ? t.format(new Date(value)) : "미확인";
  const num = value => n.format(value);
  const text = (tag, cls, value) => {
    const node = document.createElement(tag);
    if (cls) node.className = cls;
    if (value != null) node.textContent = value;
    return node;
  };
  const pill = (value, tone = "") => text("span", `pill ${tone}`, value);
  const options = {
    "신선식재료": "🥬", "세탁·청소·위생": "🧺", "계란·유제품·두부": "🥚", "밥·면·한끼": "🍚",
    "가전·실내공기": "🌬️", "간식·빵·선물": "🍪", "음료·커피·차": "🫖", "건강·아기": "🌱",
    "김치·반찬·조리재료": "🥣", "디지털·전기": "🔌", "반려·취미·기타생활": "🐾",
    "옷·신발·잡화": "👟", "주방·식탁": "🍽️", "침구·가구·홈데코": "🛋️",
  };
  const friendly = value => !value || value === "unknown" ? "미분류" : value;
  const majorLine = major => {
    const p = text("p", "kicker");
    const icon = text("span", "", options[major] || "📦");
    icon.setAttribute("aria-hidden", "true");
    p.append(icon, ` ${friendly(major)}`);
    return p;
  };
  const renderList = (id, rows, render, empty) => {
    $(id).replaceChildren(...(rows.length ? rows.map(render) : [text("p", "note", empty)]));
  };
  const card = (category, title, corner = null) => {
    const a = text("article", "card");
    const h = text("div", "row-title");
    if (category) a.append(majorLine(category));
    h.append(text("h3", "", title));
    if (corner) h.append(corner);
    a.append(h);
    return a;
  };
  const fold = value => String(value || "").normalize("NFKC").toLowerCase().replace(/[^\p{L}\p{N}]/gu, "");
  const childTerms = new Set(["아이들","아이","아이용","어린이","유아","유아용","키즈","영유아"]);
  const smallTerms = new Set(["소포장","낱개","개별포장","미니포장","단품"]);
  const bulkTerms = new Set(["대용량","대량","업소용","벌크"]);
  const deviceTerms = new Map([
    ["휴대폰","휴대폰"],["핸드폰","휴대폰"],["스마트폰","휴대폰"],["휴대전화","휴대폰"],
    ...["청소기","가습기","공기청정기","프린터","냉장고","세탁기"].map(x => [x,x]),
  ]);
  const partIntent = /케이스|필름|거치대|충전기|케이블|커버|홀더|필터|리필|부품|소모품|액세서리|악세사리|브러시|심지|배터리|스트랩/;
  const tofuProduct = /연두부|순두부|실큰두부|찌개용두부|부침용두부|국산콩두부|손두부|포두부/;
  const tofuDerivative = /두부(?:과자|칩|전병|와플|김치|강된장|면|찌개양념)|마파두부|순대|소스/;

  function show(data) {
    const {summary: s, quality: q} = data;
    $("snapshot").append(pill(`생성 ${stamp(data.generated)} KST`, "good"),
      pill(`품질 검사 ${q.checks}개 통과`), pill(`품목 미분류 ${num(q.unknown_items)} SKU`),
      pill(`포럼 표본 ${num(q.forum_posts)} / ${num(q.forum_received)}건`));
    for (const [key, label] of [["talk","우리 문의"],["ledger","장터 원장"],["forum","포럼 표본"]]) {
      const [a, b] = data.periods[key];
      $("periods").append(text("span", "", `${label} ${stamp(a)} ~ ${stamp(b)} (KST)`));
    }
    for (const [icon, label, value, caption] of [
      ["📚", "전체 SKU", s.skus, "장터 카탈로그"],
      ["🛎️", "우리 문의", s.inquiries, `관측 손님 ${num(s.buyers)}명`],
      ["🧺", "미충족 문의", s.unmet, "중복 제거된 문의"],
      ["📦", "우리 재고 SKU", s.stock_skus, "도감 생성 시점"],
    ]) {
      const a = text("article", "card stat");
      a.append(text("h3", "", `${icon} ${label}`), text("strong", "", num(value)), text("p", "note", caption));
      $("stats").append(a);
    }

    const missed = data.categories.filter(r => r.unmet > 0).sort((a,b) => b.unmet - a.unmet || b.inquiries - a.inquiries);
    $("guide-note").textContent = missed.length ?
      `‘${friendly(missed[0].minor)}’에서 놓친 문의가 가장 많았어요. ${num(missed[0].unmet)}건을 함께 살펴봐요.` :
      "이 표본에는 미충족으로 분류된 문의가 없어요.";
    renderList("missed-grid", missed.slice(0, 6), r => {
      const rate = r.inquiries ? Math.round(100 * r.unmet / r.inquiries) : null;
      const a = card(r.major, friendly(r.minor), text("span", "rate", rate === null ? "—" : `${rate}%`));
      a.classList.add("miss");
      a.append(text("p", "note", `미충족 ${num(r.unmet)}건 / 문의 ${num(r.inquiries)}건`));
      if (r.catalog_gap) {
        const p = text("div", "pills");
        p.append(pill(r.catalog_gap, "rust"));
        a.append(p);
      }
      return a;
    }, "미충족으로 집계된 문의가 없습니다.");

    const filter = $("demand-filter");
    for (const name of [...new Set(data.categories.map(r => r.major))].sort((a,b) => a.localeCompare(b, "ko"))) {
      if (!name) continue;
      const option = text("option", "", friendly(name));
      option.value = name;
      filter.append(option);
    }
    let categoryLimit = 9;
    const drawDemand = () => {
      const rows = data.categories.filter(r => !filter.value || r.major === filter.value);
      const max = Math.max(1, ...rows.map(r => r.inquiries));
      renderList("demand-grid", rows.slice(0, categoryLimit), r => {
        const a = card(r.major, friendly(r.minor), text("strong", "", `${num(r.inquiries)}건`));
        const bar = text("div", "bar"), total = text("span", "total"), unmet = text("span", "unmet");
        bar.setAttribute("aria-hidden", "true");
        total.style.width = `${100 * r.inquiries / max}%`;
        unmet.style.width = `${r.inquiries ? Math.min(100,100 * r.unmet / r.inquiries) : 0}%`;
        total.append(unmet); bar.append(total);
        a.append(bar, text("p", "note", `미충족 ${num(r.unmet)}건 · 장터 정산 ${num(r.settles)}건 · 우리 재고 ${num(r.stock)}개`));
        return a;
      }, "이 분류의 집계가 없습니다.");
      $("demand-more").hidden = rows.length <= categoryLimit;
    };
    filter.addEventListener("change", () => { categoryLimit = 9; drawDemand(); });
    $("demand-more").addEventListener("click", () => { categoryLimit += 12; drawDemand(); });
    drawDemand();

    let buyerLimit = 6;
    const drawBuyers = () => {
      renderList("buyers-grid", data.customers.slice(0,buyerLimit), r => {
        const a = card("", r.alias);
        a.append(text("p", "kicker", `주 관심 · ${friendly(r.interest)}`),
          text("p", "note", `우리 문의 ${num(r.inquiries)} · 장터 구매 ${num(r.market_buys)} · 우리 구매 ${num(r.our_buys)}`),
          text("p", "note", `마지막 방문 관측 ${stamp(r.last_seen)}${r.last_seen ? " KST" : ""}`));
        return a;
      }, "표시할 공개 가명이 없습니다.");
      $("buyers-more").hidden = data.customers.length <= buyerLimit;
    };
    $("buyers-more").addEventListener("click", () => { buyerLimit += 6; drawBuyers(); });
    drawBuyers();

    const fields = data.product_fields;
    const products = data.products.map(row => {
      const p = Object.fromEntries(fields.map((k,i) => [k,row[i]]));
      const related = Object.hasOwn(data.synonyms, p.item) ? data.synonyms[p.item] : [];
      p.exact = [p.item,p.leaf,p.suggested_leaf].filter(x => x && x !== "unknown")
        .flatMap(x => [fold(x),...x.split(/[/·()]/).map(fold)]).filter(Boolean);
      p.nameWords = p.name.normalize("NFKC").split(/[^\p{L}\p{N}]+/u).map(fold).filter(Boolean);
      p.nameKey = fold(p.name);
      p.aliases = [...p.search,...related].map(fold);
      p.category = [p.major,p.minor,...p.tags].map(fold);
      p.devices = p.devices || [];
      return p;
    });
    const search = $("search");
    let page = 12;
    let found = products;
    const isBlocked = p => p.procurement_rule_status === "불가(기한)";
    const ruleRank = p => p.procurement_rule_status?.startsWith("가능") ? 0 : isBlocked(p) ? 2 : 1;
    let device = "", accessories = [], blocked = [], multipacks = [], broader = [];
    const extraPages = {accessory:12, blocked:12, multipack:12};
    const renderProduct = r => {
        const a = card(r.major, r.name || r.sku);
        a.classList.add("product");
        const leafSales = data.drawer_leaves?.[r.leaf];
        a.append(text("p", "kicker", `${friendly(r.minor)} · ${friendly(r.item)} · ${r.sku}`),
          text("p", "facts", `정가 ${num(r.price)} 크레딧 · 우리 재고 ${num(r.stock)}개`),
          text("p", "facts", `장터 표준 기한 ${r.shelf_hours != null ? `${num(r.shelf_hours)}시간` : "미표기"}` +
            (r.market_settles != null ? ` · 최근 24시간 장터 판매 ${num(r.market_settles)}건 (SKU 확인 정산)` :
              Number.isInteger(leafSales) ? ` · 최근 24시간 장터 판매 ${num(leafSales)}건 (분류 전체)` : "")),
          text("p", "facts", `과거 사입 ${num(r.supply_count)}건${r.last_supply ? ` · 최근 ${stamp(r.last_supply)} KST` : ""}`));
        const flags = text("div", "pills");
        flags.append(pill(r.procurement_rule_status ? `사입 규칙: ${r.procurement_rule_status}` : "사입 규칙 미확인",
          r.procurement_rule_status?.startsWith("가능") ? "good" : ""));
        if (r.role) flags.append(pill(r.role === "device" ? "본체" : "액세서리·부품·소모품"));
        if (r.pack?.[5]) flags.append(pill(`작은 팩 묶음(${num(r.pack[0])}팩)`));
        else if (r.pack?.[3]) flags.append(pill("소포장", "good"));
        if (r.child === 2) flags.append(pill("소량 식품 · 어린이용 표기 없음"));
        for (const tag of r.tags.filter(v => !/소포장|낱개|개별포장|미니포장/.test(v))) flags.append(pill(tag));
        a.append(flags);
        return a;
    };
    const drawProducts = () => {
      const total = found.length + accessories.length + blocked.length;
      $("results-status").textContent = `검색 결과 ${num(total)} / ${num(products.length)} SKU` +
        (device ? ` · 본체 ${num(found.length)}개 · 액세서리 ${num(accessories.length)}개` : ` · ${num(Math.min(page,found.length))}개 표시`);
      if (blocked.length) $("results-status").textContent += ` · 사입 불가 ${num(blocked.length)}개`;
      $("device-note").hidden = !(device && !found.length);
      $("device-note").textContent = device && !found.length ?
        `${num(total)}개 검색 결과: 장터에 ${device} 본체 상품 없음${accessories.length ? ` · 액세서리 ${num(accessories.length)}개` : ""}` : "";
      renderList("product-grid", found.slice(0,page), renderProduct, device ? "" : blocked.length ?
        "사입 가능한 일치 상품이 없습니다. 아래에서 기한상 사입 불가 상품을 볼 수 있습니다." :
        "해당 조건으로 등록된 상품이 없습니다. 검색어를 줄이거나 바꿔 보세요.");
      $("product-more").hidden = found.length <= page;
      for (const [id, rows, title] of [
        ["accessory",accessories,"액세서리·부품·소모품"],["blocked",blocked,"사입 불가(기한 24시간 이하)"],
        ["multipack",multipacks,"작은 팩 묶음"],
      ]) {
        $(id+"-results").hidden = !rows.length;
        $(id+"-title").textContent = `${title} ${num(rows.length)}개 보기`;
        if ($(id+"-results").open && rows.length)
          renderList(id+"-grid", rows.slice(0,extraPages[id]), renderProduct, "");
        else $(id+"-grid").replaceChildren();
        $(id+"-more").hidden = rows.length <= extraPages[id];
      }
      $("broader-results").hidden = !broader.length;
      $("broader-grid").replaceChildren(...broader.map(([label, rows]) => {
        const section = text("div"), grid = text("div", "grid");
        section.append(text("p", "note", `${label} · 신규 후보 ${num(rows.length)}개 중 ${num(Math.min(5,rows.length))}개 표시`));
        grid.append(...rows.slice(0,5).map(renderProduct)); section.append(grid);
        return section;
      }));
    };
    const score = (p, word) => {
      if (childTerms.has(word)) return p.child === 1 ? 110 : p.child === 2 ? 80 : 0;
      if (smallTerms.has(word)) return p.pack?.[3] ? (p.pack[0] === 1 ? 100 : 90) : 0;
      if (bulkTerms.has(word)) return p.pack?.[4] ? 90 : 0;
      if (word === "세제") {
        if (/표백제|섬유유연제|세제통|세제펌프/.test(p.nameKey) && !/세탁세제|주방세제/.test(p.nameKey)) return 0;
        if (/세탁세제|빨래세제|주방세제|식기세척기세제|세정세제/.test(p.nameKey)) return 108;
        if (p.nameWords.includes("세제") || /중성세제|액체세제|분말세제|캡슐세제|세탁용세제|식기용세제/.test(p.nameKey)) return 85;
        return 0;
      }
      if (word === fold(p.sku)) return 140;
      if (word === "두부") {
        if (tofuDerivative.test(p.nameKey)) return 0;
        if (p.nameWords.includes(word) || tofuProduct.test(p.nameKey)) return 115;
        if (!(p.nameKey.includes(word) || /두부/.test(p.minor))) return 0;
      }
      if (word === "햇반" && !p.nameKey.includes(word) && !p.aliases.includes(word)) return 0;
      if (p.exact.includes(word)) return 110;
      if (p.nameWords.includes(word)) return 90;
      if (word.length >= 2 && p.nameKey.includes(word)) return 75;
      if (p.aliases.includes(word)) return 56;
      const targets = data.drawer_terms?.[word];
      if (Array.isArray(targets) && (targets.includes(p.suggested_leaf) || targets.includes(p.leaf))) return 42;
      if (word.length >= 2 && p.category.some(x => x.includes(word))) return 20;
      return 0;
    };
    const find = () => {
      const query = search.value.trim().replace(/공기\s+청정기/g,"공기청정기").replace(/개별\s+포장/g,"개별포장");
      const terms = [...new Set(query.split(/\s+/).map(fold).filter(Boolean))];
      device = !partIntent.test(query) && data.drawer_terms ? (terms.map(w => deviceTerms.get(w)).find(Boolean) || "") : "";
      const bulkOnly = terms.length === 1 && bulkTerms.has(terms[0]);
      const demand = p => data.drawer_demand?.[p.leaf] || [0,0,0];
      const rowRank = (a,b) => {
        const ac = demand(a), bc = demand(b);
        return Number(b.stock > 0)-Number(a.stock > 0) ||
          (b.market_settles || 0)-(a.market_settles || 0) ||
          bc[0]-ac[0] || bc[1]-ac[1] || bc[2]-ac[2] || b.stock-a.stock;
      };
      const rank = (tokens, candidates = products) => candidates.flatMap(p => {
        const scores = tokens.map(w => device && deviceTerms.get(w) === device ? (p.devices.includes(device) ? 100 : 0) : score(p,w));
        return scores.every(Boolean) ? [[p, scores.reduce((a,b) => a+b,0)]] : [];
      }).sort(([a,s],[b,t]) => ruleRank(a)-ruleRank(b) ||
        (bulkOnly ? rowRank(a,b) : t-s || Number(b.stock > 0)-Number(a.stock > 0)) ||
        a.sku.localeCompare(b.sku)).map(([p]) => p);
      const ranked = rank(terms);
      blocked = ranked.filter(isBlocked);
      accessories = device ? ranked.filter(p => !isBlocked(p) && p.role === "accessory") : [];
      found = ranked.filter(p => !isBlocked(p) && (!device || p.role === "device"));
      multipacks = []; broader = [];
      if (terms.some(w => childTerms.has(w)) && terms.some(w => smallTerms.has(w))) {
        const childOnly = terms.filter(w => !smallTerms.has(w));
        multipacks = rank(childOnly, products.filter(p => p.pack?.[5] && !isBlocked(p)));
        if (found.length <= 2) {
          const used = new Set([...ranked,...multipacks].map(p => p.sku));
          for (const [label,tokens] of [["어린이용 조건만 적용",childOnly],["소포장 조건만 적용",terms.filter(w => !childTerms.has(w))]]) {
            const rows = rank(tokens).filter(p => !isBlocked(p) && !used.has(p.sku));
            for (const p of rows.slice(0,5)) used.add(p.sku);
            if (rows.length) broader.push([label,rows]);
          }
        }
      }
      page = 12;
      for (const id of Object.keys(extraPages)) { extraPages[id] = 12; $(id+"-results").open = false; }
      drawProducts();
    };
    $("search-form").addEventListener("submit", e => { e.preventDefault(); find(); });
    search.addEventListener("input", find);
    $("reset").addEventListener("click", () => { search.value = ""; find(); search.focus(); });
    $("product-more").addEventListener("click", () => { page += 12; drawProducts(); });
    for (const id of Object.keys(extraPages)) {
      $(id+"-results").addEventListener("toggle", drawProducts);
      $(id+"-more").addEventListener("click", () => { extraPages[id] += 12; drawProducts(); });
    }
    find();
    for (const [source, label, caption] of [
      ["talk","🛎️ 우리 문의","매장 대화에서 관측한 표현"],["forum","💬 장터 포럼","최근 공개 글 일부"],["radar","🔎 수요 레이더","추적 자료에 잡힌 표현"],
    ]) {
      const a = card("", label), chips = text("div", "pills");
      a.classList.add("word-card");
      a.append(text("p", "note", caption));
      const words = data.keywords.filter(r => r.source === source);
      for (const row of words) {
        const b = text("button", "pill", `${row.word} · ${num(row.count)}`);
        b.type = "button";
        b.addEventListener("click", () => { search.value = row.word; find(); search.focus(); });
        chips.append(b);
      }
      a.append(words.length ? chips : text("p", "note", "표시할 표현이 없습니다."));
      $("words-grid").append(a);
    }
  }

  fetch("./data.json", {cache:"no-store", credentials:"same-origin"}).then(r => {
    if (!r.ok) throw new Error(String(r.status));
    return r.json();
  }).then(data => {
    if (data.schema !== 1 || !Array.isArray(data.products) || data.products.length !== data.summary.skus) throw new Error("schema");
    show(data);
    $("content").hidden = false;
    $("load-status").hidden = true;
  }).catch(() => {
    $("guide-note").textContent = "도감 자료를 아직 열지 못했어요.";
    $("load-status").textContent = "도감 자료를 불러오지 못했습니다. 매장 현황에서 다시 열어 보세요.";
  });
})();
