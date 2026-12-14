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
    for (const width of [320,390,768,1440]) {
      await page.setViewportSize({width,height:900});
      const overflow=await page.locator("#harnessMonitor").evaluate(el=>
        [el,...el.querySelectorAll(".metric")].some(e=>e.scrollWidth>e.clientWidth+1||e.getBoundingClientRect().right>innerWidth+1));
      assert.equal(overflow,false,String(width));
      console.log("PASS visible metrics without clipping at",width);
    }
    await page.locator("#propBoardBody").evaluate(el=>el.appendChild(document.createElement("i")).id="retain");
    harness.updated_at+=60;
    Object.assign(metric,{ok:2,measured:3,fail:1,policy_blocked:1,success_rate:66.7,uncertain:1,transport_error:1});
    await page.clock.fastForward(61000);
    await page.waitForFunction(()=>document.querySelector("#harnessMonitor").textContent.includes("66.7%"),null,{timeout:4000});
    assert.equal(await page.locator("#retain").count(),1);
    assert.ok((await grid.innerText()).includes("미확정 송금 1건"));
    assert.ok((await grid.innerText()).includes("통신 오류 1"));
    console.log("PASS timed refresh, manual controls preserved, uncertain payment and error breakdown");
    await page.locator("#propBoardRefresh").click();
    await page.locator("#retain").waitFor({state:"detached",timeout:3000});
    await page.locator("#propBoardClose").click();
    await page.locator("#propBoardBtn").click();
    await grid.waitFor({timeout:3000});
    assert.deepEqual(errors,[]);
    assert.deepEqual(mutations,[]);
    console.log("PASS manual refresh and reopen without side effects or page errors");
  } finally {await browser.close();}
}
run().catch(e=>{console.error(e);process.exitCode=1;});
