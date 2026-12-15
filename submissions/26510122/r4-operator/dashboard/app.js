'use strict';
const $ = (id) => document.getElementById(id);
const number = (value) => value == null ? '—' : new Intl.NumberFormat('ko-KR').format(value);
const dates = new Intl.DateTimeFormat('ko-KR', {timeZone:'Asia/Seoul',month:'2-digit',day:'2-digit',hour:'2-digit',minute:'2-digit',hour12:false});
const times = new Intl.DateTimeFormat('ko-KR', {timeZone:'Asia/Seoul',hour:'2-digit',minute:'2-digit',hour12:false});
const timestamp = (value) => typeof value === 'number' ? value * 1000 : Date.parse(value);
const date = (value) => Number.isFinite(timestamp(value)) ? dates.format(new Date(timestamp(value))) : '미기록';
const ago = (value) => { const n = Math.max(0, Date.now()/1000 - timestamp(value)/1000); return !value || !Number.isFinite(n) ? '시각 미기록' : n < 60 ? '방금 갱신' : n < 3600 ? `${Math.floor(n/60)}분 전 갱신` : `${Math.floor(n/3600)}시간 전 갱신`; };
const causes = {exact_not_owned:['요청 SKU 미보유','warning'],owned_unavailable:['보유·판매 불가','warning'],no_candidate:['재고 후보 없음','warning'],conditions_held:['조건 확인 보류','warning'],offered:['상품 제안','good'],checkout:['결제서 전달','blue'],response_error:['응답 실패','warning'],lookup_unverified:['조회 검증 불가','warning'],in_progress:['응답 진행 중',''],plain_text:['일반 문구 응답',''],unclassified:['추가 분류 필요','']};
Object.assign(causes, {
  model_timeout:['모델 응답 시간 초과','warning'],
  model_invalid_response:['모델 응답 검증 실패','warning'],
  model_failed:['모델 호출 실패','warning'],
  native_tool_failed:['실행 도구 실패','warning'],
  inventory_prepare_failed:['재고 준비 실패','warning'],
  decision_authority_failed:['실행 권한 확인 실패','warning'],
});
const failureStages = {
  not_started:'처리 시작 전', prepare:'재고 준비', model:'모델 호출',
  decision_validation:'모델 결정 검증', authority:'실행 권한 확인',
  execute:'도구 실행', complete:'도구 결과 확인',
};
const inventoryMatches = {
  unknown:'재고 일치 여부 미확인', no_candidate:'재고 후보 없음 확인',
  exact_not_owned:'요청 SKU 미보유 확인', owned_unavailable:'보유·판매 불가 확인',
  offer_verified:'상품 후보 확인',
};
const requestOutcome = (r) => r.outcome ?? r.cause;
const conditionNames = {price_max:'최대 가격',quantity:'수량',grade:'등급',expiry:'유통기한',other:'기타 조건'};
const stateNames = {reserved:'예약',no_purchase:'구매 없음',sending:'전송 중',unknown:'전송 불확실',paid:'지급',accepted:'접수',arrived:'입고'};
let state = null;
let shown = 15;
let fetching = false;
let lastSuccess = 0;

function node(tag, className, text) {
  const element = document.createElement(tag);
  if (className) element.className = className;
  if (text != null) element.textContent = text;
  return element;
}
function replace(id, children) { $(id).replaceChildren(...children); }
function tag(text, kind='') { return node('span', `tag ${kind}`, text); }
function percentage(value, max) { return Math.max(0, Math.min(100, value / Math.max(1,max) * 100)); }
function freshness(id, at, validUntil) {
  const stale = validUntil != null && timestamp(validUntil) < Date.now();
  $(id).textContent = `${ago(at)}${stale ? ' · 만료' : ''}`;
  $(id).title = `스냅샷: ${date(at)}${validUntil ? ' / 유효: '+date(validUntil) : ''}`;
}

