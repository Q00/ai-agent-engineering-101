const test=require("node:test"),assert=require("node:assert/strict"),fs=require("node:fs"),path=require("node:path"),vm=require("node:vm");
const ui=path.resolve(__dirname,"../app/shop-management");
const html=fs.readFileSync(path.join(ui,"index.html"),"utf8"),js=fs.readFileSync(path.join(ui,"management.js"),"utf8");
function start(feed, status=200) {
  const els={}, frames=[], reads=[];
  for(const m of html.matchAll(/ id="([a-z]+)"/g))els[m[1]]={textContent:"",append(x){this.textContent+=x.textContent;}};
  const document={hidden:false,getElementById:k=>els[k],createElement:()=>({textContent:""}),addEventListener(){}};
  let mono=0;
  vm.runInNewContext(js,{document,window:{addEventListener(){}},Intl,Date,performance:{now:()=>mono}, AbortController,
    setTimeout:()=>0,clearTimeout(){},setInterval:f=>frames.push(f),
    fetch:async (p,o)=>{reads.push([p,o]);return {ok:status===200,headers:{get:()=>new Date(2000000000000).toUTCString()},json:async()=>feed};}});
  return {els,reads,advance(ms){mono+=ms;frames[0]();}};
}
test("owner sees only evidence and clearly marked proposed tests; no writes",async()=>{
 const feed={schema:1,updated:2000000000,source:{state:"current",as_of:2000000000,through_seq:14},
  book:{count_settled:1,count_margined:0,known_margin_sum:null,latest:[{settle_seq:14,settled_at:1999999960,price:22,fee:null,cost:5,net:null,margin:null}]},
  events:{complete:false},advice:{state:"model_confirmed",items:[{selected:true,title:"재현 확인",test:"모의시험"}]},private:"PRIVATE_NO"};
 const {els,reads,advance}=start(feed);await new Promise(resolve=>setImmediate(resolve));
 assert.equal(reads.length,1);assert.equal(reads[0][0],"./data/status.json");assert.equal(reads[0][1].credentials,"same-origin");assert.equal(reads[0][1].method,undefined);
 assert.match(els.summary.textContent,/1건/);assert.match(els.deals.textContent,/거래이익 미확인/);assert.match(els.reviews.textContent,/모델 우선 제안/);
 assert.doesNotMatch(JSON.stringify(els),/PRIVATE_NO/);advance(301000);assert.equal(els.summary.textContent,"");assert.equal(els.reviews.textContent,"");
});
test("no login or incomplete sync never shows trade values",async()=>{
 for(const [code,state] of [[401,"current"],[200,"catching_up"]]){
  const p=start({schema:1,updated:2000000000,source:{state,as_of:2000000000},book:{count_settled:9}},code);
  await new Promise(resolve=>setImmediate(resolve));assert.doesNotMatch(p.els.summary.textContent,/9건/);assert.equal(p.els.deals.textContent,"");
 }
 assert.doesNotMatch(js,/\.offer\b|innerHTML|\/api\/chat|POST/);assert.doesNotMatch(html,/miniapp\.js/);
});
