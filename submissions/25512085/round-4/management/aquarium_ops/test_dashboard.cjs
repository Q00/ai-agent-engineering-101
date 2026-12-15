// Run with the deployed CSS as base64 JSON on stdin. Browser traffic stays in the fixture.
"use strict";
const {chromium} = require("playwright");
const fs = require("node:fs");
const path = require("node:path");
const assert = require("node:assert/strict");
const css = JSON.parse(fs.readFileSync(0, "utf8").trim());
const assets = path.resolve(__dirname, "../../app/store-presence");
const now = Math.floor(Date.now()/1000);
const recent = {margin:1839,sales:2,storage:0,expired:0,network:0,fees:0,waiting:0,net:1839};
const excluded = {...recent,sales:5,margin:9905,storage:3477,network:411,net:6017};
const kpi = {generated_at:now,shops:54,rank:41,balance:3456789,revenue:242819,net:-59810,
  profit_asof:now,profit_windows:[
    {hours:1,recent,excluded,impact:-6017,change:-4178},
    {hours:3,recent,excluded:{...excluded,storage:12000,net:-2506},impact:2506,change:4346},
    {hours:6,recent:{...recent,margin:16447,storage:13180,expired:19671,network:1847,net:-18251},excluded:null,impact:null,change:null}],
  period_net:-52000,margin:31922,storage_estimate:37997,storage_tail:421,private_confirmed:3,private_unknown:0,
  network_actual:10057,network_confirmed:49,network_total:10057,network_next:206,network_waiting:0,
  windows:[24,6,1].map(hours=>({hours,median:15.4,p90:23.2,waiting:2,eligible:32,converted:16,conversion_pct:50,timeouts:0})),
  plan:{active:true,limited:true,clearance:[{name:"긴 이름의 C등급 무선 이어폰 예시",price:149000,
    review_price:141413,wait_h:6,hourly:1252,break_even_h:6,forecast_cost:7512,market_sales:0}],
    targets:Array.from({length:34},(_,n)=>({name:"상품 예시 " + n,source:"owner",base:2,cap:n%2,
      held:2,sold:1,expired:1,reason:"보관·폐기 반영 후 손실",profit:-450,wins:1,views:3,
      economics:{margin:600,replacement:88,expected_margin:256,carry:0,hours:0,spoilage:500,network:206}}))},
  expired:45925, storage:45807, sales:28,stock_in:29,stock_current:true,skus:38,units:55,
  last_supply:now-200,unknown:0,turns:731,busy:171,median_seconds:40.2,signed:140,delivered:103,
  carry:2695,costly:[{name:"긴 상품명이 들어가는 경우에도 정상 표시",hourly:1252}],
  pending:0,journal_pct:28.6,visitors:18,attachments:3,hour_settled:1,hour_busy:2};