function metric(label, key, unit, icon) {
  const current = state.current[key], previous = state.previous[key];
  const article = node('article','metric');
  const head = node('div','metric-label',label);head.append(node('span','',icon));
  const value = node('div','metric-value',number(current));value.append(node('small','',unit));
  const delta = current == null || previous == null ? null : current - previous;
  const change = node('div',`metric-change ${delta > 0 ? 'up' : delta < 0 ? 'down' : ''}`);
  change.append(node('b','',delta == null ? '집계 불가' : delta === 0 ? '변화 없음' : `${delta > 0 ? '↑' : '↓'} ${number(Math.abs(delta))}${unit}`),node('span','',`직전 ${state.hours}시간 ${number(previous)}${unit}`));
  article.append(head,value,change);return article;
}

function renderChart() {
  const max = Math.max(1,...state.series.map(r=>Math.max(r.requests,r.settled)));
  replace('chart',state.series.map((r,i)=>{
    const col=node('div','bar-column');col.tabIndex=0;
    col.setAttribute('aria-label',`${date(r.start)}부터: 문의 ${r.requests}건, 정산 ${r.settled}건`);col.title=col.getAttribute('aria-label');
    for (const [key,color] of [['requests','blue'],['settled','teal']]) {
      const bar=node('div',`bar ${color}`);bar.style.height=`${percentage(r[key],max)}%`;col.append(bar);
    }
    const step = Math.max(1,Math.ceil(state.series.length/6));
    if (i%step===0 || i===state.series.length-1) col.append(node('span','bar-label',times.format(new Date(r.end*1000))));
    return col;
  }));
  $('period').textContent=`최근 ${state.hours}시간 · KST`;
  const now=state.current, prev=state.previous;
  $('chart-summary').textContent=`문의 ${number(now.requests)}건 / 직전 ${number(prev.requests)}건 · 응답 중앙값 ${now.p50_seconds == null ? '미확인' : now.p50_seconds.toFixed(1)+'초'} · 느린 5% 기준 ${now.p95_seconds == null ? '미확인' : now.p95_seconds.toFixed(1)+'초'}`;
}

function renderCauses() {
  const entries=Object.entries(state.current.outcomes ?? state.current.causes ?? {}).sort((a,b)=>b[1]-a[1]);
  replace('causes', entries.length ? entries.map(([key,count])=>{
    const [label,kind]=causes[key] || [key,''];
    const row=node('div','cause-line'), track=node('div','cause-track'), fill=node('div',`cause-fill ${kind}`);
    fill.style.width=`${percentage(count,state.current.requests)}%`;track.append(fill);
    row.append(node('span','',label),track,node('b','',number(count)));return row;
  }) : [node('div','empty', (state.current.outcomes ?? state.current.causes) == null ? '문의 추적 소스를 읽지 못했어요.' : '선택한 기간에 실제 문의가 없어요.')]);
}

function renderFunnel() {
  const c=state.current;
  const stages=[['실제 문의',c.requests,'시작된 문의'],['응답 전달',c.replied,'동일 문의 중'],['상품 제안',c.offered,'검증된 후보 1개 이상'],['결제서 발급',c.checkout_rows,'장부 신규 행'],['정산',c.settled,'정산 시각 기준']];
  replace('funnel',stages.map(([label,value,note])=>{const el=node('div','stage');el.append(node('label','',label),node('strong','',number(value)),node('small','',note));return el;}));
}

function renderRecovery() {
  const r=state.service_recovery;
  if(!r){replace('recovery-metrics',[node('div','empty','할인 장부가 아직 없거나 확인할 수 없어요.')]);return;}
  const values=[['신규 발급',r.issued,'선택한 기간'],['미사용 할인',r.available,'현재 전체'],['결제 대기',r.held,'서명된 결제에 적용'],['정산 사용',r.redeemed,'선택한 기간'],['정산 할인액',r.credits,'크레딧 · 선택한 기간']];
  replace('recovery-metrics',values.map(([label,value,note])=>{const element=node('div','stage');element.append(node('label','',label),node('strong','',number(value)),node('small','',note));return element;}));
}

