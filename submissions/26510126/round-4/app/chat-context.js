(() => {
  // Claude's questions and the agent's own messages (11/30, owner): no longer toggles over the chat but a sheet behind
  // the header's clock button, one list at a time
  const button = document.getElementById('ctxbtn'), shade = document.getElementById('ctxsheet');
  const open = () => {
    const header = document.querySelector('header.app-head');
    shade.style.setProperty('--sheet-top', Math.round((header ? header.getBoundingClientRect().bottom : 88) + 8) + 'px');
    shade.hidden = false; button.setAttribute('aria-expanded', 'true'); shade.querySelector('.sheet').focus(); };
  const close = () => { shade.hidden = true; button.setAttribute('aria-expanded', 'false'); button.focus({preventScroll: true}); };
  button.addEventListener('click', () => (shade.hidden ? open() : close()));
  shade.addEventListener('click', e => { if (e.target === shade) close(); });
  document.addEventListener('keydown', e => { if (e.key === 'Escape' && !shade.hidden) close(); });
  for (const tab of shade.querySelectorAll('[role=tab]')) tab.addEventListener('click', () => {
    for (const other of shade.querySelectorAll('[role=tab]')) {
      other.setAttribute('aria-selected', String(other === tab));
      document.getElementById(other.getAttribute('aria-controls')).hidden = other !== tab;
    }
  });
  const time = new Intl.DateTimeFormat('ko-KR', {timeZone:'Asia/Seoul', month:'numeric', day:'numeric', hour:'2-digit', minute:'2-digit', hourCycle:'h23'});
  const why = {early:'조언팀', alert:'경보', offhours:'부재'};
  let at;
  function display(id, rows, question) {
    const target = document.getElementById(id);
    target.replaceChildren();
    if (!rows.length) {
      const empty = document.createElement('p');
      empty.className = 'sub';
      empty.textContent = '기록이 없습니다.';
      target.append(empty);
    }
    for (const row of rows) {
      const entry = document.createElement('article');
      const stamp = document.createElement('time');
      stamp.className = 'time';
      stamp.textContent = row.ts ? time.format(row.ts * 1000) : '';
      if (question && row.why) stamp.append(' / ', why[row.why] || row.why);
      const text = document.createElement('p');
      text.textContent = row.text;
      entry.append(stamp, text);
      if (question && row.reply) {
        const reply = document.createElement('p');
        reply.className = 'sub';
        reply.textContent = '답변 ' + row.reply;
        entry.append(reply);
      }
      target.append(entry);
    }
  }
  async function refresh() {
    try {
      const response = await fetch('/status.json', {cache:'no-store'});
      if (!response.ok) return;
      const data = await response.json();
      if (data.at === at) return;
      at = data.at;
      display('chat-nudges', data.nudges || [], true);
      display('chat-said', data.said || [], false);
    } catch {
      // Chat keeps working if its optional context is unavailable.
    }
  }
  refresh();
  setInterval(refresh, 30000);
})();
