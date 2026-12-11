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
  // 12/11 (owner, sketch B): each tab carries a small doodle in the mascot's line (2 px ink, round ends, a little wobble).
  // 가게 = the awning over a counter, 채팅 = a speech bubble, 설계 = a pencil on a sheet, 운영 = a switch.
  const G = 'fill="none" stroke="currentColor" stroke-width="1.9" stroke-linecap="round" stroke-linejoin="round"';
  const ICON = {
    shop: `<path ${G} d="M3.4 9.6 L4.6 4.4 Q12 3.6 19.4 4.5 L20.6 9.5"/><path ${G} d="M3.4 9.6 Q5.4 12 7.4 9.7 Q9.6 12.1 11.8 9.6 Q14 12 16.2 9.6 Q18.4 12 20.6 9.5"/><path ${G} d="M9 4.2 L8.2 9.6 M15 4.2 L15.8 9.6"/><path ${G} d="M5.2 11.6 L5.4 19.6 Q12 20.3 18.7 19.5 L18.8 11.6"/><path ${G} d="M10 19.6 L10.1 15 Q12 14.4 13.9 15 L14 19.6"/>`,
    chat: `<path ${G} d="M4.2 6.8 Q4.4 4.2 7.2 4 Q12.2 3.6 16.9 4.1 Q19.8 4.4 19.8 7.2 L19.6 12.6 Q19.4 15.3 16.6 15.4 L11 15.6 L6.8 19.4 L7.4 15.5 Q4.4 15.4 4.3 12.6 Z"/><path ${G} d="M8.4 9.7 h.1 M12 9.6 h.1 M15.6 9.7 h.1"/>`,
    status: `<path ${G} d="M5.4 3.8 Q11 3.4 15.6 3.9 L15.8 9 M5.4 3.8 L5.2 20.2 Q9 20.6 12 20.2"/><path ${G} d="M8.2 8.2 L12.6 8.1 M8.2 11.8 L11 11.7"/><path ${G} d="M13.8 18.8 L13.2 21 L15.4 20.4 L21 14.4 Q21.2 13.4 20.4 12.8 Q19.6 12.4 18.9 13 Z"/><path ${G} d="M17.9 14.1 L19.9 16"/>`,
    dev: `<path ${G} d="M4.6 8.2 Q4.4 5.4 7.6 5.4 L16.6 5.6 Q19.6 5.8 19.5 8.4 Q19.4 11 16.4 11 L7.4 10.9 Q4.8 10.9 4.6 8.2 Z"/><circle ${G} cx="15.9" cy="8.2" r="1.7"/><path ${G} d="M4.6 15.8 Q4.4 13 7.6 13 L16.6 13.2 Q19.6 13.4 19.5 16 Q19.4 18.6 16.4 18.6 L7.4 18.5 Q4.8 18.5 4.6 15.8 Z"/><circle ${G} cx="8.1" cy="15.8" r="1.7"/>`,
  };
  const icon = k => `<svg class="tab-ico" viewBox="0 0 24 24" width="20" height="20" aria-hidden="true" focusable="false">${ICON[k]}</svg>`;
  // the light/dark switch: a doodled sun or moon for what is on screen (theme.js keeps the choice)
  const SUN = `<circle ${G} cx="12" cy="12" r="4.1"/><path ${G} d="M12 2.8 v2.2 M12 19 v2.2 M2.8 12 h2.2 M19 12 h2.2 M5.4 5.5 l1.6 1.5 M17 17 l1.6 1.6 M5.5 18.6 l1.5 -1.6 M17 7 l1.6 -1.6"/>`;
  const MOON = `<path ${G} d="M19.4 14.6 Q17.6 18.6 13 19 Q7.4 19.2 5.4 14.4 Q3.8 9.2 7.6 6 Q9.4 4.6 11.2 4.6 Q8.6 8.2 10.4 12 Q12.6 15.8 19.4 14.6 Z"/><path ${G} d="M16.4 4.6 l.5 1.5 1.5 .5 -1.5 .5 -.5 1.5 -.5 -1.5 -1.5 -.5 1.5 -.5 Z"/>`;
  const current = page === 'stock' || page === 'ledger' || page === 'guests' ? 'shop' : page;

  head.innerHTML = `<div class="ident"><div class="avatar" id="av"><img src="/icon.svg?v=2" alt=""></div>
      <div class="who"><h1 id="nm">thisjonghoon</h1><div class="status" id="st"><span class="dot"></span><span class="st-text" id="stt">읽는 중</span></div></div></div>
    <nav class="tabs" aria-label="화면">${tabs.map(([key, href, label]) => `<a href="${href}"${key === current ? ' aria-current="page"' : ''}>${icon(key)}<span class="tab-t">${label}</span>${key === 'chat' ? ' <span class="badge" id="chatbadge" hidden></span>' : ''}</a>`).join('')}</nav>
    <div class="head-actions"><button type="button" class="themebtn" id="themebtn" role="switch" aria-checked="false" aria-label="어두운 화면"><svg viewBox="0 0 24 24" width="22" height="22" aria-hidden="true" focusable="false"></svg></button><button type="button" class="morebtn" id="morebtn" aria-label="더보기" aria-haspopup="dialog" aria-expanded="false" aria-controls="menu"><svg width="18" height="18" viewBox="0 0 24 24" fill="currentColor" aria-hidden="true"><circle cx="5" cy="12" r="2"/><circle cx="12" cy="12" r="2"/><circle cx="19" cy="12" r="2"/></svg><span class="pip" hidden></span></button></div>`;
  const tb = document.getElementById('themebtn');
  const paint = () => {
    const dark = (window.appTheme ? appTheme.shown() : (matchMedia('(prefers-color-scheme: dark)').matches ? 'dark' : 'light')) === 'dark';
    tb.setAttribute('aria-checked', String(dark));
    tb.title = dark ? '밝은 화면으로' : '어두운 화면으로';
    tb.querySelector('svg').innerHTML = dark ? MOON : SUN;
  };
  if (window.appTheme) tb.addEventListener('click', () => appTheme.flip()); else tb.hidden = true;
  document.addEventListener('themechange', paint);
  paint();
  const hm = new Intl.DateTimeFormat('ko-KR', {timeZone: 'Asia/Seoul', hour: '2-digit', minute: '2-digit', hourCycle: 'h23'});
  window.appHeader = {
    set(state, ts) {
      document.getElementById('st').className = 'status ' + state;
      document.getElementById('stt').textContent = ts ? `${hm.format(ts * 1000)} 기준` : state === 'off' ? '연결 끊김' : '읽는 중';
    },
    name(text) { if (text) document.getElementById('nm').textContent = text; },
  };
})();
