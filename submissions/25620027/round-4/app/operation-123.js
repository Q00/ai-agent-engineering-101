'use strict';

const missing = '기록 없음';
const number = new Intl.NumberFormat('ko-KR', {maximumFractionDigits: 3});
const time = new Intl.DateTimeFormat('ko-KR', {
  timeZone: 'Asia/Seoul', month: 'numeric', day: 'numeric', hour: '2-digit', minute: '2-digit'
});

function element(tag, value) {
  const node = document.createElement(tag);
  node.textContent = value;
  return node;
}

function timestamp(value) {
  return Number.isFinite(value) ? time.format(value * 1000) : missing;
}

function rows(id, pairs) {
  const list = document.getElementById(id);
  list.replaceChildren(...pairs.flatMap(([key, value]) => [element('dt', key), element('dd', value)]));
}

function items(id, records, render) {
  const list = document.getElementById(id);
  list.replaceChildren(...(records.length ? records.map(render) : [element('li', missing)]));
}

function metric(value, unit) {
  return Number.isFinite(value) ? number.format(value) + unit : missing;
}

function render(snapshot) {
  const today = snapshot.today || {};
  const human = snapshot.intervention || {};
  rows('today', [
    ['판매', metric(today.sales, '건')],
    ['매출', metric(today.revenue, ' tOKRW')],
    ['요청 품목과 일치한 정산', metric(today.requestedSettled, '건')],
    ['오늘 지갑 변화', metric(today.walletDelta, ' tOKRW')],
    ['현재 순위', metric(today.rank, '위')]
  ]);
  document.getElementById('ledger-time').textContent = Number.isFinite(today.asOf) ? '판매 원장 ' + timestamp(today.asOf) + ' KST까지' : '';
  rows('intervention', [
    ['마지막 직접 수정', timestamp(human.lastManual)],
    ['직접 수정 후 경과', metric(human.elapsedMinutes, '분')],
    ['가게 첫 자동 수정', timestamp(human.firstAuto)]
  ]);
  items('flags', snapshot.flags || [], record => {
    const row = element('li', '');
    const on = element('strong', record.on ? '켜짐' : '꺼짐');
    if (record.on) on.className = 'on';
    row.append(element('span', record.label + ' · '), on, element('br', ''),
      element('small', [timestamp(record.at), record.by || missing, record.reason || missing].join(' · ')));
    return row;
  });
  items('decisions', snapshot.decisions || [], record => {
    const row = element('li', '');
    row.append(element('strong', record.label + ' · ' + record.change), element('br', ''),
      element('small', [timestamp(record.at), record.reason || missing,
        '2시간 뒤 ' + (record.outcome || missing)].join(' · ')));
    return row;
  });
  document.getElementById('freshness').textContent =
    Number.isFinite(snapshot.at) ? '집계 ' + timestamp(snapshot.at) + ' KST' : missing;
}

render({});
fetch('/panel-123-data/snapshot.json', {cache: 'no-store', credentials: 'same-origin'})
  .then(response => response.ok ? response.json() : {})
  .then(render)
  .catch(() => render({}));
