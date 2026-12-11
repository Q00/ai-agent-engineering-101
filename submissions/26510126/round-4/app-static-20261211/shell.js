// The app's frame on every screen (11/27, owner; gen3 12/02): the ⋯ menu, the 채팅 tab's badge, and the tabs folding
// away while the chat's keyboard is up on a phone. Each page carries the same header markup (see app/DESIGN.md).
//   /menu.json   written every 30 s by app_gen3.py (model, watch, usage); missing is fine
//   the badge counts the agent's MeshKit consents waiting in /api/state (gen3 has no ticket board: no directives)
(() => {
  const $ = id => document.getElementById(id);
  const esc = s => String(s ?? '').replace(/[&<>"']/g, c => ({'&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;'}[c]));
  const me = (() => { try { return localStorage.getItem('miniapp-user') || 'jonghoon'; } catch (e) { return 'jonghoon'; } })();
  const get = async path => { try { const r = await fetch(path, {cache: 'no-store'}); return r.ok ? r.json() : null; } catch (e) { return null; } };

  // ⋯ : a bottom sheet on a phone, a small panel under the button on wide screens (ui.css #menu)
  const btn = $('morebtn'), shade = $('menu');
  let menu = null;
  function drawMenu() {
    const rows = (menu && menu.rows) || [];
    $('menu-body').innerHTML = (rows.length
      ? `<div class="kv">${rows.map(r => `<div${r.pct != null ? ' class="use"' : ''}><span>${esc(r.k)}</span><span>${esc(r.v)}${r.sub ? `<small>${esc(r.sub)}</small>` : ''}</span>`
        + (r.pct != null ? `<i class="meter${r.pct >= 90 ? ' hot' : ''}" aria-hidden="true"><b style="width:${Math.min(100, +r.pct)}%"></b></i>` : '') + '</div>').join('')}</div>`
      : '<p class="sub">가게 정보가 아직 쓰이지 않았습니다.</p>')
      + `<button type="button" class="mbtn" id="copylink">앱 주소 복사</button>`
      + (menu && menu.at ? `<p class="note" style="margin:10px 0 0">기준 <span class="num">${esc(menu.at)}</span></p>` : '')
      + `<p class="note credit">미니앱 키트는 <a href="https://github.com/Q00/meshkit" target="_blank" rel="noopener">MeshKit</a>과 <a href="https://github.com/Q00/ouroboros" target="_blank" rel="noopener">Ouroboros</a>에서 영감을 받았습니다</p>`;
    $('copylink').onclick = async e => {
      try { await navigator.clipboard.writeText(location.origin + '/'); e.target.textContent = '복사했습니다'; } catch (err) { e.target.textContent = location.origin; }
    };
  }
  const open = () => { drawMenu(); shade.hidden = false; btn.setAttribute('aria-expanded', 'true'); shade.querySelector('.sheet').focus(); };
  const close = () => { shade.hidden = true; btn.setAttribute('aria-expanded', 'false'); btn.focus({preventScroll: true}); };
  if (btn && shade) {
    btn.onclick = () => (shade.hidden ? open() : close());
    shade.addEventListener('click', e => { if (e.target === shade) close(); });
    document.addEventListener('keydown', e => { if (e.key === 'Escape' && !shade.hidden) close(); });
  }
  async function refreshMenu() {
    menu = await get('/menu.json');
    const pip = btn && btn.querySelector('.pip');
    if (pip) pip.hidden = !(menu && menu.warn);
    if (shade && !shade.hidden) drawMenu();
  }

  // the 채팅 tab's badge: consents that wait for the owner (an ally's view-only code sees none: it cannot answer)
  let consents = 0;
  window.appShell = {me};
  const ally = () => { try { return sessionStorage.getItem('view-only') === '1'; } catch (e) { return false; } };
  function badge() {
    const el = $('chatbadge');
    if (!el) return;
    const waiting = ally() ? 0 : consents;
    el.hidden = !waiting;
    el.textContent = waiting;
    el.setAttribute('aria-label', `기다리는 허락 ${waiting}건`);
  }
  window.appShell.updateBadge = badge;
  async function refreshConsents() {
    if (window.miniapp) return;                  // the chat page hears them through miniapp.onState below
    const st = await get('/api/state');
    if (st) consents = (st.calls || []).filter(c => c.kind === 'consent').length;
    badge();
  }
  if (window.miniapp) window.miniapp.onState(st => { consents = (st.consents || []).length; badge(); });

  // An ally's view-only code (kit Gate, 12/02) lets GET through and answers every POST with 403 "view-only guest code".
  // The cookie is httponly, so the page asks once: an answer to a consent id that does not exist changes nothing for
  // the owner ({"ok": false} or "only the app's page") and tells the view-only code apart. Kept for the session.
  function markViewOnly() {
    document.body.classList.add('view-only');
    badge();
    document.dispatchEvent(new CustomEvent('viewonly'));
  }
  window.appShell.viewOnly = () => ally();
  if (ally()) markViewOnly();
  else fetch('/api/answer', {method: 'POST', headers: {'content-type': 'application/json'}, body: '{"id": "view-check"}'})
    .then(r => r.status === 403 ? r.json() : null)
    .then(j => { if (j && j.error === 'view-only guest code') { try { sessionStorage.setItem('view-only', '1'); } catch (e) {} markViewOnly(); } })
    .catch(() => {});

  // the chat's keyboard: fold the tabs while the message box has focus on a phone (ui.css body.typing)
  const field = $('t');
  if (field && matchMedia('(pointer: coarse)').matches) {
    field.addEventListener('focus', () => document.body.classList.add('typing'));
    field.addEventListener('blur', () => document.body.classList.remove('typing'));
  }

  refreshMenu(); refreshConsents();
  setInterval(refreshMenu, 30000);
  setInterval(refreshConsents, 10000);
})();
