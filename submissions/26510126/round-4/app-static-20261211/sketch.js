// 골목 가게 sketch v2 (12/01). Draws the hand-made parts on top of ui.css + sketch.css:
//  - a rough.js frame behind every .panel, .bcard and .sk-frame (seeded by the element's title, so a 30 s redraw of the
//    same panel draws the same lines instead of jiggling); data-sk-fill="--pa-amber" adds a hachure fill;
//  - the wallet chart's wash becomes hachure and its line a pencil line;
//  - the shopkeeper mascot into every .mascot[data-mood] (happy · wait · worry · empty) and the header avatar.
// Strokes draw themselves in once on first load; never under prefers-reduced-motion. Needs /vendor/rough.js first.
(() => {
  const R = window.rough;
  const reduce = matchMedia('(prefers-reduced-motion: reduce)').matches;
  const NS = 'http://www.w3.org/2000/svg';
  const v = n => getComputedStyle(document.documentElement).getPropertyValue(n).trim();
  const hash = s => { let h = 2166136261; for (const c of s) h = Math.imul(h ^ c.codePointAt(0), 16777619); return ((h >>> 0) % 2147483646) + 1; };
  let firstPass = !document.documentElement.classList.contains('no-intro');   // theme.js: the intro plays once per visit
  const t0 = performance.now();

  // ---- mascot: a round shopkeeper wearing the shop's awning as a cap -------------------------------------------
  const FACE = {
    happy: `<g class="m-eyes"><ellipse cx="25.5" cy="36" rx="2.1" ry="2.5" fill="currentColor"/><ellipse cx="38.5" cy="36" rx="2.1" ry="2.5" fill="currentColor"/></g>
      <path d="M28.6 42.4 Q32 46 35.6 42.2" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round"/>`,
    wait: `<path d="M22.6 36.4 Q25.5 38.6 28.4 36.3 M35.6 36.3 Q38.5 38.6 41.4 36.4" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round"/>
      <path d="M30 43.2 Q32 44.4 34 43.1" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round"/>
      <g class="m-z" fill="none" stroke="currentColor" stroke-width="1.6" stroke-linecap="round" stroke-linejoin="round"><path d="M50 14 h5 l-5 5.4 h5.4"/><path d="M57.6 6.4 h3.4 l-3.4 3.8 h3.6"/></g>`,
    worry: `<path d="M22.4 31.2 L28 33 M41.6 31.2 L36 33" stroke="currentColor" stroke-width="1.8" stroke-linecap="round"/>
      <g class="m-eyes"><ellipse cx="25.5" cy="37" rx="2" ry="2.4" fill="currentColor"/><ellipse cx="38.5" cy="37" rx="2" ry="2.4" fill="currentColor"/></g>
      <path d="M27.8 45 Q29.9 43 32 45 Q34.1 47 36.2 45" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round"/>
      <path class="m-drop" d="M51.4 24.6 Q54.6 29.8 52.2 31.6 Q49.4 33 48.6 30.2 Q48.4 28 51.4 24.6Z" stroke="currentColor" stroke-width="1.4" stroke-linejoin="round"/>`,
    empty: `<g class="m-eyes"><ellipse cx="25.5" cy="38" rx="2" ry="2.3" fill="currentColor"/><ellipse cx="38.5" cy="38" rx="2" ry="2.3" fill="currentColor"/></g>
      <path d="M29.4 44 Q32 45.4 34.6 44" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round"/>`,
  };
  const BASKET = `<path class="m-basket" d="M19 50.5 L45 50.5 L42.4 60.6 Q32 62.4 21.6 60.6Z" stroke="currentColor" stroke-width="1.9" stroke-linejoin="round"/>
    <path d="M22.4 50.6 Q32 40.4 41.6 50.6" fill="none" stroke="currentColor" stroke-width="1.9" stroke-linecap="round"/>
    <path d="M25 54.6 L39.4 54.6 M27.4 51 L28.4 60.8 M32 51 L32 61.4 M36.6 51 L35.6 60.8" stroke="currentColor" stroke-width="1.1" opacity=".55"/>`;
  function mascotSVG(mood) {
    const face = FACE[mood] || FACE.happy;
    return `<svg viewBox="0 0 64 64" aria-hidden="true" focusable="false">
      <path class="m-arm" d="M15.4 44.6 Q9.6 46.6 8.8 51.8 M48.6 44.6 Q54.4 46.4 55.4 51.4" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round"/>
      <path class="m-body" d="M14.4 39.6 C13.2 27.6 20.4 18.4 32.2 18.2 C44.4 18 51.4 27.4 50 40.2 C49 51.4 42.4 58.4 31.8 58.2 C21.2 58 15.4 51.4 14.4 39.6Z" stroke="currentColor" stroke-width="2.1" stroke-linejoin="round"/>
      <path class="m-apron" d="M22.6 47.2 Q32 49.6 41.6 47 L40.4 56.2 Q32 58.8 23.8 56.4Z" stroke="currentColor" stroke-width="1.6" stroke-linejoin="round"/>
      <ellipse class="m-cheek" cx="21.4" cy="41.6" rx="3.3" ry="2.1"/><ellipse class="m-cheek" cx="42.6" cy="41.6" rx="3.3" ry="2.1"/>
      ${face}
      <path class="m-cap" d="M13.8 25.4 C14.4 14.4 22.4 8.2 32.2 8.2 C42 8.2 49.8 14.4 50.4 25.2 Z" stroke="currentColor" stroke-width="2.1" stroke-linejoin="round"/>
      <path class="m-stripe" d="M24.8 10.6 Q22.4 17.6 22.6 25.2 M32.2 8.4 L32.2 25.2 M39.6 10.6 Q42 17.6 41.8 25.2" fill="none" stroke-width="2.6"/>
      <path class="m-cap" d="M13.6 25.2 Q16.8 30.2 20.4 25.4 Q23.8 30.4 27.2 25.4 Q30.6 30.4 34 25.4 Q37.4 30.4 40.8 25.4 Q44.2 30.2 47.4 25.4 Q49.6 29 50.8 25.2" stroke="currentColor" stroke-width="2" stroke-linejoin="round" stroke-linecap="round"/>
      ${mood === 'empty' ? BASKET : ''}
    </svg>`;
  }
  function mascots(root) {
    for (const m of root.querySelectorAll('.mascot[data-mood]:not([data-drawn])')) {
      m.innerHTML = mascotSVG(m.dataset.mood); m.dataset.drawn = m.dataset.mood;
    }
    for (const m of root.querySelectorAll('.mascot[data-drawn]')) if (m.dataset.drawn !== m.dataset.mood) { m.innerHTML = mascotSVG(m.dataset.mood); m.dataset.drawn = m.dataset.mood; }
    for (const h of root.querySelectorAll('.g-al h2:not(:has(.mascot))')) {
      const s = document.createElement('span'); s.className = 'mascot'; s.dataset.mood = 'worry'; s.setAttribute('aria-hidden', 'true'); h.prepend(s); mascots(h);
    }
    for (const av of root.querySelectorAll('.avatar:not(:has(.mascot))')) {   // the header's and the chat's empty state
      const s = document.createElement('span'); s.className = 'mascot'; s.dataset.mood = 'happy'; av.append(s); mascots(av);
    }
  }
  window.sketchMascot = mascotSVG;
  // the header's shopkeeper shows the connection: fresh = happy, answering = wait, stale or cut = worry
  const st = document.getElementById('st');
  if (st) new MutationObserver(() => {
    const m = document.querySelector('#av .mascot'); if (!m) return;
    const mood = st.classList.contains('off') || document.body.classList.contains('stale') ? 'worry' : st.classList.contains('busy') ? 'wait' : 'happy';
    if (m.dataset.mood !== mood) { m.dataset.mood = mood; mascots(m.parentNode); }
  }).observe(st, { attributes: true, attributeFilter: ['class'] });

  if (!R) { mascots(document); return; }

  // ---- frames -------------------------------------------------------------------------------------------------
  const drawn = new WeakMap();
  const rr = (w, h, r) => `M${r},0 H${w - r} Q${w},0 ${w},${r} V${h - r} Q${w},${h} ${w - r},${h} H${r} Q0,${h} 0,${h - r} V${r} Q0,0 ${r},0 Z`;
  function seedOf(el) {
    return hash(el.dataset.sk || el.id || ((el.querySelector('h2,h3,.label,.bh b,dt')?.textContent || '') + el.className));
  }
  function drawIn(svg) {
    if (reduce || !firstPass || performance.now() - t0 > 2500) return;
    let i = 0;
    for (const p of svg.querySelectorAll('path')) {
      if (p.getAttribute('fill') && p.getAttribute('fill') !== 'none' && !p.getAttribute('stroke')) continue;
      const L = Math.ceil(p.getTotalLength());
      p.style.strokeDasharray = L; p.style.strokeDashoffset = L;
      p.getBoundingClientRect();
      p.style.transition = `stroke-dashoffset ${380 + Math.min(L, 900) * .35}ms cubic-bezier(.22,1,.36,1) ${i++ * 60}ms`;
      p.style.strokeDashoffset = 0;
    }
  }
  function frame(el) {
    const w = el.offsetWidth, h = el.offsetHeight;
    if (!w || !h) return;
    const ink = v('--ink'), key = `${w}x${h}|${ink}|${el.dataset.skFill || ''}`;
    if (drawn.get(el) === key && el.querySelector(':scope>svg.sk')) return;
    drawn.set(el, key);
    let svg = el.querySelector(':scope>svg.sk');
    if (!svg) { svg = document.createElementNS(NS, 'svg'); svg.setAttribute('class', 'sk'); svg.setAttribute('aria-hidden', 'true'); el.prepend(svg); }
    svg.setAttribute('width', w + 10); svg.setAttribute('height', h + 10); svg.setAttribute('viewBox', `-5 -5 ${w + 10} ${h + 10}`);
    svg.replaceChildren();
    const hero = el.classList.contains('accent') || el.classList.contains('mine');
    const o = { seed: seedOf(el), roughness: hero ? 1.25 : 0.9, bowing: 0.9, stroke: ink, strokeWidth: hero ? 2.1 : 1.6,
      disableMultiStroke: !hero, fill: v('--surface'), fillStyle: 'solid', preserveVertices: false };
    const r = Math.min(16, h / 4, w / 4);
    const g = R.svg(svg).path(rr(w - 2, h - 2, r), o);
    g.setAttribute('transform', 'translate(1 1)');
    svg.append(g);
    if (el.dataset.skFill) {                      // hachure over the paper, under the words (the svg sits at z -1)
      const band = +el.dataset.skBand || 0;     // a band keeps the hachure off the words (KWCAG 1.4.3)
      const f = R.svg(svg).path(band ? rr(band, h - 14, Math.min(r, 10)) : rr(w - 14, h - 14, r), { seed: o.seed + 7, roughness: 1, stroke: 'none', fill: v(el.dataset.skFill),
        fillStyle: 'hachure', hachureGap: 7, fillWeight: 1.3, hachureAngle: -41 });
      f.setAttribute('transform', 'translate(7 7)'); svg.append(f);
    }
    el.classList.add('sk-on');
    drawIn(svg);
  }

  // ---- the sign's awning (12/11, sketch B): the logo's striped awning over the 가게 sign. Orange stripes are hachure,
  // paper stripes are solid, each ends in a scallop; a heavier rail on top. Seeded, so the 30 s re-render draws the same.
  function awning(el) {
    const w = el.offsetWidth, h = el.offsetHeight; if (!w || !h) return;
    const key = `${w}x${h}|${v('--ink')}|${v('--primary')}`;
    if (drawn.get(el) === key && el.querySelector(':scope>svg')) return;
    drawn.set(el, key);
    const svg = document.createElementNS(NS, 'svg'); svg.setAttribute('aria-hidden', 'true');
    svg.setAttribute('width', w); svg.setAttribute('height', h); svg.setAttribute('viewBox', `0 0 ${w} ${h}`);
    const rc = R.svg(svg), ink = v('--ink'), n = Math.max(6, Math.round(w / 30) | 1), sw = (w - 4) / n;
    const top = 3, band = h - 13, dip = 9;
    for (let i = 0; i < n; i++) {
      const x0 = 2 + i * sw, x1 = x0 + sw;
      const d = `M${x0},${top} L${x1},${top} L${x1},${band} Q${x0 + sw / 2},${band + dip * 2} ${x0},${band} Z`;
      const orange = i % 2 === 0;
      svg.append(rc.path(d, { seed: 31 + i, roughness: .85, bowing: .6, stroke: ink, strokeWidth: 1.5, disableMultiStroke: true,
        fill: orange ? v('--primary') : v('--surface'), fillStyle: orange ? 'hachure' : 'solid', hachureGap: 3.1, fillWeight: 1.6, hachureAngle: -41 }));
    }
    svg.append(rc.line(-3, top, w + 3, top + .6, { seed: 29, roughness: .7, stroke: ink, strokeWidth: 2.6 }));
    el.querySelector(':scope>svg')?.remove();
    el.append(svg); el.classList.add('sk-on');
    // one left-to-right unroll for the whole awning (per-stroke draw-in would take seconds over ~40 stripes)
    if (!reduce && firstPass && performance.now() - t0 < 2500) svg.classList.add('sk-in');
  }

  // ---- the wallet chart: hachure wash, pencil line -----------------------------------------------------------------
  function chart(box) {
    const spark = box.querySelector('svg.spark'); if (!spark) return;
    const w = box.offsetWidth, h = spark.getBoundingClientRect().height; if (!w || !h) return;
    const key = `${w}x${h}|${v('--chart')}`;
    if (drawn.get(box) === key) return;
    drawn.set(box, key);
    const [vw, vh] = spark.getAttribute('viewBox').split(' ').slice(2).map(Number);
    const sx = w / vw, sy = h / vh;
    const pts = (spark.querySelector('polyline')?.getAttribute('points') || '').trim().split(/\s+/).map(p => p.split(',').map(Number)).map(([x, y]) => [x * sx, y * sy]);
    if (pts.length < 2) return;
    // keep the shape honest: thin to at most ~60 vertices so the pencil does not scribble, never move a point
    const step = Math.max(1, Math.ceil(pts.length / 60));
    const line = pts.filter((_, i) => i % step === 0 || i === pts.length - 1);
    let svg = box.querySelector(':scope>svg.sk-chart');
    if (!svg) { svg = document.createElementNS(NS, 'svg'); svg.setAttribute('class', 'sk-chart'); svg.setAttribute('aria-hidden', 'true'); spark.after(svg); }
    svg.setAttribute('width', w); svg.setAttribute('height', h); svg.setAttribute('viewBox', `0 0 ${w} ${h}`);
    svg.replaceChildren();
    const rc = R.svg(svg), seed = 11, c = v('--chart');
    svg.append(rc.polygon([[0, h], ...line, [w, h]], { seed, stroke: 'none', fill: c, fillStyle: 'hachure', hachureGap: 5, fillWeight: 1, hachureAngle: 60, roughness: .8 }));
    svg.append(rc.linearPath(line, { seed, stroke: c, strokeWidth: 2.2, roughness: .45, bowing: .4 }));
    box.classList.add('sk-on');
    drawIn(svg);
  }

  // ---- scheduling: first draw, resizes, re-renders (30 s JSON refresh), theme changes --------------------------
  const SEL = '.panel, .bcard, .sk-frame';
  const ro = new ResizeObserver(es => { for (const e of es) (e.target.matches('.chartbox') ? chart : e.target.matches('.sk-awning') ? awning : frame)(e.target); });
  const watched = new WeakSet();
  function scan(root = document) {
    mascots(root);
    for (const el of root.querySelectorAll(SEL)) { frame(el); if (!watched.has(el)) { watched.add(el); ro.observe(el); } }
    for (const m of root.querySelectorAll('.say .mascot[data-mood=worry]')) {
      if (m.querySelector(':scope>svg.sk-blob')) continue;
      const w = m.offsetWidth + 20; if (w < 21) continue;
      const svg = document.createElementNS(NS, 'svg'); svg.setAttribute('class', 'sk-blob'); svg.setAttribute('aria-hidden', 'true');
      svg.setAttribute('width', w); svg.setAttribute('height', w); svg.setAttribute('viewBox', `0 0 ${w} ${w}`);
      svg.append(R.svg(svg).ellipse(w / 2, w / 2, w - 6, w - 10, { seed: 23, stroke: 'none', fill: v('--pa-red'), fillStyle: 'hachure', hachureGap: 5, fillWeight: 1.4, hachureAngle: -41, roughness: 1.4 }));
      m.prepend(svg);
    }
    for (const b of root.querySelectorAll('.chartbox')) { chart(b); if (!watched.has(b)) { watched.add(b); ro.observe(b); } }
    for (const a of root.querySelectorAll('.sk-awning')) { awning(a); if (!watched.has(a)) { watched.add(a); ro.observe(a); } }
  }
  let queued = false;
  new MutationObserver(ms => {
    if (queued || ms.every(m => [...m.addedNodes].every(n => n.nodeType !== 1 || n.matches?.('svg.sk, svg.sk-chart, svg.sk-blob, .sk-awning>svg') || n.closest?.('svg')))) return;
    queued = true; requestAnimationFrame(() => { queued = false; scan(); });
  }).observe(document.body, { childList: true, subtree: true });
  const redraw = () => { document.querySelectorAll('svg.sk, svg.sk-chart, svg.sk-blob, .sk-awning>svg').forEach(s => s.remove()); scan(); };
  matchMedia('(prefers-color-scheme: dark)').addEventListener('change', redraw);
  new MutationObserver(redraw).observe(document.documentElement, { attributes: true, attributeFilter: ['data-theme'] });
  const go = () => { scan(); setTimeout(() => { firstPass = false; }, 2600); };
  (document.fonts?.ready || Promise.resolve()).then(go);
})();
