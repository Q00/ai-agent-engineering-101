(() => {
  // Claude's questions and the agent's own messages (11/30, owner): no longer toggles over the chat but a sheet behind
  // the header's clock button, one list at a time
  // a native modal <dialog> (review 11/30): the page behind is inert, Esc closes, focus returns to the button; ✕ closes too
  const button = document.getElementById('ctxbtn'), sheet = document.getElementById('ctxsheet');
  const open = () => {
    const header = document.querySelector('header.app-head');
    sheet.style.setProperty('--sheet-top', Math.round((header ? header.getBoundingClientRect().bottom : 88) + 8) + 'px');
    sheet.showModal(); button.setAttribute('aria-expanded', 'true');
  };
  button.addEventListener('click', () => (sheet.open ? sheet.close() : open()));
  document.getElementById('ctxclose').addEventListener('click', () => sheet.close());
  sheet.addEventListener('click', e => { if (e.target === sheet) sheet.close(); });      // the backdrop
  sheet.addEventListener('close', () => { button.setAttribute('aria-expanded', 'false'); button.focus({preventScroll: true}); });
  for (const chip of sheet.querySelectorAll('[data-ctx]')) chip.addEventListener('click', () => {
    for (const other of sheet.querySelectorAll('[data-ctx]')) {
      other.setAttribute('aria-pressed', String(other === chip));
      document.getElementById(other.dataset.ctx).hidden = other !== chip;
    }
  });
  // the app's one time format (review 11/30): today "17:24", other days "11/29 17:24"
  const hm = new Intl.DateTimeFormat('ko-KR', {timeZone:'Asia/Seoul', hour:'2-digit', minute:'2-digit', hourCycle:'h23'});
  const md = new Intl.DateTimeFormat('en-US', {timeZone:'Asia/Seoul', month:'numeric', day:'numeric'});
  const time = {format: ms => (md.format(ms) === md.format(Date.now()) ? '' : md.format(ms) + ' ') + hm.format(ms)};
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
