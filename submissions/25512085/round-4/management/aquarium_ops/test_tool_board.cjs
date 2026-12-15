"use strict";
const {chromium} = require("playwright");
const fs = require("node:fs");
const path = require("node:path");
const assert = require("node:assert/strict");
const html = fs.readFileSync(path.join(__dirname,"../../app/staff-chat/index.html"));
const now = Math.floor(Date.now()/1000);
const metric = {flow:"sales_handler -> supply_batch",calls:5,count:5,ok:1,fail:0,measured:1,
  success_rate:100,bought:1,unknown:0,policy_blocked:4,rate_limited:0,uncertain:0};
const harness = {updated_at:now,bdi_text:"Fixture BDI",transition_window:{lines:2000,start:now-4500,end:now-1},
  transitions:[metric,{...metric,flow:"supply_batch -> shop_inventory",measured:0,ok:0,success_rate:null,
  bought:0,policy_blocked:3,rate_limited:1,unknown:1}],
  linter:{total:4,needs_refactor:0,flagged:[],runtime:{supply_batch:metric}}};
harness.sales_qa={checked:now,version:90,status:"mismatch",
  manager:{status:"passed",cases:10,failed:0,attached:3,expected:3},
  legacy:{status:"mismatch",passed:false,cases:753,failed:46,missing:36,offer:10}};
const issue={kind:"permission",severity:"high",tool:"sales_handler",file:"logic.py",line:257,
  path:"app/market-control/sales_inventory_snapshot.json.tmp",first_at:now-60,
  reason:"권한 목록 확인",advice:"경로를 확인하세요. <img src=x onerror=fail()>"};
harness.handoff={ts:now,items:[{id:"GON-1234567890abcdef",group:"snapshot",tool:"sales_handler",version:90,
  reason:"재고 스냅샷 <img src=x>",review:true}],results:[{tool:"stock_probe",request_id:"ab".repeat(16),
  status:"queued",id:"GON-1111111111111111",ts:now}]};
const diagnostics=harness.linter.diagnostics={checked:4,updated_at:now,threshold:3,
  counts:{permission:2,suppressed:4,repeated:1,shared:1},unresolved:{demo:[2]},cleared:[],
  groups:[{id:"snapshot",title:"재고 스냅샷 저장 권한 불일치",members:["tmp","final","log","outer","inner"]},
          {id:"checkout",title:"결제서 감사 기록 저장 누락 위험",members:["audit"]},
          {id:"reservation",title:"예약 정보 저장 누락 위험",members:["hold"]}],
  findings:[{...issue,id:"tmp"},{...issue,id:"final",path:issue.path.slice(0,-4),line:263},
    {...issue,id:"log",line:270,kind:"repeated",file:"logs/x.log",reason:"PermissionError 동일 유형 3회",
      last_at:now,error_type:"PermissionError",count:3,path:""},
    ...[["outer",267],["inner",272],["audit",314],["hold",497]].map(([id,line])=>
      ({...issue,id,line,path:"",kind:"suppressed",severity:"warning",reason:"예외 처리 확인"})),
    {...issue,kind:"shared",severity:"info",sites:[{tool:"a",line:1},{tool:"b",line:2}]}]};
