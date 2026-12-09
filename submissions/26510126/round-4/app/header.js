// One header for every page (11/30, owner; gen3 12/02: three tabs). A page carries only <header class="wide app-head" data-page="..."></header>
// followed by this script; it fills in the shop's name and status line, the three tabs (the current one marked) and ⋯. Pages report their state through appHeader.set(state, ts): the line always reads "HH:MM 기준".
//   state: 'on' (fresh data) · 'busy' (the agent is answering) · 'off' (stale or disconnected)
(() => {
  const head = document.querySelector('header.app-head');
  const page = head.dataset.page;
  // gen3 (12/02, owner): three tabs. 가게 holds 재고 and 장부 as two views; the old addresses stay.
  // 12/03 (owner): 가게 comes first, and 현황 became 설계 (가게 already shows how things stand; this tab shows how the shop is built).
  // 12/09 (owner, 12/02 "개발용 탭이 하나 더"; named 운영 the same day, after the design review): 운영 holds the switches with the owner login, restart, reset, A/B
  const tabs = [['shop', '/stock.html', '가게'], ['chat', '/?tab=chat', '채팅'], ['status', '/status.html', '설계'], ['dev', '/dev.html', '운영']];
  const current = page === 'stock' || page === 'ledger' || page === 'guests' ? 'shop' : page;

  head.innerHTML = `<div class="ident"><div class="avatar" id="av"><img src="/icon.svg?v=2" alt=""></div>
      <div class="who"><h1 id="nm">thisjonghoon</h1><div class="status" id="st"><span class="dot"></span><span class="st-text" id="stt">읽는 중</span></div></div></div>
    <nav class="tabs" aria-label="화면">${tabs.map(([key, href, label]) => `<a href="${href}"${key === current ? ' aria-current="page"' : ''}>${label}${key === 'chat' ? ' <span class="badge" id="chatbadge" hidden></span>' : ''}</a>`).join('')}</nav>
    <div class="head-actions"><button type="button" class="morebtn" id="morebtn" aria-label="더보기" aria-haspopup="dialog" aria-expanded="false" aria-controls="menu"><svg width="18" height="18" viewBox="0 0 24 24" fill="currentColor" aria-hidden="true"><circle cx="5" cy="12" r="2"/><circle cx="12" cy="12" r="2"/><circle cx="19" cy="12" r="2"/></svg><span class="pip" hidden></span></button></div>`;
  const hm = new Intl.DateTimeFormat('ko-KR', {timeZone: 'Asia/Seoul', hour: '2-digit', minute: '2-digit', hourCycle: 'h23'});
  window.appHeader = {
    set(state, ts) {
      document.getElementById('st').className = 'status ' + state;
      document.getElementById('stt').textContent = ts ? `${hm.format(ts * 1000)} 기준` : state === 'off' ? '연결 끊김' : '읽는 중';
    },
    name(text) { if (text) document.getElementById('nm').textContent = text; },
  };
})();
