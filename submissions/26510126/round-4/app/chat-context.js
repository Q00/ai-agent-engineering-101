(() => {
  const context = document.getElementById('chat-context');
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
      const scroller = document.getElementById('scroll');
      const atEnd = scroller.scrollHeight - scroller.clientHeight - scroller.scrollTop < 80;
      context.hidden = false;
      if (atEnd) scroller.scrollTop = scroller.scrollHeight;
    } catch {
      // Chat keeps working if its optional context is unavailable.
    }
  }
  refresh();
  setInterval(refresh, 30000);
})();