async function test() {
  const browser = await chromium.launch({headless:true,
    ...(process.env.CHROME_PATH ? {executablePath:process.env.CHROME_PATH} : {})});
  try {
    const page = await browser.newPage({locale:"ko-KR"});
    const errors = [];
    page.on("pageerror", e => errors.push(e.message));
    let state = kpi;
    await page.route("**/*", async route => {
      const file = new URL(route.request().url()).pathname.split("/").pop();
      const send = (contentType,body) => route.fulfill({contentType,body});
      if (file === "index.html" || file === "visitors.js")
        return send(file.endsWith("js")?"application/javascript":"text/html; charset=utf-8",
                    fs.readFileSync(path.join(assets,file)));
      if (css[file]) return send("text/css",Buffer.from(css[file],"base64"));
      if (file.endsWith(".js")) return send("application/javascript","");
      if (file === "owner-summary.json" && state) return send("application/json",JSON.stringify(state));
      if (file === "visitors.json") return send("application/json",JSON.stringify({
        inquiry_count_60m:51,price_inquiry_count_60m:27,settled_count_60m:17,
        visitors:[{name:"테스트",ts:now-300,stage:"settled",reply:"결제서를 발급했습니다."}]}));
      return route.fulfill({status:404,body:""});
    });
    const text = selector => page.locator(selector).textContent();
    const show = async s => {
      state=s;
      await page.goto("http://127.0.0.1:6790/store-presence/index.html");
      await page.waitForFunction(() => !document.querySelector("#owner-notice").textContent.includes("확인하고 있습니다"),
                                 null,{timeout:3500});
    };
    await show(kpi);
    await page.waitForSelector(".chat-badge",{timeout:3000});
    assert.equal(await text(".chat-badge"),"응대 기록");
    assert.equal(await text("#owner-net"),"-59,810");
    assert.equal(await text("#owner-period"),"-52,000");
    assert.deepEqual(await page.locator("#owner-profit-rows tr:first-child td").allTextContents(),
                     ["+1,839","-6,017","-4,178"]);
    assert.deepEqual(await page.locator("#owner-profit-rows tr:nth-child(2) td").allTextContents(),
                     ["+1,839","+2,506","+4,346"]);
    assert.deepEqual(await page.locator("#owner-profit-rows tr:last-child td").allTextContents(),
                     ["-18,251","—","—"]);
    assert.ok((await text("#owner-profit-detail")).includes("집계에서 빠진 손익 +6,017"));
    assert.ok((await text("#owner-profit-detail")).includes("반올림"));
    assert.ok((await text("#owner-targets")).includes("재매입 원가 상승 88"));
    assert.ok((await text("#owner-targets")).includes("폐기 500 · 송금 206"));
    assert.ok((await text("#owner-profit-note")).includes("확인 중"));
    console.log("PASS outgoing gains, outgoing losses, missing history, fee rounding and marginal costs");
    assert.ok((await text("#owner-network")).includes("10,057 반영"));
    assert.ok((await text("#owner-conversion")).includes("50%"));
    assert.ok((await text("#owner-clearance")).includes("141,413 (미적용)"));
    assert.ok((await text("#owner-limits")).includes("보류 17종"));
    assert.equal(await page.locator("#owner-targets>div").count(),34);
    assert.equal(await text("#owner-loss"),"91,732");
    assert.equal(await text("#stat_visit"),"18명");
    assert.equal(await text("#stat_price"),"3건");
    assert.equal(await text("#stat_paid"),"1건");
    assert.equal(await text("#stat_issue"),"2건");
    for (const width of [320,390,768,1440]) {
      await page.setViewportSize({width,height:900});
      const card = page.locator("#owner-strip");
      const rect = await card.boundingBox();
      assert.ok(rect.x >= -1 && rect.x+rect.width <= width+1 && rect.y<450, JSON.stringify(rect));
      if (process.argv.includes("--preview") && width===390)
        console.log("preview " + (await card.screenshot()).toString("base64"));
      await page.locator(".owner-detail summary").first().click();
      await page.locator("#owner-limits").click();
      assert.ok(await page.locator("#owner-turns").isVisible());
      const clipped = await card.evaluate(n => Array.from(n.querySelectorAll("*"))
        .filter(el=>el.clientWidth>0 && el.scrollWidth>el.clientWidth+1)
        .map(el=>[el.tagName,el.id || el.className,el.clientWidth,el.scrollWidth]));
      assert.deepEqual(clipped,[]);
      assert.ok(await page.locator("#owner-profit-rows td").evaluateAll(cells=>
         cells.every(c=>c.clientHeight<35)), "single-line profit figures");
      await page.locator("#owner-limits").click();
      await page.locator(".owner-detail summary").first().click();
      console.log("PASS",width,"px",Math.round(rect.width),"px card, readable detail");
    }
    await show({...kpi,profit_windows:undefined,net:null,period_net:null,pending:1,private_unknown:1,stock_current:false,journal_pct:85,batch_errors:3,plan:{active:false},network_total:10263,network_waiting:1});
    assert.equal(await page.locator("#owner-profit-panel").isVisible(),false);
    assert.ok((await text("#owner-network")).includes("미확인 1건은 건당 206 추정"));
    assert.equal(await text("#owner-period"),"—");
    assert.ok((await text("#owner-notice")).includes("비공개 정산 1건"));
    assert.equal(await text("#owner-clearance"),"");
    assert.equal(await text("#owner-net"),"—");
    for(const msg of ["미확정 결제 1건","재고 동기화 지연","85%","3회 연속 실패"])
      assert.ok((await text("#owner-notice")).includes(msg));
    for (const s of [{...kpi,generated_at:now-360},null]){
      await show(s);
      assert.equal(await page.locator("#owner-ledger").isVisible(),false);
      assert.equal(await text("#stat_price"),"—");
    }
    assert.deepEqual(errors,[]);
    console.log("PASS counters, evidence-only labels, alarms, stale and missing feeds, no uncaught errors");
  } finally { await browser.close(); }
}
test().catch(e=>{console.error(e);process.exitCode=1;});