function fundRow(label,value,total=false){
  const row=node('div',`fund-row ${total?'total':''}`),right=node('div');
  right.append(node('strong','',number(value)),node('small','',' 크레딧'));row.append(node('span','',label),right);return row;
}
function renderFunds() {
  const f=state.finance;
  freshness('finance-age',state.finance_at);
  if (!f){replace('funds',[node('div','empty','매입 판단 기록을 읽지 못했어요.')]);return;}
  const nodes=[fundRow('가용 현금',f.cash),fundRow('보관료·보유 비용 예상',f.holding_and_dues),fundRow('전체 준비금',f.cash_reserve),fundRow('추가 매입 가능액',f.spend_room,true)];
  if (f.spend_room===0) nodes.push(node('div','fund-alert','현재 기록상 추가 매입 여력 0. 찾는 물건이 있어도 자금 준비금 기준을 넘지 못하면 매입이 진행되지 않아요.'));
  nodes.push(node('p','footnote',`준비금 중 마일리지 ${number(f.benefits_buffer)} · 환불 ${number(f.refund_buffer)} · 미확정 매입 ${number(f.pending_cost)} 크레딧. 보관료·보유 비용은 전체 준비금에 포함됩니다.`));
  replace('funds',nodes);
}
function renderQuality() {
  const c=state.coverage, nodes=[];
  const row=(label,value)=>{const el=node('div','quality-row');el.append(node('span','',label),node('strong','',value));nodes.push(el);};
  row('문의 → 수요 해석 기록',`${c.parsed} / ${c.total}건`);
  const meter=node('div','quality-meter'),fill=node('span');fill.style.width=`${percentage(c.parsed,c.total)}%`;meter.append(fill);nodes.push(meter);
  row('수요 해석 미기록',`${c.pending_parse}건`);
  row('제외된 운영자 점검',`${state.excluded_probes}건`);
  row('문의 → 할인권 → 정산 연결',c.request_settlement_links ? `${c.request_settlement_links}건 확인` : '미연결');
  row('장부상 판매가 − 원가',`${number(state.current.ledger_margin)} 크레딧`);
  row('실제 순이익','미검증');
  if (c.trace_invalid_lines) row('해석하지 못한 로그 줄',`${c.trace_invalid_lines}줄`);
  replace('quality',nodes);
}

function filteredRequests() {
  const query=$('search').value.trim().toLocaleLowerCase(),cause=$('cause-filter').value;
  return state.requests.filter(r=>{
    const statusMatches = cause==='all' ||
      (cause==='unparsed' && !r.demand_recorded) ||
      (cause==='response_error' && r.cause===cause) ||
      requestOutcome(r)===cause;
    return statusMatches && (!query || r.items.some(i=>i.term.toLocaleLowerCase().includes(query)));
  });
}
function renderRequests() {
  if(!state)return;
  const rows=filteredRequests();
  $('request-count').textContent=number(state.requests.length);
  $('filtered-count').textContent=`${number(rows.length)}건 표시 대상`;
  replace('request-rows',rows.slice(0,shown).map(r=>{
    const tr=node('tr');
    const time=node('td','',date(r.at));
    const names=node('td','',r.items.length ? r.items.map(i=>i.term).join(' · ') : '수요 해석 미기록');
    const status=node('td'),[label,kind]=causes[requestOutcome(r)] || ['미분류',''];status.append(tag(label,kind));
    if(r.cause==='offered' && r.validations.includes('conditional_checkout_hold'))status.append(node('br'),tag('결제 조건 미확정','warning'));
    if(r.recovery){status.append(node('br'),tag(r.settlement_link==='recovery_code_settled'?'할인 사용 정산':'재방문 할인 발급',r.settlement_link==='recovery_code_settled'?'good':'blue'));}
    const count=r.items.reduce((n,i)=>n+i.current_candidates.length,0);
    const inventory=node('td','',state.errors.includes('공개 재고') ? '조회 불가' : !r.demand_recorded ? '대조 불가' : count ? `${count}개 관련 후보` : '이름 일치 없음');
    const latency=node('td','',r.latency_seconds==null?'미확인':`${r.latency_seconds.toFixed(1)}초`);
    const action=node('td'),button=node('button','','↗');button.type='button';button.setAttribute('aria-label',`${date(r.at)} ${r.items.map(i=>i.term).join(', ') || '미해석'} 문의 상세 보기`);button.addEventListener('click',()=>detail(r));action.append(button);
    tr.append(time,names,status,inventory,latency,action);tr.addEventListener('click',e=>{if(!e.target.closest('button'))detail(r);});return tr;
  }));
  $('request-empty').hidden=rows.length>0;
  $('show-more').hidden=shown>=rows.length;
  $('show-more').textContent=`문의 더 보기 (${rows.length-Math.min(shown,rows.length)}건)`;
}

