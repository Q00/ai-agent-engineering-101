"use strict";
// node management/aquarium_ops/test_store_visits.cjs — routes every request to local fixtures.
const {chromium} = require("playwright");
const fs = require("node:fs");
const path = require("node:path");
const assert = require("node:assert/strict");
const dir = path.resolve(__dirname, "../../app/store-presence");
const ui = new Set(["index.html","store.css","visitors.js","store.js"]);

async function run() {
  const browser = await chromium.launch({headless:true,
    ...(process.env.CHROME_PATH ? {executablePath:process.env.CHROME_PATH} : {})});
  try {
    const page = await browser.newPage({locale:"ko-KR",viewport:{width:1380,height:900}});
    page.setDefaultTimeout(9500);
    const posts = [], errors = [];
    let weather = "맑음", visitors = [], answer;
    page.on("pageerror", e => errors.push(e.message));
    await page.route("**/*", async route => {
      const req = route.request();
      const file = path.basename(new URL(req.url()).pathname);
      if (req.method() === "POST") {
        posts.push([file, req.postDataJSON()]);
        return route.fulfill({json:answer});
      }
      if (ui.has(file)) return route.fulfill({path:path.join(dir,file)});
      if (file === "visitors.json") return route.fulfill({json:{visitors}});
      if (file === "live_market.json") return route.fulfill({json:{
        village:{part:"오전", weekday:"수요일",weather,market_day:true,payday:true,wanting_to_come:51}
      }});
      if (file.endsWith(".jpg")) return route.fulfill({contentType:"image/svg+xml",
        body:'<svg xmlns="http://www.w3.org/2000/svg" width="1280" height="720"/>'});
      return route.fulfill({status:404,body:""});
    });
    const click = id => page.locator("#"+id).click();
    const phase = s => page.waitForFunction(s => document.querySelector(".scene").dataset.visit === s, s);
    const text = s => page.locator(s).textContent();
    const visible = q => page.locator(q).isVisible();
    const open = async () => {
      await page.goto("http://127.0.0.1:6790/store-presence/index.html");
      await page.waitForSelector(".vhud-pill.crowd");
    };
    const fits = async width => {
      await page.setViewportSize({width,height:910});
      const issues = await page.evaluate(() => {
        const rect = q => document.querySelector(q).getBoundingClientRect();
        const outside = (b,f) => b.left<f.left-1 || b.right>f.right+1 || b.top<f.top-1 || b.bottom>f.bottom+1;
        const errors = [], bounds=rect(".shop-floor");
        for (const q of [".vbody",".vname",".mgr-bubble",".vbubble"]) {
          if (outside(rect(q),bounds)) errors.push(q);
        }
        if (rect(".mgr-bubble").right>rect(".vbubble").left) errors.push("crossed speakers");
        if (rect(".vbubble").bottom>rect(".vbody").top+2) errors.push("covered head");
        if (rect(".village-hud").bottom>Math.min(rect(".vbubble").top,rect(".mgr-bubble").top)) errors.push("weather");
        for (const btn of document.querySelectorAll(".stage-btns button")) {
          if (outside(btn.getBoundingClientRect(),rect(".stage-bar"))) errors.push(btn.id);
        }
        return errors;
      });
      assert.deepEqual(issues,[],width+"px "+issues.join(","));
    };
    await open();
    await click("simVisitor");
    await phase("walk");
    const start = await page.locator(".vbody").boundingBox();
    await page.waitForTimeout(480);
    await click("toggleMotion");
    const stopped = await page.locator(".vbody").boundingBox();
    await page.waitForTimeout(2850);
    assert.ok(Math.abs(stopped.x-(await page.locator(".vbody").boundingBox()).x)<3);
    assert.equal(await visible(".vbubble"),false);
    await click("toggleMotion");
    await phase("ask");
    assert.ok((await page.locator(".vbody").boundingBox()).x>start.x+90);
    assert.ok(await visible(".hat0"));
    assert.equal(await text(".vbubble span"),"계란 20구 있나요?");
    assert.equal(await visible("#mgrBubble"),false);
    await phase("reply");
    assert.equal(await text("#mgrBubble span"),"네, 20구 있어요!");
    await page.waitForTimeout(300);
    for (const width of [1440,900,768,390,320]) await fits(width);
    assert.equal(posts.length,0);
    await phase("leave");
    assert.ok(await visible(".shopping"));
    console.log("PASS walk, pause/resume, ordered bubbles, preview bag, 5 viewport widths");
    await page.emulateMedia({reducedMotion:"reduce"});
    for (let i=1;i<6;i++) {
      await click("simVisitor");
      await phase("ask");
      assert.ok(await visible(".hat"+i));
      assert.equal(await page.locator(".visitor").count(),1);
      assert.equal(await visible("#mgrBubble"),false);
    }
    await phase("reply");
    await phase("leave");
    assert.ok(await visible(".unhappy"));
    assert.equal(posts.length,0);
    console.log("PASS 6 looks, interrupted playback, disappointed exit, reduced motion, zero preview POSTs");

    weather="비";
    const now = Math.floor(Date.now()/1000);
    const sample = {id:"t1-0",name:"손님-가나다라",ts:now,stage:"settled",item:"식료품",
      bubble:"계산 완료!",reply:"[문의] 긴 문의를 확인합니다. <b>손님</b>\n[답변] "+"상세 안내 문구 ".repeat(14)};
    visitors=[sample,{...sample,ts:now-400,name:"과거"}];
    await open();
    await phase("reply");
    assert.ok(await visible(".umbrella"));
    assert.equal(await text(".vbubble span"),"긴 문의를 확인합니다. <b>손님</b>");
    assert.equal(await page.locator(".vbubble span b").count(),0);
    assert.ok((await text("#mgrBubble span")).startsWith("상세 안내"));
    const look = await page.locator(".visitor").getAttribute("data-look");
    visitors[0]={...sample,id:"t1-1"};
    for (const width of [320,390,768,1440]) await fits(width);
    await phase("leave");
    assert.equal(await visible(".shopping"),false);
    await page.waitForTimeout(1600);
    assert.equal(await page.locator(".visitor").count(),0);
    console.log("PASS rain, escaped live messages, long replies, stale/renumbered records, no false sale");

    weather="눈";
    visitors=[{...sample,id:"t2-0",failed:true,ts:now+1}];
    await open();
    await phase("reply");
    assert.equal(look,await page.locator(".visitor").getAttribute("data-look"));
    assert.ok(await visible(".winter"));
    assert.ok(await visible(".unhappy"));
    assert.equal(await visible("#mgrBubble"),false);
    console.log("PASS winter scarf, consistent returning visitor, no reply shown for failed delivery");

    visitors=[];
    await open();
    await click("testVisitor");
    assert.equal(posts.length,0);
    answer={ok:true,reply:"테스트 안내",fast_path:true,has_checkout_jwt:true};
    await page.locator(".sim-chip").first().click();
    await phase("reply");
    assert.equal(await text("#mgrBubble span"),answer.reply);
    assert.equal(await visible(".shopping"),false);
    assert.equal(posts.length,1);
    assert.equal(posts[0][0],"test-a2a");
    assert.equal(posts[0][1].from,"손님-체험");
    answer={ok:false,error:"오류 예시"};
    await page.fill("#simTestInput","문의 예시");
    await click("simTestSend");
    await phase("reply");
    assert.equal(await visible("#mgrBubble"),false);
    assert.ok(await visible(".unhappy"));
    assert.equal(posts.length,2);
    assert.deepEqual(errors,[]);
    console.log("PASS separate mocked A2A success / failure, invoice is not settlement, no JS errors");
  } finally {await browser.close()}
}
run().catch(e=>{console.error(e);process.exitCode=1});
