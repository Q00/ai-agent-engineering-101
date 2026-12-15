import fs from 'node:fs/promises';
import path from 'node:path';

const profile=process.argv[2], output=process.argv[3], baseUrl=process.argv[4] || 'http://127.0.0.1:8765';
await fs.mkdir(output,{recursive:true});
const [port,browserPath]=(await fs.readFile(path.join(profile,'DevToolsActivePort'),'utf8')).trim().split(/\r?\n/);
const ws=new WebSocket(`ws://127.0.0.1:${port}${browserPath}`);
await new Promise((resolve,reject)=>{ws.onopen=resolve;ws.onerror=reject;});
let next=0;const waiting=new Map();const exceptions=[];
ws.onmessage=event=>{
  const message=JSON.parse(event.data);
  if(message.method==='Runtime.exceptionThrown')exceptions.push(message.params.exceptionDetails.text);
  if(message.id&&waiting.has(message.id)){
    const {resolve,reject,timer}=waiting.get(message.id);clearTimeout(timer);waiting.delete(message.id);
    message.error?reject(new Error(JSON.stringify(message.error))):resolve(message.result);
  }
};
function send(method,params={},sessionId){
  const id=++next;
  return new Promise((resolve,reject)=>{
    const timer=setTimeout(()=>{waiting.delete(id);reject(new Error('CDP timeout '+method));},20000);
    waiting.set(id,{resolve,reject,timer});ws.send(JSON.stringify({id,method,params,...(sessionId?{sessionId}:{})}));
  });
}
let session;
async function evaluate(expression){
  const result=await send('Runtime.evaluate',{expression,returnByValue:true,awaitPromise:true},session);
  if(result.exceptionDetails)throw new Error(result.exceptionDetails.text);
  return result.result.value;
}
async function until(expression){
  for(let i=0;i<100;i++){
    if(await evaluate(expression))return;
    await new Promise(resolve=>setTimeout(resolve,150));
  }
  throw new Error('UI condition not reached: '+expression);
}
async function screenshot(name){
  const result=await send('Page.captureScreenshot',{format:'png'},session);
  await fs.writeFile(path.join(output,name),Buffer.from(result.data,'base64'));
}
const checks={};
try{
  const target=await send('Target.createTarget',{url:'about:blank'});
  session=(await send('Target.attachToTarget',{targetId:target.targetId,flatten:true})).sessionId;
  await send('Page.enable',{},session);await send('Runtime.enable',{},session);
  await send('Emulation.setEmulatedMedia',{features:[{name:'prefers-reduced-motion',value:'reduce'}]},session);
  await send('Emulation.setDeviceMetricsOverride',{width:1440,height:1100,deviceScaleFactor:1,mobile:false},session);
  await send('Page.navigate',{url:baseUrl+'/r4'},session);
  await until(`document.querySelector('#referral-metrics')?.textContent.includes('실제 소개비 입금')`);
  checks.metric_labels=await evaluate(`Array.from(document.querySelectorAll('#referral-metrics label')).map(x=>x.textContent)`);
  checks.advertising_held=await evaluate(`document.querySelector('#referrals').textContent.includes('광고 보류')`);
  checks.default_actual_only=await evaluate(`document.querySelector('#referral-conversation-filter').value==='actual' && Array.from(document.querySelectorAll('#referral-conversation-rows tr')).every(x=>!x.textContent.includes('운영 점검'))`);
  await evaluate(`document.querySelector('#referrals').scrollIntoView()`);await screenshot('referrals-desktop.png');
  await evaluate(`document.querySelector('#referral-conversation-filter').value='all';document.querySelector('#referral-conversation-filter').dispatchEvent(new Event('change'))`);
  checks.probe_rows=await evaluate(`document.querySelectorAll('#referral-conversation-rows tr').length`);
  await evaluate(`document.querySelector('#referral-conversation-rows button').click()`);
  await until(`document.querySelectorAll('#detail .conversation-message').length>=2`);
  checks.service_messages=await evaluate(`document.querySelectorAll('#detail .conversation-message').length`);
  checks.service_fields_masked=await evaluate(`!(/0x[a-fA-F0-9]{40}|sk-proj-[a-zA-Z0-9_-]+/.test(document.querySelector('#detail-body').textContent))`);
  await screenshot('referral-conversation-desktop.png');
  checks.first_request_completed=await evaluate(`filteredRequests()[0]?.replied`);
  await evaluate(`document.querySelector('#close-detail').click();const completedIndex=filteredRequests().findIndex(x=>x.replied);document.querySelectorAll('#request-rows button')[completedIndex].click()`);
  await until(`document.querySelectorAll('#detail .conversation-message').length>=2`);
  checks.customer_messages=await evaluate(`document.querySelectorAll('#detail .conversation-message').length`);
  await evaluate(`document.querySelector('#detail .conversation')?.scrollIntoView({block:'center'})`);
  await screenshot('customer-conversation-desktop.png');
  await evaluate(`document.querySelector('#close-detail').click();document.querySelector('#referral-conversation-filter').value='actual';document.querySelector('#referral-conversation-filter').dispatchEvent(new Event('change'))`);
  await send('Emulation.setDeviceMetricsOverride',{width:390,height:1100,deviceScaleFactor:1,mobile:true},session);
  await evaluate(`document.querySelector('#referrals').scrollIntoView()`);
  await new Promise(resolve=>setTimeout(resolve,200));
  checks.mobile_no_page_overflow=await evaluate(`document.documentElement.scrollWidth<=innerWidth`);
  await screenshot('referrals-mobile.png');
  checks.runtime_exceptions=exceptions;
  checks.passed=checks.metric_labels.length===4&&checks.advertising_held&&checks.default_actual_only&&checks.probe_rows>=2&&checks.service_fields_masked&&checks.customer_messages>=2&&checks.mobile_no_page_overflow&&exceptions.length===0;
  await fs.writeFile(path.join(output,'UI-CHECKS.json'),JSON.stringify(checks,null,2));
  console.log(JSON.stringify(checks));
  if(!checks.passed)process.exitCode=1;
}catch(error){
  checks.runtime_exceptions=exceptions;
  checks.failed_stage=error.message;
  checks.dialog_state=await evaluate(`({open:document.querySelector('#detail').open,messages:document.querySelectorAll('#detail .conversation-message').length,containers:document.querySelectorAll('#detail .conversation').length})`).catch(()=>null);
  await fs.writeFile(path.join(output,'UI-FAIL-'+Date.now()+'.json'),JSON.stringify(checks,null,2));
  await screenshot('failed-dialog.png').catch(()=>{});
  throw error;
}finally{
  try{await send('Browser.close');}catch{}
  ws.close();
}