function renderDemand(){
  freshness('demand-age',state.demand_at,state.demand_until);
  replace('demand-list',state.demand.length ? state.demand.slice(0,10).map((d,i)=>{
    const row=node('div','demand-row'),term=node('div','term',d.term),value=node('strong','',`${d.requests} `);
    term.append(node('small','',`${d.candidate_skus ? '현재 상품명 관련 후보 '+d.candidate_skus+'종' : '현재 상품명 일치 없음'}`));
    value.append(node('small','',`/ ${d.trial_eligible}건`));
    row.append(node('span','rank',String(i+1).padStart(2,'0')),term,value);return row;
  }):[node('div','empty','선택한 기간에 해석된 수요 기록이 없어요.')]);
  freshness('inventory-age',state.inventory_at,state.inventory_until);
  const offers=state.offers;
  const grades=offers.reduce((acc,r)=>(acc[r.grade]=(acc[r.grade]||0)+1,acc),{});
  const unique=new Set(offers.map(r=>r.sku)).size;
  replace('stock-summary',[node('span','',`공개 제안 ${number(offers.length)}단위`),node('span','',`${unique}종`),...Object.entries(grades).map(([g,n])=>node('span','',`${g}등급 ${n}`))]);
  const dedup=new Map();
  [...offers].sort((a,b)=>(timestamp(a.expires_at)||Infinity)-(timestamp(b.expires_at)||Infinity)).forEach(r=>{if(!dedup.has(r.sku))dedup.set(r.sku,r);});
  replace('stock-list',[...dedup.values()].slice(0,8).map(r=>{
    const row=node('div','stock-item'),name=node('div','stock-name');name.append(node('span','',r.name));
    const remaining=(timestamp(r.expires_at)-Date.now())/3600000;
    const expiry=!r.expires_at||!Number.isFinite(remaining)?'유통기한 미기록':remaining<0?'스냅샷 기준 기한 경과':`${remaining.toFixed(1)}시간 남음`;
    name.append(node('small','',`${r.sku} · ${expiry}`));row.append(node('span',`grade ${r.grade}`,r.grade),name,node('span','stock-price',`${number(r.price_credits)} 크레딧`));return row;
  }));
  if(!offers.length) replace('stock-list',[node('div','empty',state.errors.includes('공개 재고')?'재고 소스를 읽지 못했어요.':'공개 제안 재고가 없어요.')]);
}

