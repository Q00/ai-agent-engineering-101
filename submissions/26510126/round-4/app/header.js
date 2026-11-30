// One header for every page (11/30, owner). A page carries only <header class="wide app-head" data-page="..."></header>
// followed by this script; it fills in the shop's name and status line, the five tabs (the current one marked), the chat
// page's own button and ⋯. Pages report their state through appHeader.set(state, ts): the line always reads "HH:MM 기준".
//   state: 'on' (fresh data) · 'busy' (the agent is answering) · 'off' (stale or disconnected)
(() => {
  const head = document.querySelector('header.app-head');
  const page = head.dataset.page;
  const tabs = [['status', '/status.html', '현황'], ['ticket', '/board.html', '티켓'], ['chat', '/', '채팅'],
                ['stock', '/stock.html', '재고'], ['ledger', '/ledger.html', '장부']];
  const ctx = page === 'chat'
    ? `<button type="button" class="morebtn" id="ctxbtn" aria-label="지시와 보낸 메시지" title="지시와 보낸 메시지" aria-haspopup="dialog" aria-expanded="false" aria-controls="ctxsheet"><svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M3 12a9 9 0 1 0 3-6.7L3 8"/><path d="M3 3v5h5"/><path d="M12 7v5l3 2"/></svg></button>`
    : '';
  head.innerHTML = `<div class="ident"><div class="avatar" id="av"><img src="/icon.svg?v=2" alt=""></div>
      <div class="who"><h1 id="nm">thisjonghoon</h1><div class="status" id="st"><span class="dot"></span><span class="st-text" id="stt">읽는 중</span></div></div></div>
    <nav class="tabs" aria-label="화면">${tabs.map(([key, href, label]) => `<a href="${href}"${key === page ? ' aria-current="page"' : ''}>${label}${key === 'ticket' ? ' <span class="badge" id="boardbadge" hidden></span>' : ''}</a>`).join('')}</nav>
    <div class="head-actions">${ctx}<button type="button" class="morebtn" id="morebtn" aria-label="더보기" aria-haspopup="dialog" aria-expanded="false" aria-controls="menu"><svg width="18" height="18" viewBox="0 0 24 24" fill="currentColor" aria-hidden="true"><circle cx="5" cy="12" r="2"/><circle cx="12" cy="12" r="2"/><circle cx="19" cy="12" r="2"/></svg><span class="pip" hidden></span></button></div>`;
  const hm = new Intl.DateTimeFormat('ko-KR', {timeZone: 'Asia/Seoul', hour: '2-digit', minute: '2-digit', hourCycle: 'h23'});
  window.appHeader = {
    set(state, ts) {
      document.getElementById('st').className = 'status ' + state;
      document.getElementById('stt').textContent = ts ? `${hm.format(ts * 1000)} 기준` : state === 'off' ? '연결 끊김' : '읽는 중';
    },
    name(text) { if (text) document.getElementById('nm').textContent = text; },
  };
})();
