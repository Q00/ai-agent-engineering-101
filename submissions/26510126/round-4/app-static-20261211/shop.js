// 가게 is one page with three views (12/11, owner: "간판은 상위 페이지의 요소여야 하는 것 아닌가"). The sign and the
// 재고·손님·장부 switch belong to the page and are drawn once; a switch only swaps the view below them. The three
// addresses stay (/stock.html, /guests.html, /ledger.html are the same page) so links, bookmarks and Back keep working.
// Loaded without defer right after the views, so a direct visit shows the right view before the first paint.
(() => {
  const VIEWS = { stock: ['/stock.html', '재고'], guests: ['/guests.html', '손님'], ledger: ['/ledger.html', '장부'] };
  const of = path => Object.keys(VIEWS).find(k => VIEWS[k][0] === path) || 'stock';
  const seg = document.querySelector('.shop-heading .seg');
  const reduce = matchMedia('(prefers-reduced-motion: reduce)');
  const shopName = () => document.getElementById('nm')?.textContent || 'thisjonghoon';
  function show(v) {
    for (const el of document.querySelectorAll('[data-shop-view]')) el.hidden = el.dataset.shopView !== v;
    for (const a of seg.querySelectorAll('a')) {
      if (a.getAttribute('href') === VIEWS[v][0]) a.setAttribute('aria-current', 'page'); else a.removeAttribute('aria-current');
    }
    const periods = document.querySelector('.shop-heading .periods'); if (periods) periods.hidden = v !== 'ledger';
    document.getElementById('shop-h').textContent = '가게: ' + VIEWS[v][1];
    document.title = `${VIEWS[v][1]} | ${shopName()}`;
    const view = document.querySelector(`[data-shop-view="${v}"]`);
    view.querySelector('[data-view]')?.reportFreshness?.();   // shop-tabs.js (재고, 장부)
    window.Cards?.redraw?.(view);                              // cards.js (the view's charts; also reports for 손님)
  }
  seg.addEventListener('click', e => {
    const a = e.target.closest('a');
    if (!a || e.button || e.metaKey || e.ctrlKey || e.shiftKey || e.altKey) return;   // a new tab or window still opens the address
    e.preventDefault();
    const v = of(a.getAttribute('href'));
    if (location.pathname === VIEWS[v][0]) return;
    const swap = () => { show(v); history.pushState({ v }, '', VIEWS[v][0]); document.getElementById('pane')?.scrollTo({ top: 0 }); };
    if (document.startViewTransition && !reduce.matches) document.startViewTransition(swap); else swap();
  });
  addEventListener('popstate', () => show(of(location.pathname)));
  show(of(location.pathname));
})();