function detail(r){
  $('detail-title').textContent=r.items.map(i=>i.term).join(' · ') || '수요 해석 미기록';
  const nodes=[node('p','detail-meta',`${date(r.at)} KST · 문의 ${r.id} · 응답 ${r.latency_seconds==null?'미확인':r.latency_seconds.toFixed(1)+'초'}`)];
  const [label,kind]=causes[requestOutcome(r)]||['미분류',''];nodes.push(tag(label,kind));
  if(r.cause==='offered' && r.validations.includes('conditional_checkout_hold'))nodes.push(node('p','','상품 사실은 안내했지만 구매 대상이나 결제 조건은 아직 확정되지 않아 결제서는 발급하지 않았습니다.'));
  nodes.push(node('h3','','문의 당시 확인된 근거'));
  const box=node('div','detail-box');
  const explanations={exact_not_owned:'전체 보유 재고에서 요청한 SKU가 없는 것을 확인했습니다. 허용한 경우에만 실제 대안을 안내하며, 발급된 회복할인은 별도 장부로 확인합니다.',owned_unavailable:'보유 기록은 있으나 예약·기한·가격 조건 등으로 현재 판매 가능한 단위를 확인하지 못했습니다. 미보유 할인 사유로 사용하지 않습니다.',no_candidate:'당시 공개 재고 조회가 전체 범위를 확인했고, 선택된 상품은 0개였습니다. 조건을 모두 충족하는 상품이 시장 전체에 없다는 뜻은 아닙니다.',conditions_held:'조건부 구매 요청 또는 가격·등급·유통기한 등 확인 때문에 결제서 발급이 보류됐습니다. 이 상태만으로 품절을 단정할 수 없습니다.',offered:'실제 공개 재고에서 1개 이상의 상품 후보를 골라 안내했습니다. 실제 결제·정산은 별도 장부 증거가 필요합니다.',checkout:'서명된 결제서가 전달된 기록이 있습니다. 송금·정산 완료와는 별도 단계입니다.',response_error:'모델 오류 또는 실패 응답 기록이 있습니다. 재고 부족과는 구분됩니다.',lookup_unverified:'재고 조회 결과를 검증하지 못했습니다. 품절로 집계하지 않습니다.',in_progress:'아직 고객 응답 전달 기록이 없습니다. 처리 진행 또는 로그 지연 여부를 확인해야 합니다.',unclassified:'현재 로그의 최종 상태만으로 원인을 확정할 수 없습니다.'};
  explanations.plain_text='일반 텍스트로 응답했고, 검증된 상품 후보를 골라 전달한 기록은 확인되지 않습니다. 응답이 왔다는 사실과 실제 상품 제안을 구분합니다.';
  Object.assign(explanations, {
    model_timeout:'상품 선택을 마치기 전에 모델 응답 제한 시간을 넘겼습니다.',
    model_invalid_response:'모델 응답이 상품 선택에 필요한 형식이나 검증 기준을 충족하지 못했습니다.',
    model_failed:'상품 선택에 필요한 모델 응답을 받지 못했습니다.',
    native_tool_failed:'모델 판단 이후 도구 실행이나 결과 확인에 실패했습니다.',
    inventory_prepare_failed:'모델 판단에 필요한 재고 자료를 준비하지 못했습니다.',
    decision_authority_failed:'모델 판단을 실행하는 데 필요한 권한을 확인하지 못했습니다.',
  });
  box.append(node('p','',explanations[requestOutcome(r)]||'추가 확인 필요'));
  if(r.cause==='response_error' && r.inventory_match){
    const evidence=[inventoryMatches[r.inventory_match], failureStages[r.failure_stage], r.error_type].filter(Boolean);
    box.append(node('p','detail-note',evidence.join(' · ')));
  }
  const selection=r.selected_count==null?'상품 선택 기록 없음':`상품 선택 ${r.selected_count}개`;
  const coverage=r.coverage_complete?' · 전체 범위 확인':r.cause==='response_error'?'':' · 전체 범위 미확인';
  box.append(node('p','detail-note',`${selection}${coverage} · 검증 레이블 ${r.validations.join(', ') || '미기록'}`));
  nodes.push(box);
  nodes.push(node('h3','','기록된 조건'));
  if(r.constraints.length){const c=node('div','detail-box');r.constraints.forEach(x=>c.append(node('p','',`${conditionNames[x.kind]||x.kind}: ${x.value}`)));nodes.push(c);}else nodes.push(node('p','detail-note',r.demand_recorded?'조건이 기록되지 않았습니다. 조건이 없다는 확정은 아닙니다.':'아직 수요 해석이 기록되지 않아 조건을 대조할 수 없습니다.'));
  nodes.push(node('h3','','현재 재고와 매입 연결 후보'));
  r.items.forEach(item=>{
    const div=node('div','detail-item');div.append(node('strong','',item.term));
    div.append(node('small','',item.current_candidates.length?'현재 상품명 일치: '+item.current_candidates.map(c=>`${c.name} (${c.sku}, ${number(c.price_credits)} 크레딧)`).join(' · '):'현재 상품명 일치 후보 없음. 의미·조건까지 확인한 품절 판정은 아닙니다.'));
    const candidates=item.procurement_candidates;
    div.append(node('small','',candidates.length?'문의 이후 요청어가 같은 매입 계획: '+candidates.map(p=>`${date(p.at)} ${p.sku} / ${p.plan_state} / ${p.intents.length?p.intents.map(i=>stateNames[i.state]||i.state).join(', '):'매입 시도 미기록'}`).join(' · '):'문의 이후 요청어가 같은 매입 계획 연결은 확인되지 않았습니다.'));
    nodes.push(div);
  });
  nodes.push(node('p','detail-note',`매입 탐색 목록 규칙 해당: ${r.trial_eligible?'예 (후보 없음 + 조건 기록 없음)':'아니오 / 해석 미기록'}. 문의가 기록됐어도 조건이 있으면 현재 탐색 목록에 포함되지 않습니다.`));
  nodes.push(node('h3','','이 문의에서 정산까지'));
  if(r.recovery){
    const benefit=r.recovery;
    nodes.push(node('div','detail-box',`이 문의에 발급한 할인권이 장부에서 연결됐습니다. 발급 ${date(benefit.issued_at)} · 사용 기한 ${date(benefit.expires_at)}. `+(r.settlement_link==='recovery_code_settled'?`해당 권리코드를 사용한 거래의 정산 ${date(benefit.settled)}, 할인 ${number(benefit.amount)}크레딧${benefit.status==='refunded'?' · 이후 환불 기록 있음':''}.`:benefit.amount!=null?`서명된 결제에 ${number(benefit.amount)}크레딧 할인 예약. 아직 정산은 확인되지 않았습니다.`:'아직 서명된 결제에 사용하지 않았습니다.')));
    nodes.push(node('p','detail-note','문의 → 할인권 → 결제 → 정산의 장부 연결입니다. 같은 실제 사람이나 가구라는 신원 인증을 뜻하지 않습니다.'));
  }else nodes.push(node('div','detail-box','미연결 · 이 문의와 같은 구매자의 정산을 직접 잇는 증거가 없습니다. 같은 상품이 팔렸다는 이유만으로 이 문의의 성과로 잡지 않습니다.'));
  nodes.push(node('h3','','실제 요청과 응답'));const chat=node('div','conversation');nodes.push(chat);
  replace('detail-body',nodes);$('detail').showModal();conversation(chat,'customer',r.id);
}

