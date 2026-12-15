(() => {
  'use strict';
  const $ = id => document.getElementById(id);
  const roles = {shop:'판매', analyst:'전략가', market:'시장분석가', stock:'재고분석가', inventory:'매입', marketing:'마케터', debugger:'매니저'};
  let adminConversation=null, resetting=false, viewGeneration=0;
  let tab = 'shelf', adminToken = null, lastData = null, busy = false, polling = false, jobsSignature = '';
  const money = n => typeof n === 'number' ? n.toLocaleString('ko-KR') : '확인 필요';
  const date = n => typeof n === 'number' && Number.isFinite(n) ? new Date(n*1000).toLocaleString('ko-KR',{month:'numeric',day:'numeric',hour:'2-digit',minute:'2-digit',hour12:false}) : '미확인';
  const el = (tag,text,cls) => { const n=document.createElement(tag); if(text!==undefined)n.textContent=String(text); if(cls)n.className=cls; return n; };
  function empty(id,text='확인된 기록이 없습니다.') { $(id).replaceChildren(el('p',text,'empty')); }
  function rows(id, items, render) { $(id).replaceChildren(); if(!items?.length)return empty(id); items.forEach(r=>$(id).append(render(r))); }
  function record(title,body,meta) { const n=el('article',undefined,'record'); n.append(el('strong',title),el('p',body,'record-body')); if(meta)n.append(el('small',meta)); return n; }
  function fields(id,data) { const dl=el('dl',undefined,'facts'); for(const [k,v] of data)dl.append(el('dt',k),el('dd',v??'미확인')); $(id).replaceChildren(dl); }
  const labels={open:'매입 창 열림',wait:'대기',recover:'대조·복구 우선',discover:'관측 준비',trade:'거래 운영', ready:'준비됨',complete:'완료',confirmed:'확인됨',settled:'정산됨',posted:'게시 확인',failed:'실패',pending:'대기',blocked:'차단',scheduled:'예약됨',checkout_released_unpaid:'미결제 예약 해제',reserved:'예약 중'};
  const describe=v=>typeof v==='string'?(labels[v]||v):'확인 필요';
  function setTab(name) {
    if(!['shelf','overview','strategy','timeline','admin','legacy'].includes(name))return;
    tab=name; document.querySelectorAll('.ops-tab').forEach(n=>n.hidden=n.id!==name);
    document.querySelectorAll('[data-tab]').forEach(b=>{if(b.dataset.tab===name)b.setAttribute('aria-current','page');else b.removeAttribute('aria-current');});
    document.querySelector('[data-tab="'+name+'"]')?.scrollIntoView({inline:'center',block:'nearest'});
    if(name==='admin')loadJobs();
  }
  document.querySelectorAll('[data-tab]').forEach(b=>b.addEventListener('click',()=>setTab(b.dataset.tab)));
  document.querySelector('.brand').addEventListener('click',()=>setTab('shelf'));
  async function api(path,options={}) { const r=await fetch(path,{cache:'no-store',...options}); let data; try{data=await r.json();}catch(_){throw Error('응답을 읽지 못했습니다. 새 배포가 적용됐는지 확인해 주세요.');} if(!r.ok)throw Error(data.error||'서버 연결을 확인해 주세요.'); return data; }
  function draw(d) {
    lastData=d;
    if(window.ShopShelf)window.ShopShelf.draw(d);
    if(window.ShopJournal)window.ShopJournal.draw(d);
    $('observed-at').textContent=(d.fresh?'최근 관측':'마지막 저장 기록')+' · '+date(d.observed_at)+' (서버 시각)';
    rows('ops-alerts',d.alerts,a=>el('p',a,'notice warning'));
    if(!d.alerts?.length)$('ops-alerts').replaceChildren();
    const metrics=[['지갑 잔액',money(d.balance_credits),'크레딧 · 관측 시점'],['보유 재고',String(d.inventory?.length||0),'개 · 판매 가능 여부는 아래 확인'],['판매 정산',String(d.sales?.length||0),'건 · 최근 관측 기록'],['매입 후보',String(d.plan?.remaining_targets?.length||0),'품목 · 유효 계획의 미소비 후보']];
    rows('metrics',metrics,r=>{const n=el('article',undefined,'metric');n.append(el('span',r[0]),el('strong',r[1]),el('small',r[2]));return n;});
    rows('inventory-list',d.inventory,u=>record(u.name||u.sku,`등급 ${u.grade??'미확인'} · 원가 ${money(u.cost)} · 제시가 ${money(u.pricing?.opening_price)} · 하한 ${money(u.pricing?.price_floor)}`,`${u.available?'관측상 사용 가능':'사용 불가 또는 미확인'} · ${u.id}`));
    const wf=d.workflow||{}, timing=d.supply_timing||{};
    fields('workflow-view', [['운영 단계',describe(wf.phase||wf.status)],['새 매입',wf.restock_allowed===true?'허용 조건 확인 중':wf.restock_allowed===false?'보류':'확인 필요'],['매입 창',typeof timing.open==='boolean'?(timing.open?'열림':'닫힘'):'미확인'],['다음 창 · 시장 시각',date(timing.opens_at_local!==undefined?timing.opens_at_local-(timing.local_minus_market_seconds||0):timing.opens_at)],['다음 창 · 서버 시각',date(timing.opens_at_local)],['관측 신뢰도',d.fresh?'900초 이내 저장 관측 · 거래 전 추가 검사':'오래됐거나 누락됨']]);
    if(d.guards)$('workflow-view').append(el('p',d.guards.text,'muted'));
    if(wf.reason)$('workflow-view').append(el('p',wf.reason,'muted'));
    const refresh=d.observation_refresh||{};
    if(refresh.status) {
      const states={waiting:'다음 조회 대기',running:'시장 관측 조회 중',refreshed:'관측 갱신 확인',deferred:'손님 응대·도구 실행 대기',blocked:'조회 도구 검사 필요',failed:'조회 실패 · 재시도 대기'};
      $('workflow-view').append(el('p',`자동 관측: ${states[refresh.status]||refresh.status} · 마지막 성공 ${date(refresh.last_success)} (서버 시각)`,'muted'));
    }
    rows('role-list',d.roles,r=>{const n=record(roles[r.role],r.label,`${r.model} · ${r.connected?'역할 연결됨':'상태 미확인'}`);n.append(el('small',r.role==='debugger'?'요청할 때만 호출':r.wake_at?'다음 확인 '+date(r.wake_at):'이벤트·일정에 따라 동작'));if(r.health && r.health.state!=='ok')n.append(el('small','모델 상태 확인 필요: '+r.health.state));return n;});
    const lifecycle=d.reservation_lifecycle?.units || [];
    rows('reservation-list',d.reservations?.length?d.reservations:lifecycle,r=>record(r.sku||r.unit_id||r.id,describe(r.state||r.status),r.saleable?'판매 가능 · 늦은 입금은 기존 결제 기록과 대조':'예약·입금·정산은 서로 다른 상태입니다.'));
    if(!d.reservations?.length&&!lifecycle.length)empty('reservation-list','현재 기록된 활성 예약이 없습니다. 판매 완료를 뜻하지는 않습니다.');
    const plan=d.plan||{};
    $('plan-status').textContent=`${plan.valid?'유효한 매입 계획':'유효 계획 없음 · 마지막 계획은 참고용'} · 작성 ${date(plan.at)} · 다음 분석 ${date(plan.next_at)} · 만료 ${date(plan.expires)}`;
    const mv=d.market_analyst;
    if(!mv)empty('market-view','두 분석가의 첫 논의를 기다리고 있습니다. 30분마다, 그리고 새 재고가 들어오면 바로 논의합니다.');
    else{const box=$('market-view'),talk=mv.talk||{};box.replaceChildren(el('p',`시장 분석 ${date(mv.at)} · 가격 결정 ${date(mv.decided_at)} · 다음 ${date(mv.next_at)}`,'muted'));
      const say=(who,cls,rows,text)=>{if(!rows.length)return;const n=el('div',undefined,'talk talk-'+cls);n.append(el('span',who,'talk-who'));for(const r of rows)n.append(el('p',text(r)));box.append(n);};
      const stance={agree:'동의',counter:'반박',own:'직접 결정',final:'최종'};
      say('시장분석가의 제안','market',talk.proposal||[],r=>`${r.name||''}: ${money(r.price)} 크레딧 — ${r.reason||''}`);
      say('재고분석가의 답','stock',talk.answer||[],r=>`[${stance[r.stance]||r.stance}] ${r.name||''}: ${money(r.price)} 크레딧 — ${r.reason||''}`);
      say('시장분석가의 재답변','market',talk.reply||[],r=>`${r.name||''}: ${money(r.price)} 크레딧 — ${r.reason||''}`);
      say('재고분석가의 최종 결정 (이 가격으로 판매)','final',talk.final||[],r=>`${r.name||''}: ${money(r.before)} → ${money(r.price)} 크레딧`);
      if(!(talk.final||[]).length)box.append(el('p',talk.note||'지금 따로 정한 가격은 없습니다. 평소 규칙의 가격으로 팔고 있습니다.','empty'));
      for(const a of mv.advice||[])box.append(record('시장분석가의 매입 추천 · '+(a.name||a.sku),a.reason||'',`${a.min_grade||''}등급 이상 · 예상 판매가 ${money(a.expected_sale_price)}`));}
    const openSkus=new Set((plan.remaining_targets||[]).map(r=>r.sku));
    rows('plan-list',plan.targets,t=>{if(window.ShopPlan)return window.ShopPlan.card(t,!plan.valid||openSkus.has(t.sku));const n=record(t.name||t.sku,t.reason,`${t.qty}개 · 전체 비용 상한 ${money(t.max_total_credits)} 크레딧`);n.classList.add('panel','ops-card');return n;});
    const b=d.budget||{};
    const batch=d.validation_batch||{};
    const holding=d.execution_pricing?.holding_seconds;
    fields('budget-view',[['계획 내 예산',money(plan.budget)+' 크레딧'],['계획 당시 누적 매입',money(plan.baseline_spent)+' 크레딧'],['현재 신규 재고 상한',money(b.max_new_stock_cost_credits)+' 크레딧'],['현재 총 견적 상한',money(b.max_supply_total_credits)+' 크레딧'],['보관료 예상 기간',holding===21600?'빈 자리 보충 · 보관료 6시간 기준 · 없는 품목 1개씩':holding===86400?'일반: 24시간 기준':'현재 기준 확인 필요'],['공통 규칙',batch.enabled?'새 매입 A/B등급 · 식품 잔여 48시간 초과 · 비용·예상 보관료 차감 후 예상 이익 5% · 누적 15만 크레딧 한도':'등급 A/B/C만 · null 매입 금지 · 누적 15만 크레딧 한도']]);
    if(batch.enabled)$('budget-view').append(el('p',batch.mode==='held-skus'
      ? `${batch.reason} · 보유 ${batch.held_units??'미확인'}/${batch.max_held_skus}개 (${batch.held_sku_count??'미확인'}종) · 빈 자리 ${batch.remaining_units}개. 새 품목은 1개, 최근 판매가 흑자로 확인된 품목은 품목당 ${batch.max_units_per_sku}개까지 보유하며 품절 후 다시 매입할 수 있습니다. 매입 한도는 누적 지출이 아니라 현재 보유 재고의 원가 합계에 적용됩니다.`
      : `${batch.reason} · 최대 ${batch.max_distinct_skus}종 × 품목당 ${batch.max_units_per_sku}개 · 누적 ${batch.acquired_units??'미확인'}/${batch.max_total_acquired_units}개 · 추가 ${batch.remaining_units}개까지. 판매 후에도 한도가 초기화되지 않습니다.`, 'notice'));
    if(b.status==='unavailable') {
      const reasons={observations_unavailable:'시장 관측이 없거나 오래되어 다시 조회해야 합니다.',stale_grade:'재고 등급 관측이 오래되어 다시 조회해야 합니다.',supply_schedule_unverified:'매입 일정을 아직 확인하지 못했습니다.',supply_schedule_stale:'저장된 매입 일정이 지나 새 일정을 조회해야 합니다.',invalid_observation:'관측 데이터의 누락·형식 오류를 확인해야 합니다.'};
      $('budget-view').append(el('p','예산 계산 보류: '+(reasons[b.code]||b.reason||'관측 확인 필요'),'notice warning'));
      if(b.code==='stale_grade') {
        const active=refresh.at && Math.abs((d.at||0)-refresh.at)<60;
        const note=active && refresh.status==='running'?'최신 재고를 조회 중입니다. 완료 후 매입 조건을 다시 계산합니다.':
          active && refresh.reason==='tool_busy'?'다른 도구가 실행 중이라 조회가 지연되고 있습니다. 현재 매입은 차단됩니다.':
          '관측 갱신 대기 또는 실패 상태입니다. 단순히 매입 창만 기다리는 상태와 다릅니다.';
        $('budget-view').append(el('p',note,'muted'));
      }
      if(b.detail)$('budget-view').append(el('small',b.detail));
    } else if(b.status==='advisory' && b.max_supply_total_credits===0) {
      if(batch.status!=='awaiting_sales_review')$('budget-view').append(el('p','예산 계산 완료 · 현재 매입 조건이나 수요 목표에 따라 추가 매입 예산이 0입니다.','muted'));
    }
    rows('purchases-list',[...(d.purchases||[])].reverse(),r=>record(r.sku,`${r.qty??'?'}개 · ${describe(r.status)}`,r.id));
    rows('sales-list',[...(d.sales||[])].reverse(),r=>{
      const n=record(r.name||r.sku,`${r.units??'?'}개 · 손익 ${money(r.net_profit)}`,`${date(r.at)} · ${r.receipt_id||''} · ${r.sku}`);
      if(r.profit_basis==='charged_storage') {
        n.append(el('small',`판매가 ${money(r.price)} − 매입가 ${money(r.purchase_cost)} − 판매 수수료 ${money(r.seller_fee)} − 매입 부대비용 ${money(r.acquisition_overhead_credits)}`));
        n.append(el('small',`참고: 보유 기간 전체에 12%/일을 적용한 보관료 상한 추정 ${money(r.estimated_storage_cost)} (손익에 미반영)`));
      }
      return n;
    });
    if(d.sales?.length)$('sales-list').append(el('p','손익은 판매 대금에서 매입가·판매 수수료·매입 부대비용(가스비와 입고 시 실제 청구된 보관료·포럼비)을 뺀 값입니다. 아직 청구되지 않은 보관료는 포함하지 않습니다.','muted'));
    rows('inquiry-list',[...(d.inquiries||[])].reverse(),r=>record('손님 재고 문의',r.text,date(r.at)));
    rows('reply-list',[...(d.replies||[])].reverse(),r=>record('Shop 응대',r.text,date(r.at)));
    rows('marketing-list',[...(d.marketing?.posts||[])].slice(-12).reverse(),r=>record(`${r.thread?'댓글':'홍보글'} · ${r.sku||'재고 안내'}`,`${describe(r.status)}${r.post_id?' · 글 #'+r.post_id:''}${r.text?'\n'+r.text:' · 본문은 최근 포럼 관측에 없을 수 있습니다.'}`,`${date(r.at)} · ${r.thread?'대상 글 #'+r.thread:'재고 기반 게시'}`));
    rows('activity-list',[...(d.activity||[])].reverse(),r=>record(`${roles[r.role]||r.role||'기존 기록'} · ${r.action}`,r.thought||'',date(r.ts)));
  }
  async function refresh() { if(polling)return; polling=true; $('refresh-ops').disabled=true; try{draw(await api('/api/operations'));}catch(e){$('ops-alerts').replaceChildren(el('p',e.message+' 마지막 화면은 자동 갱신되지 않았습니다.','notice warning'));}finally{polling=false;$('refresh-ops').disabled=false;} }
  $('refresh-ops').addEventListener('click',refresh);
  const states={queued:'대기',running:'작성 중',completed:'완료',failed:'오류',limited:'기본 보고서',interrupted:'재시작으로 중단'};
  function renderJobs(jobs) {
    busy=jobs.some(j=>['queued','running'].includes(j.status)); $('debug-send').disabled=busy||resetting||!adminToken||!adminConversation; $('debug-report').disabled=$('debug-send').disabled; $('debug-repair').disabled=$('debug-send').disabled; $('debug-reset').disabled=busy||resetting||!adminToken||!adminConversation;
    $('admin-status').textContent=busy?'매니저가 기록을 보는 중':'요청 대기';
    const sig=JSON.stringify(jobs); if(sig===jobsSignature)return; jobsSignature=sig;
    if(!jobs.length)return empty('debug-history','지금 점검을 눌러 운영 보고서를 받아 보세요.');
    const history=$('debug-history'), nearEnd=history.scrollHeight-history.scrollTop-history.clientHeight<100;
    rows('debug-history',jobs,j=>{const n=el('article',undefined,'debug-job'); n.append(el('p',j.text,'owner-bubble'),el('small',`${date(j.at)} · ${j.mode==='chat'?'대화':j.mode==='repair'?'도구 요청':'점검 보고'} · ${states[j.status]||j.status}`));
      if(j.reply)n.append(el('div',j.reply,'debug-answer'));else n.append(el('p',j.mode==='repair'?'도구와 기록을 읽고 도구를 시험하고 있습니다. 몇 분 걸릴 수 있고, 앱을 닫아도 계속 진행됩니다.':'가게 기록을 읽고 있습니다. 앱을 닫아도 계속 진행됩니다.','muted'));
      if(j.mode==='repair'){
        if(j.changes?.length)j.changes.forEach(c=>n.append(el('p',`${c.created?'새로 만듦':'교체됨'} · ${c.tool} v${c.version} · 테스트 통과`,'repair-change')));
        else if(j.reply)n.append(el('p','만들거나 교체한 도구 없음','muted'));
        if(j.steps?.length){const details=el('details');details.append(el('summary',`실행 내역 ${j.steps.length}단계`));j.steps.forEach(s=>details.append(record(s.action,s.summary,date(s.at))));n.append(details);}
      }
      return n;});
    if(nearEnd||followJob)history.scrollTop=history.scrollHeight;
    followJob=false;
  }
  async function loadJobs() { const generation=viewGeneration;try{const data=await api('/api/admin/jobs');if(generation!==viewGeneration)return;adminConversation=data.conversation;renderJobs(data.jobs||[]);}catch(e){$('admin-status').textContent='연결 확인 필요';$('debug-feedback').textContent=e.message;} }
  async function session() { try{const s=await api('/api/admin/session');adminToken=s.nonce;$('debug-send').disabled=!s.enabled;$('debug-report').disabled=!s.enabled;$('debug-repair').disabled=!s.enabled;if(s.preview)$('admin-status').textContent='로컬 모의 점검';await loadJobs();}catch(e){$('debug-send').disabled=true;$('debug-feedback').textContent=e.message;} }
  document.querySelectorAll('[data-debug]').forEach(b=>b.addEventListener('click',()=>{$('debug-message').value=b.dataset.debug;$('debug-message').focus();}));
  let retryRequest=null, followJob=false;
  async function send(text,mode){if(busy||resetting||!adminToken||!adminConversation||!text)return;
    if(!retryRequest||retryRequest.text!==text||retryRequest.mode!==mode||retryRequest.conversation!==adminConversation)retryRequest={text,mode,request_id:crypto.randomUUID(),conversation:adminConversation};
    $('debug-send').disabled=true;$('debug-report').disabled=true;$('debug-repair').disabled=true;$('debug-reset').disabled=true;
    try{await api('/api/admin/jobs',{method:'POST',headers:{'Content-Type':'application/json','x-admin-token':adminToken},body:JSON.stringify(retryRequest)});retryRequest=null;followJob=true;if(mode!=='report')$('debug-message').value='';$('debug-feedback').textContent='접수했습니다. 답이 오면 자동으로 표시됩니다.';await loadJobs();}catch(err){await loadJobs();$('debug-feedback').textContent=err.message;}
  }
  $('debug-form').addEventListener('submit',e=>{e.preventDefault();send($('debug-message').value.trim(),'chat');});
  $('debug-report').addEventListener('click',()=>send('지금 점검해서 운영 보고서를 줘.','report'));
  $('debug-repair').addEventListener('click',()=>{const text=$('debug-message').value.trim();
    if(!text){$('debug-feedback').textContent='무엇을 고치거나 알아볼지 먼저 적어 주세요. 예: 관측 도구가 계속 시간 초과로 실패해.';$('debug-message').focus();return;}
    if(confirm('매니저가 도구 하나를 고치거나 진단용 도구를 새로 만들어, 테스트 통과 시 바로 적용합니다. 진행할까요?'))send(text,'repair');});
  $('debug-reset').addEventListener('click',async()=>{
    if(busy||resetting||!adminConversation||!adminToken)return;
    resetting=true;$('debug-reset').disabled=true;$('debug-send').disabled=true;$('debug-report').disabled=true;$('debug-repair').disabled=true;
    try{
      const data=await api('/api/admin/conversation/reset',{method:'POST',headers:{'Content-Type':'application/json','x-admin-token':adminToken},body:JSON.stringify({conversation:adminConversation})});
      viewGeneration++;adminConversation=data.conversation;retryRequest=null;followJob=false;jobsSignature='';
      $('debug-message').value='';resetting=false;renderJobs(data.jobs||[]);
      $('debug-feedback').textContent='새 대화를 시작합니다. 이전 보고서와 대화는 다음 질문에 전달하지 않습니다.';
    }catch(err){resetting=false;await loadJobs();$('debug-feedback').textContent=err.message;}
  });
  if(window.miniapp)window.miniapp.offer('operator_context','Read the owner-selected dashboard panel and visible observation timestamp. No arguments. Read-only UI context, never permission to trade or modify tools.',()=>({panel:tab,observed_at:lastData?.observed_at??null,is_payment_authorization:false,is_repair_authorization:false})).catch(()=>{});
  if(location.hash)setTab(location.hash.slice(1));
  window.addEventListener('hashchange',()=>setTab(location.hash.slice(1)));
  refresh();session();setInterval(()=>{if(!document.hidden){refresh();if(tab==='admin'||busy)loadJobs();}},5000);
})();
