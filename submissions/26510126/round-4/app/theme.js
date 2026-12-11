// Light or dark (12/11, owner: "라이트 다크 전환 스위치"). Loaded in <head> right after the theme-color metas, before the
// style sheets paint, so a saved choice never flashes the other theme. Without a choice the screen follows the system.
// The switch in the header (header.js) flips what is on screen; flipping back to what the system shows forgets the choice,
// so the app follows the system again without a third state.
(() => {
  const KEY = 'gg-theme', root = document.documentElement, sys = matchMedia('(prefers-color-scheme: dark)');
  const BG = { light: '#ffffff', dark: '#121212' };   // sketch.css --bg
  let mem = null;   // when storage is blocked (private mode) the choice lives for this page only
  const saved = () => { try { const t = localStorage.getItem(KEY); return t === 'light' || t === 'dark' ? t : null; } catch { return mem; } };
  const shown = () => saved() || (sys.matches ? 'dark' : 'light');
  function apply() {
    const t = saved();
    if (t) root.dataset.theme = t; else delete root.dataset.theme;
    for (const m of document.querySelectorAll('meta[name="theme-color"]')) {
      if (!m.dataset.orig) m.dataset.orig = m.content;
      m.content = t ? BG[t] : m.dataset.orig;
    }
    document.dispatchEvent(new CustomEvent('themechange', { detail: shown() }));
  }
  window.appTheme = {
    shown,
    flip() {
      const next = shown() === 'dark' ? 'light' : 'dark';
      const keep = next === (sys.matches ? 'dark' : 'light') ? null : next;
      try { if (keep) localStorage.setItem(KEY, keep); else localStorage.removeItem(KEY); } catch { mem = keep; }
      if (!matchMedia('(prefers-reduced-motion: reduce)').matches) {   // cross-fade the flip (sketch.css html.theme-flip)
        root.classList.add('theme-flip'); clearTimeout(this.t); this.t = setTimeout(() => root.classList.remove('theme-flip'), 450);
      }
      apply();
      return next;
    },
  };
  // the hand-drawn intro (strokes drawing in, the awning unrolling, the highlighter swipe) plays once per visit; moving
  // between tabs is a new page each time, and replaying it there read as the whole screen redrawing (owner, 12/11)
  try { if (sessionStorage.getItem('gg-intro')) root.classList.add('no-intro'); else sessionStorage.setItem('gg-intro', '1'); } catch { /* keep the intro */ }
  // no zoom at all (12/11, owner: "단순 웹페이지가 아니고 앱인데, 앱이 핀치줌을 지원하는 건 이상하잖나"). The viewport says
  // user-scalable=no and sketch.css sets touch-action pan-x pan-y; iOS Safari ignores both, so its gesture events and
  // two-finger moves are cancelled here. One-finger scrolling is untouched.
  for (const t of ['gesturestart', 'gesturechange', 'gestureend']) document.addEventListener(t, e => e.preventDefault(), { passive: false });
  document.addEventListener('touchmove', e => { if (e.touches.length > 1) e.preventDefault(); }, { passive: false });
  sys.addEventListener('change', apply);
  addEventListener('storage', e => { if (e.key === KEY) apply(); });   // another tab of the app flipped it
  apply();
})();