const referralActions={describe:'서비스 안내',partner:'협력샵 등록',offer:'견적 등록',discover:'견적 조회',introduce:'고객 소개',settle:'판매 확인·청구',paid:'소개비 입금 확인',status:'진행 상태 조회'};
const referralStatuses={available:'안내 완료',offers:'견적 조회 완료',partner_accepted:'협력샵 등록',offer_listed:'견적 등록',introduced:'소개 완료',fee_invoiced:'소개비 청구',fee_received:'소개비 입금 확인',not_processed:'요청 미처리',service_unavailable:'서비스 확인 필요',TASK_STATE_COMPLETED:'응답 완료'};

function renderReferrals(){
  const r=state.referrals;
  if(!r || r.status!=='ok'){
    replace('referral-metrics',[node('div','empty',r?.note || '소개 서비스 장부를 아직 확인하지 못했어요.')]);
    replace('referral-partners',[]);replace('referral-records',[]);replace('referral-conversation-rows',[]);
    $('referral-accounting').textContent='확인할 수 없는 장부를 0건으로 표시하지 않습니다.';
  }else{
    const m=r.metrics;
    const cards=[['등록 협력샵',m.registered_partners+'곳',`현재 유효 ${number(m.active_partners)}곳 · 살아 있는 견적 ${number(m.active_offers)}개`],
      ['고객 소개',number(m.introduced)+'건','누적 소개 확인서'],
      ['소개비 청구',number(m.invoiced_credits)+' 크레딧',`누적 ${number(m.invoices)}건 · 아직 입금 전 ${number(m.unpaid_credits)}크레딧`],
      ['실제 소개비 입금',number(m.received_credits)+' 크레딧',`체인 검증 완료 ${number(m.received)}건`]];
    replace('referral-metrics',cards.map(([label,value,note],i)=>{const card=node('article',`referral-metric ${i===3?'received':''}`);card.append(node('label','',label),node('strong','',value),node('small','',note));return card;}));
    $('referral-accounting').textContent=r.note;
    replace('referral-partners',r.partners.length?r.partners.map(p=>{const row=node('div','referral-record');row.append(node('strong','',p.shop),tag(p.active?'계약 유효':'계약 만료',p.active?'good':'warning'),node('small','',`견적 ${number(p.offers)}개 · 계약 기한 ${date(p.until)} KST`),node('small','',p.registered_at?`등록 확인 ${date(p.registered_at)}`:'등록 시각 미기록'));return row;}):[node('div','empty','등록된 협력샵이 아직 없어요. 가입·견적 등록 후 고객 연결이 시작됩니다.')] );
    const labels={received:'소개비 입금 확인',invoiced:'청구 · 입금 전',introduced:'소개 · 판매 미확인',expired:'소개 기한 경과'};
    replace('referral-records',r.rows.length?r.rows.slice(0,12).map(x=>{const row=node('div','referral-record');row.append(node('strong','',`${x.shop} · ${x.name}`),tag(labels[x.status]||x.status,x.payment_verified?'good':x.status==='invoiced'?'blue':''),node('small','',`${date(x.at)} 소개 · 청구액 ${x.fee_credits==null?'미청구':number(x.fee_credits)+'크레딧'}`));if(x.payment_verified)row.append(node('small','',x.received_at?`입금 확인 응답 ${date(x.received_at)}`:'입금 검증 완료 · 확인 시각 미기록'));return row;}):[node('div','empty','소개·청구·소개비 입금 기록이 아직 없어요.')] );
  }
  const conversations=(r?.conversations || []).filter(x=>timestamp(x.at)>=state.current.start*1000 && timestamp(x.at)<state.current.end*1000);
  const actual=conversations.filter(x=>!x.probe),probes=conversations.filter(x=>x.probe),mode=$('referral-conversation-filter').value;
  const visible=conversations.filter(x=>mode==='all'||(mode==='probe'?x.probe:!x.probe));
  $('referral-conversation-note').textContent=`선택 기간 · 실제 ${actual.length}건 / 운영 점검 ${probes.length}건. 모의 fixture는 이 목록에서 읽지 않습니다.`;
  replace('referral-conversation-rows',visible.slice(0,60).map(x=>{const row=node('tr');row.append(node('td','',date(x.at)),node('td','',referralActions[x.action]||x.action||'동작 미기록'),node('td','',referralStatuses[x.status]||x.status||'응답 미기록'));const kind=node('td');kind.append(tag(x.probe?'운영 점검':'실제 대화',x.probe?'':'blue'));row.append(kind);const action=node('td'),button=node('button','','대화 보기');button.type='button';button.addEventListener('click',()=>conversationDetail('referral',x.id,referralActions[x.action]||'소개 서비스 대화'));action.append(button);row.append(action);return row;}));
  $('referral-conversation-empty').hidden=visible.length>0;
  $('referral-conversation-empty').textContent=mode==='actual'?'선택한 기간에 실제 소개 서비스 대화가 없어요. 점검 대화는 필터를 바꾸면 볼 수 있습니다.':'선택한 구분에 남아 있는 대화가 없어요.';
}