async function run() {
  const browser = await chromium.launch({headless:true, ...(process.env.CHROME_PATH ? {executablePath:process.env.CHROME_PATH} : {})});
  try {
    const page = await browser.newPage({locale:"ko-KR",timezoneId:"Asia/Seoul"});
    await page.clock.install();
    const errors=[], mutations=[];
    page.on("pageerror",e=>errors.push(e.message));
    await page.route("**/*",async route=>{
      const u=new URL(route.request().url());
      if(route.request().method()!=="GET") mutations.push(u.pathname);
      if(u.pathname.endsWith("/index.html"))
        return route.fulfill({contentType:"text/html; charset=utf-8",body:html});
      if(u.pathname.endsWith("proposals.json")) return route.fulfill({json:{harness}});
      return route.fulfill({json:{messages:[],ok:true}});
    });
    await page.goto("http://127.0.0.1:8297/staff-chat/index.html?board=1");
    const grid=page.locator('[data-metrics="transitions"]');
    await grid.waitFor({timeout:4000});
    const text=await grid.innerText();
    for (const s of ["성공 1/1","100%","표본 부족","정책 보류 4","호출 제한 1","집계 없음","판정 불가 1"])
      assert.ok(text.includes(s),s);
    assert.ok(!/null%|NaN|undefined/.test(text));
    assert.ok((await page.locator('[data-metrics="linter"]').innerText()).includes("매입 발생 1회"));
    const audit=page.locator("#toolAudit");
    const trace=page.locator("#gonariHandoff");
    assert.ok((await trace.innerText()).includes("진단 전달 0/1건"));
    assert.ok((await trace.innerText()).includes("제작 접수"));
    assert.ok((await audit.innerText()).includes("GON-1234567890abcdef · 승인 전용"));
    assert.equal(await trace.locator("img").count(),0);
    const qa=page.locator("#salesQA");
    for (const label of ["현재 판매 흐름 · 통과","10/10건","3/3건","검증 환경 불일치",
                         "707/753건 통과","46건 실패","발급 누락 36건","안내 조건 위반 10건"]) {
      assert.ok((await qa.innerText()).includes(label),label);
    }
    assert.equal(await qa.locator("[data-status=passed]").count(),1);
    console.log("PASS separate manager and legacy verdicts without combined success");
    const groups=audit.locator(".audit-cause");
    assert.equal(await groups.count(),3);
    assert.equal(await audit.locator(".audit-high").count(),1);
    assert.equal(await audit.locator(".audit-warning").count(),2);
    assert.ok((await audit.innerText()).includes("관련 진단 7건"));
    assert.ok((await audit.innerText()).includes("PermissionError 3회"));
    assert.equal(await audit.locator(".audit-detail:visible").count(),0);
    for (const [n,lines] of [[257,263,270,267,272],[314],[497]].entries()) {
      const card=groups.nth(n);
      const toggle=card.locator("summary");
      assert.ok((await toggle.innerText()).includes("상세 진단 "+lines.length+"건 펼치기"));
      await toggle.click();
      assert.equal(await card.locator(".audit-detail:visible").count(),lines.length);
      for (const line of lines) assert.ok((await card.innerText()).includes(line+"행"));
      assert.ok((await toggle.innerText()).includes("접기"));
      if (n) await toggle.click();
    }
    diagnostics.findings[2].count=4;
    harness.handoff.items[0].delivered=now+45;
    const decision={ts:now+45,choice:"observe",reason:"recovered"};
    Object.assign(harness.handoff.items[0],{decision,quiet:true,clean:8,precheck:{ts:now+10,kind:"mock_inventory"}});
    harness.handoff.stock=[{label:"이어폰 <img src=x>",sku:"G11111111",qty:1,price:140000,hourly:1200,wait:6,
      cost:7200,sold:0,quotes:1,trades:2,expires:now+90,decision:{...decision,choice:"price_review",reason:"holding_cost"}}];
    harness.handoff.effects=[{tool:"sales_handler",previous:90,version:91,at:now,delta:null,
      before:{n:30,ok:30,pct:100},after:{n:1,ok:1,pct:100},snapshot:{before:{n:30,failed:30},after:{n:1,failed:0},saved:now}}];
    Object.assign(harness.handoff.results[0],{status:"active",published_version:2,test:"passed",lint:"healthy"});
    harness.sales_qa.status="changed";
    harness.updated_at+=60;
    await page.clock.fastForward(61000);
    await page.waitForFunction(()=>document.querySelector("#toolAudit").innerText.includes("PermissionError 4회"),null,{timeout:4000});
    assert.equal(await groups.locator("details[open]").count(),1);
    assert.ok((await trace.innerText()).includes("진단 전달 1/1건"));
    assert.ok((await trace.innerText()).includes("매장 로드 확인"));
    const review=await trace.innerText();
    assert.ok(review.includes("모의 재고로 재검증 필요") && review.includes("요청 ID가 없어 도구 단위로 표시"));
    for (const marker of ["판단 기록 1건","매니저 판단 · 관찰","최근 정상 8회","가격 검토 · 변경 전 승인 필요",
                          "7,200cr","비교 보류","저장 권한 오류 동반 30/30건 → 0/1건"]) assert.ok(review.includes(marker),marker);
    assert.equal(await trace.locator("img").count(),0);
    assert.ok(!/null%|NaN|undefined/.test(review));
    console.log("PASS manager choice, inventory costs, recovered errors, version samples and escaped labels");
    console.log("PASS diagnosis ID, protected scope, completion and publication refresh");
    assert.ok((await qa.innerText()).includes("재검증 대기"));
    assert.equal(await qa.locator("[data-status=passed]").count(),0);
    harness.sales_qa.status="mismatch";
    assert.equal(await groups.first().locator(".audit-detail:visible").count(),5);
    await page.locator("#propBoardRefresh").click();
    await page.waitForFunction(()=>document.querySelector('#toolAudit details[open]')?.dataset.audit==="cause-snapshot");
    console.log("PASS seven findings in three independent cards, live counter, disclosure retained");
    await audit.locator("details[data-audit=info] summary").click();
    for(const s of ["권한 불일치","PermissionError 동일 유형 3회","예외 처리","공동 쓰기",
                     "sales_handler/logic.py 257행","b/logic.py 2행","경로를 확인하세요"])
      assert.ok((await audit.innerText()).includes(s),s);
    assert.equal(await audit.locator("img").count(),0);
    assert.ok((await page.locator("#salesAudit").innerText()).includes("점검 필요"));
    console.log("PASS four diagnostics, severity, sites, escaped text and sales summary");
    for (const width of [320,390,768,1440]) {
      await page.setViewportSize({width,height:900});
      assert.equal(await trace.evaluate(el=>el.scrollWidth>el.clientWidth+1),false);
      assert.equal(await qa.evaluate(el=>[el,...el.querySelectorAll(".qa-row")].some(e=>
        e.scrollWidth>e.clientWidth+1||e.getBoundingClientRect().right>innerWidth+1)),false,String(width));
      const overflow=await page.locator("#harnessMonitor").evaluate(el=>
        [el,...el.querySelectorAll(".metric")].some(e=>e.scrollWidth>e.clientWidth+1||e.getBoundingClientRect().right>innerWidth+1));
      assert.equal(overflow,false,String(width));
      assert.equal(await audit.evaluate(el=>[el,...el.querySelectorAll("article,code")].some(e=>
        e.scrollWidth>e.clientWidth+1||e.getBoundingClientRect().right>innerWidth+1)),false,String(width));
      console.log("PASS visible metrics without clipping at",width);
    }
    await page.locator("#propBoardBody").evaluate(el=>el.appendChild(document.createElement("i")).id="retain");
    harness.updated_at+=60;
    diagnostics.updated_at+=60;
    diagnostics.cleared=[{...issue,cleared_at:now+60}];
    diagnostics.findings=diagnostics.findings.slice(-1);
    diagnostics.groups=[];
    harness.sales_qa={status:"unverified"};
    harness.handoff.ts=now-300;
    diagnostics.counts={shared:1};
    Object.assign(metric,{ok:2,measured:3,fail:1,policy_blocked:1,success_rate:66.7,uncertain:1,transport_error:1});
    await page.clock.fastForward(61000);
    await page.waitForFunction(()=>document.querySelector("#harnessMonitor").textContent.includes("66.7%"),null,{timeout:4000});
    assert.equal(await page.locator("#retain").count(),1);
    assert.equal(await audit.locator("details[open]").count(),1);
    assert.equal(await audit.locator(".audit-high").count(),0);
    assert.ok((await qa.innerText()).includes("결과 확인 불가"));
    assert.ok((await trace.innerText()).includes("확인 대기"));
    console.log("PASS invalidated and unverified QA reports never show previous success");
    assert.ok((await audit.innerText()).includes("해제 1건"));
    assert.ok((await page.locator("#salesAudit").innerText()).includes("경고 없음"));
    console.log("PASS resolved issue, accordion retained and health reset");
    assert.ok((await grid.innerText()).includes("미확정 송금 1건"));
    assert.ok((await grid.innerText()).includes("통신 오류 1"));
    console.log("PASS timed refresh, manual controls preserved, uncertain payment and error breakdown");
    await page.locator("#propBoardRefresh").click();
    await page.locator("#retain").waitFor({state:"detached",timeout:3000});
    delete diagnostics.groups;
    diagnostics.findings=[issue,{...issue,kind:"suppressed",severity:"warning",line:314}];
    await page.locator("#propBoardClose").click();
    await page.locator("#propBoardBtn").click();
    await grid.waitFor({timeout:3000});
    assert.equal(await groups.count(),2);
    console.log("PASS older reports without group metadata show every finding");
    assert.deepEqual(errors,[]);
    assert.deepEqual(mutations,[]);
    console.log("PASS manual refresh and reopen without side effects or page errors");
  } finally {await browser.close();}
}
run().catch(e=>{console.error(e);process.exitCode=1;});