let conversationVersion=0;
async function conversation(container,kind,id){
  const version=++conversationVersion;container.replaceChildren(node('div','empty','실제 요청·응답을 불러오는 중…'));
  try{
    const response=await fetch(`/api/r4/conversation?kind=${encodeURIComponent(kind)}&id=${encodeURIComponent(id)}`,{cache:'no-store',signal:AbortSignal.timeout(15000)});
    if(!response.ok)throw new Error('대화 조회 실패');const d=await response.json();
    if(version!==conversationVersion||!container.isConnected||!$('detail').open)return;
    const elements=[node('p','detail-note',d.coverage_note||'남아 있는 실제 대화 기록입니다.')];
    if(d.probe)elements.push(tag('운영 점검 · 실제 거래 성과에서 제외','warning'));
    for(const m of d.messages||[]){const bubble=node('article',`conversation-message ${m.role==='reply'?'reply':'request'}`),head=node('div','conversation-label',m.role==='reply'?'outseop-r4 응답':'상대 요청');if(m.at)head.append(node('small','',date(m.at)+' KST'));bubble.append(head);if(m.text)bubble.append(node('p','conversation-text',m.text));if(m.data!=null){const more=node('details','conversation-data'),summary=node('summary','','함께 전달된 구조화 데이터');more.append(summary,node('pre','',JSON.stringify(m.data,null,2)));bubble.append(more);}elements.push(bubble);}
    if(!d.reply_available)elements.push(node('p','detail-note','전달된 최종 응답 기록은 아직 없어요. 응답을 만들어 채우지 않습니다.'));
    container.replaceChildren(...elements);
  }catch(error){if(version===conversationVersion&&container.isConnected)container.replaceChildren(node('div','empty','보존된 대화를 불러오지 못했어요. 잠시 후 다시 열어 주세요.'));}
}
function conversationDetail(kind,id,title){$('detail-title').textContent=title;const body=node('div');replace('detail-body',[body]);$('detail').showModal();conversation(body,kind,id);}

function render(){
  replace('metrics',[metric('실제 문의','requests','건','↗'),metric('상품 제안','offered','건','▦'),metric('결제서 발급','checkout_rows','건','▤'),metric('정산 완료','settled','건','✓')]);
  renderChart();renderCauses();renderFunnel();renderRecovery();renderReferrals();renderFunds();renderQuality();renderRequests();renderDemand();
  const staleInventory=timestamp(state.inventory_until)<Date.now();
  const staleFinance=!state.finance_at || Date.now()/1000-state.finance_at>900;
  const warnings=[...(state.errors.length?[`읽지 못한 소스: ${state.errors.join(', ')}.`]:[]),...(staleInventory?['공개 재고 스냅샷이 만료됐습니다. 현재 재고로 확정하지 마세요.']:[]),...(staleFinance?['마지막 매입 판단이 15분 이상 지났거나 기록이 없습니다. 매입 여력은 현재 값으로 확정할 수 없습니다.']:[])];
  $('error').hidden=!warnings.length;$('error').textContent=warnings.join(' ');
  $('connection').textContent=warnings.length?'일부 데이터 확인 필요':'운영 기록 연결됨';$('connection').classList.toggle('warning',!!warnings.length);
  $('updated').textContent=`${date(state.observed_at)} KST 기준 · 직전 동일 시간과 비교`;
}

async function load(){
  if(fetching)return;fetching=true;$('refresh').disabled=true;$('refresh').setAttribute('aria-busy','true');
  const hours=$('hours').value;
  try{
    const response=await fetch(`/api/r4/tracking?hours=${hours}`,{signal:AbortSignal.timeout(15000),cache:'no-store'});
    if(!response.ok)throw new Error('조회 실패');
    const data=await response.json();
    if(data.schema!=='r4-dashboard.v1')throw new Error('데이터 형식 오류');
    if($('hours').value!==hours)return;
    state=data;lastSuccess=Date.now();render();
  }catch(error){
    $('error').hidden=false;$('error').textContent=`운영 데이터를 불러오지 못했습니다. ${lastSuccess?'화면에는 마지막 성공 시점의 기록이 남아 있습니다.':'잠시 후 새로고침해 주세요.'}`;
    $('connection').textContent='연결 확인 필요';$('connection').classList.add('warning');
  }finally{fetching=false;$('refresh').disabled=false;$('refresh').removeAttribute('aria-busy');if($('hours').value!==hours)load();}
}
$('referral-conversation-filter').addEventListener('change',()=>{if(state)renderReferrals();});
$('hours').addEventListener('change',()=>{shown=15;load();});
$('refresh').addEventListener('click',load);
$('search').addEventListener('input',()=>{shown=15;renderRequests();});
$('cause-filter').addEventListener('change',()=>{shown=15;renderRequests();});
$('show-more').addEventListener('click',()=>{shown+=15;renderRequests();});
$('close-detail').addEventListener('click',()=>$('detail').close());
$('close-bottom').addEventListener('click',()=>$('detail').close());
$('detail').addEventListener('click',e=>{if(e.target===$('detail') && (e.offsetX<0||e.offsetY<0||e.offsetX>$('detail').clientWidth||e.offsetY>$('detail').clientHeight))$('detail').close();});
document.addEventListener('visibilitychange',()=>{if(!document.hidden)load();});
setInterval(()=>{if(!document.hidden)load();},30000);
load();
