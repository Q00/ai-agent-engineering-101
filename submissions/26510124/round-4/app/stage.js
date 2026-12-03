// Shop yard picture for the shelf tab (the '가게 풍경 보기' switch). The stage is one function: it takes a canvas, and
// the page tells it what is on the shelf (setProducts) and what just happened (event). It asks the server for nothing.
// It is a flat picture on a plain 2D canvas (no 3D library): a small shop yard seen from above at an angle,
// drawn back to front with one outline color, the way an illustrated town map is.
function ShelfStage(canvas, onFail) {
  'use strict';
  const ctx = canvas.getContext ? canvas.getContext('2d') : null;
  if (!ctx) { onFail('이 기기에서는 가게 그림을 그릴 수 없습니다.'); return null; }
  const C = {grass: '#dde4b9', grass2: '#cfd9a6', road: '#efd9b8', floor: '#f9e3c8', tile: '#f2d5b3', cream: '#fff6e6', wall: '#fdeed8', wallDark: '#f3dcbd',
    roof: '#d4734a', roofDark: '#b4502b', wood: '#d9ab7b', woodDark: '#c48f60', woodLight: '#edcba0', card: '#e4b686', cardDark: '#d19d6b', cardLight: '#f0cfa4',
    line: '#5b3f30', ink: '#3a2a21', leaf: '#93b47c', leafLight: '#b0cb97', leafDark: '#789c66', honey: '#efbf5c', mint: '#a9d6c5', mintDark: '#7fbda8',
    blush: '#f3a58c', screen: '#4b352b', white: '#fffaf2', red: '#dd6a48', sky: '#cfe6df', coffee: '#9a6646', shade: 'rgba(91,63,48,.16)'};
  const FONT = '-apple-system,BlinkMacSystemFont,"Apple SD Gothic Neo","Noto Sans KR",sans-serif';
  const reduced = window.matchMedia && matchMedia('(prefers-reduced-motion: reduce)').matches;
  let W = 0, H = 0, U = 20, LW = 1.5, ox = 0, oy = 0, dpr = 1, clock = 0;

  // ---- drawing helpers: world (x, y on the ground, z up) to screen ----
  const px = (x, y, z = 0) => [ox + (x - y) * U, oy + (x + y) * U * .5 - z * U];
  function poly(points, fill, stroke) {
    ctx.beginPath(); points.forEach((p, i) => i ? ctx.lineTo(p[0], p[1]) : ctx.moveTo(p[0], p[1])); ctx.closePath();
    if (fill) { ctx.fillStyle = fill; ctx.fill(); } if (stroke !== false) ctx.stroke();
  }
  const flat = (x, y, w, d, fill, stroke, z = 0) => poly([px(x, y, z), px(x + w, y, z), px(x + w, y + d, z), px(x, y + d, z)], fill, stroke);
  function box(x, y, z, w, d, h, top, left, right) {     // left = the face toward the lower left, right = toward the lower right
    poly([px(x, y + d, z), px(x + w, y + d, z), px(x + w, y + d, z + h), px(x, y + d, z + h)], left);
    poly([px(x + w, y, z), px(x + w, y + d, z), px(x + w, y + d, z + h), px(x + w, y, z + h)], right);
    poly([px(x, y, z + h), px(x + w, y, z + h), px(x + w, y + d, z + h), px(x, y + d, z + h)], top);
  }
  function sprite(x, y, z, size, draw, alpha, lift) {   // an upright drawing standing at a ground point; 1 unit = one floor tile
    const [sx, sy] = px(x, y, z), s = U * size; ctx.save(); ctx.translate(sx, sy - (lift || 0) * U); ctx.scale(s, s); ctx.lineWidth = LW / s;
    if (alpha != null) ctx.globalAlpha = alpha; draw(); ctx.restore();
  }
  function rr(x, y, w, h, r, fill, stroke) {
    r = Math.min(r, w / 2, h / 2); ctx.beginPath(); ctx.moveTo(x + r, y); ctx.arcTo(x + w, y, x + w, y + h, r); ctx.arcTo(x + w, y + h, x, y + h, r);
    ctx.arcTo(x, y + h, x, y, r); ctx.arcTo(x, y, x + w, y, r); ctx.closePath(); if (fill) { ctx.fillStyle = fill; ctx.fill(); } if (stroke !== false) ctx.stroke();
  }
  function ell(x, y, rx, ry, fill, stroke) { ctx.beginPath(); ctx.ellipse(x, y, rx, ry, 0, 0, 7); if (fill) { ctx.fillStyle = fill; ctx.fill(); } if (stroke !== false) ctx.stroke(); }
  const circ = (x, y, r, fill, stroke) => ell(x, y, r, r, fill, stroke);
  function seg(...p) { ctx.beginPath(); ctx.moveTo(p[0], p[1]); for (let i = 2; i < p.length; i += 2) ctx.lineTo(p[i], p[i + 1]); ctx.stroke(); }
  function face(x, y, z, side, draw) {       // draw on an upright wall in wall units: x along the wall, y down
    const [sx, sy] = px(x, y, z); ctx.save(); ctx.translate(sx, sy); ctx.transform(U, (side === 'left' ? .5 : -.5) * U, 0, U, 0, 0); ctx.lineWidth = LW / U; draw(); ctx.restore();
  }
  const shadow = (rx, ry) => ell(0, 0, rx, ry || rx * .42, C.shade, false);

  // ---- things that stand around ----
  function tree() {
    shadow(.42); rr(-.08, -.34, .16, .36, .04, C.woodDark);
    circ(0, -.86, .52, C.leaf); circ(-.3, -.6, .3, C.leaf); circ(.3, -.6, .3, C.leaf); circ(0, -.72, .44, C.leaf, false);
    circ(-.14, -1, .2, C.leafLight, false); circ(.2, -.72, .1, C.leafLight, false);
  }
  function bush() { shadow(.42, .16); circ(-.22, -.2, .24, C.leaf); circ(.22, -.2, .24, C.leaf); circ(0, -.3, .3, C.leaf); ell(0, -.16, .34, .16, C.leaf, false); circ(-.06, -.38, .1, C.leafLight, false); }
  function plant() {
    shadow(.26); ctx.beginPath(); ctx.moveTo(-.2, -.34); ctx.lineTo(.2, -.34); ctx.lineTo(.15, 0); ctx.lineTo(-.15, 0); ctx.closePath(); ctx.fillStyle = C.roof; ctx.fill(); ctx.stroke();
    ell(-.16, -.54, .12, .24, C.leaf); ell(.16, -.54, .12, .24, C.leaf); ell(0, -.66, .13, .3, C.leafLight);
  }
  function sack() { shadow(.4); rr(-.36, -.6, .72, .62, .22, C.cardLight); rr(-.12, -.74, .24, .16, .05, C.cardLight); seg(-.14, -.58, .14, -.58); seg(-.2, -.3, .2, -.3); seg(-.2, -.2, .2, -.2); }
  function board() {    // a little standing sign by the door
    shadow(.3, .1); seg(-.22, 0, -.16, -.62); seg(.22, 0, .16, -.62); rr(-.26, -.72, .52, .5, .06, C.screen); circ(0, -.47, .11, C.honey, false);
    seg(-.12, -.33, .12, -.33);
  }
  const TREES = [[-2.6, -1, 1.2], [.8, -1.3, 1], [-1.2, .6, 1.1], [2, -3, 1.1], [3.3, -1.2, 1.15], [-3, 2, 1], [-1.4, 3.2, .95], [5.7, -1.4, .95], [6, -3.2, 1], [-3.2, 5, 1.05],
    [-1.1, 5.6, 1.15], [8.2, -1.1, 1.1], [9.5, -3, 1.1], [-3, 8, 1.1], [-1.5, 8, 1], [10.6, -1.3, 1], [12.5, -2, 1], [-2.8, 11, 1], [-1.2, 10.4, .9]].sort((a, b) => a[0] + a[1] - b[0] - b[1]);
  const FRONT = [[13, .5, 1, tree], [11.2, 2.5, .9, bush], [12.2, 4.3, 1, tree], [11.4, 6, .9, bush], [12.6, 8, 1.1, tree], [11, 9.3, .9, bush], [-1, 10.7, .8, bush]];
  const BELOW = [[-2, 13.6, 1, tree], [2, 13.7, 1.1, tree], [6, 13.9, 1, tree], [9.5, 13.6, 1.1, tree], [13, 13.3, 1, tree], [16, 13.2, 1, tree], [4, 13.4, .9, bush], [11.4, 13.4, .9, bush]];
  const TUFTS = [[-2, 2.5], [-2.2, 6.6], [4.5, -2.3], [7.6, -2.4], [11.8, 1], [12, 6.9], [-3.6, 9.6], [1, -2.4], [14, 3]];

  // ---- products: one small drawing per kind, chosen from the product name exactly as the 2D shelf does ----
  const ART = [[/쌀|현미|잡곡|찹쌀|귀리|보리/, 'rice'], [/과자|스틱|칩|쿠키|초콜|젤리|사탕|스낵|비스킷|크래커/, 'snack'],
    [/휴지|티슈|화장지|크리넥스|키친타월|물티슈/, 'tissue'], [/세제|샴푸|린스|바디|비누|치약|칫솔|유연제|락스|세정|클렌/, 'soap'],
    [/우유|생수|음료|주스|커피|두유|콜라|사이다|탄산|식초/, 'bottle'], [/김치|된장|고추장|간장|소스|잼|꿀|참기름|식용유|오일|장아찌/, 'jar'],
    [/달걀|계란|특란|대란/, 'egg'], [/채소|샐러드|나물|시금치|부추|상추|쌈/, 'leaf'], [/라면|국수|파스타|우동|냉면|[가-힣]면(\s|$)/, 'noodle']];
  const kindOf = p => (ART.find(([pattern]) => pattern.test(p.name)) || [0, p.kind === 'food' ? 'basket' : 'box'])[1];
  const DRAW = {
    rice() { rr(-.34, -.66, .68, .66, .2, C.cream); seg(-.12, -.66, 0, -.82, .12, -.66); rr(-.2, -.48, .4, .26, .06, C.roof); circ(0, -.35, .06, C.cream, false); },
    snack() { rr(-.29, -.7, .58, .7, .07, C.honey); seg(-.29, -.6, .29, -.6); seg(-.29, -.1, .29, -.1); circ(0, -.35, .15, C.cream); },
    tissue() { rr(-.4, -.54, .8, .54, .12, C.white); rr(-.4, -.38, .8, .2, 0, C.mint); circ(-.2, -.28, .1, C.white); circ(.2, -.28, .1, C.white); },
    soap() { rr(-.06, -.74, .12, .16, .02, C.cream); seg(0, -.74, 0, -.82, .16, -.82); rr(-.22, -.6, .44, .6, .12, C.mint); rr(-.13, -.42, .26, .24, .05, C.cream); },
    bottle() { rr(-.07, -.78, .14, .14, .03, C.honey); rr(-.19, -.66, .38, .66, .1, C.coffee); rr(-.19, -.44, .38, .22, 0, C.cream); },
    jar() { rr(-.3, -.56, .6, .56, .16, C.red); rr(-.25, -.7, .5, .16, .05, C.honey); rr(-.17, -.4, .34, .2, .05, C.cream); },
    egg() { rr(-.42, -.26, .84, .26, .07, C.card); ell(-.25, -.3, .12, .15, C.cream); ell(0, -.3, .12, .15, C.cream); ell(.25, -.3, .12, .15, C.cream); rr(-.42, -.16, .84, .16, .07, C.card); },
    leaf() { circ(-.2, -.36, .2, C.leaf); circ(.2, -.36, .2, C.leaf); circ(0, -.48, .23, C.leafLight); rr(-.38, -.3, .76, .3, .05, C.wood); seg(-.38, -.15, .38, -.15); },
    noodle() { ell(0, -.34, .36, .13, C.honey); ctx.beginPath(); ctx.moveTo(-.4, -.34); ctx.quadraticCurveTo(-.36, 0, 0, 0); ctx.quadraticCurveTo(.36, 0, .4, -.34); ctx.closePath(); ctx.fillStyle = C.cream; ctx.fill(); ctx.stroke(); seg(-.3, -.2, .3, -.2); seg(.12, -.4, .34, -.74); seg(.2, -.4, .42, -.72); },
    basket() { circ(-.16, -.4, .16, C.red); circ(.14, -.42, .17, C.honey); rr(-.36, -.34, .72, .34, .1, C.wood); seg(-.36, -.2, .36, -.2); },
    box() { rr(-.34, -.56, .68, .56, .05, C.card); rr(-.07, -.56, .14, .56, 0, C.cardLight); seg(-.34, -.4, .34, -.4); },
  };

  // ---- the shop robot and a visitor ----
  const bot = {x: 5.5, y: 2.5, path: [], steps: [], speed: 1.3, phase: 0, moving: false, carry: false, wave: 0, look: 0, pause: 1.5, text: '', until: 0};
  function robot() {
    const step = bot.moving ? Math.sin(bot.phase * 11) : 0, bob = bot.moving ? Math.abs(Math.cos(bot.phase * 11)) * .04 : Math.sin(clock * 2.2) * .012;
    const waving = clock < bot.wave, look = bot.look * .045, blink = stalled || (clock % 3.6) > 3.45;
    shadow(.36);
    rr(-.25, -.12 - Math.max(0, step) * .07, .2, .13, .06, C.mintDark); rr(.05, -.12 - Math.max(0, -step) * .07, .2, .13, .06, C.mintDark);
    ctx.translate(0, -bob);
    rr(-.4, -.56, .13, .32, .065, C.cream);                                                       // left arm
    if (!waving) rr(.27, -.56, .13, .32, .065, C.cream);
    rr(-.28, -.62, .56, .52, .17, C.cream);                                                       // body
    rr(-.2, -.5, .4, .38, .09, C.roof); seg(-.09, -.3, .09, -.3);                                 // apron and its pocket
    if (bot.carry) { rr(-.27, -.6, .54, .36, .05, C.card); rr(-.05, -.6, .1, .36, 0, C.cardLight); rr(-.38, -.5, .16, .13, .06, C.cream); rr(.22, -.5, .16, .13, .06, C.cream); }
    if (waving) { ctx.save(); ctx.translate(.31, -.52); ctx.rotate(-2.3 + Math.sin(clock * 12) * .35); rr(-.065, 0, .13, .34, .065, C.cream); ctx.restore(); }
    circ(-.41, -.94, .1, C.mint); circ(.41, -.94, .1, C.mint);                                    // ears
    seg(0, -1.24, 0, -1.4); circ(0, -1.44, .075, C.honey);                                        // antenna
    rr(-.39, -1.26, .78, .64, .22, C.cream);                                                      // head
    rr(-.29 + look, -1.15, .58, .42, .13, C.screen);
    ctx.save(); ctx.strokeStyle = C.cream; ctx.lineWidth *= 1.25;
    if (blink) { seg(-.19 + look, -.97, -.09 + look, -.97); seg(.09 + look, -.97, .19 + look, -.97); }
    else { circ(-.14 + look, -.98, .055, C.cream, false); circ(.14 + look, -.98, .055, C.cream, false); }
    ctx.beginPath(); ctx.arc(look, -.9, .07, .35, Math.PI - .35); ctx.stroke(); ctx.restore();
    circ(-.23 + look, -.87, .04, C.blush, false); circ(.23 + look, -.87, .04, C.blush, false);
  }
  let guest = null;
  function person() {
    const step = guest.moving ? Math.sin(clock * 12) : 0;
    shadow(.28); rr(-.17, -.1 - Math.max(0, step) * .06, .14, .11, .05, C.screen); rr(.03, -.1 - Math.max(0, -step) * .06, .14, .11, .05, C.screen);
    rr(-.22, -.56, .44, .48, .16, guest.color); circ(0, -.78, .26, '#ffe3c6');
    ctx.beginPath(); ctx.arc(0, -.8, .27, Math.PI * 1.02, Math.PI * 1.98); ctx.closePath(); ctx.fillStyle = C.coffee; ctx.fill(); ctx.stroke();
    circ(-.09, -.74, .03, C.ink, false); circ(.09, -.74, .03, C.ink, false); circ(-.16, -.68, .035, C.blush, false); circ(.16, -.68, .035, C.blush, false);
    rr(.16, -.4, .2, .22, .04, C.honey);
  }
  const truck = {x: 18, state: 'none', hold: 0};
  function lorry() {
    const x = truck.x, y = 11.35;
    flat(x - .1, y + .1, 2.7, 1, C.shade, false);
    box(x + .85, y, .26, 1.6, .9, .95, C.cream, C.wall, C.wallDark);
    face(x + .85, y + .9, .26, 'left', () => { rr(0, -.62, 1.6, .22, 0, C.roof); });
    box(x, y + .04, .26, .8, .82, .7, C.roof, C.roof, C.roofDark);
    face(x, y + .86, .26, 'left', () => { rr(.12, -.6, .46, .3, .05, C.sky); });
    for (const wx of [.38, 1.95]) { const [sx, sy] = px(x + wx, y + .9, .2); ctx.save(); ctx.translate(sx, sy); ell(0, 0, U * .2, U * .23, C.screen); ell(0, 0, U * .08, U * .09, C.cream, false); ctx.restore(); }
  }

  // ---- the shelf: nine stands in the yard; each product keeps the stand it was first put on ----
  const SLOTS = []; for (const y of [4, 6, 8]) for (const x of [3.6, 5.8, 8]) SLOTS.push([x, y]);
  const FILL = [4, 3, 5, 1, 7, 0, 2, 6, 8], AISLES = [2.4, 4.7, 6.9, 9.2], HOME = [5.5, 2.5], DOOR = [4.7, 9.7];
  const stand = slot => [SLOTS[slot][0], SLOTS[slot][1] + 1];
  const shown = new Map(); let named = null, stalled = false, running = false, wanted = false, raf = 0, last = 0;
  const won = n => Number(n || 0).toLocaleString('ko-KR');
  const short = name => { const text = String(name || '').trim(); return text.length > 13 ? text.slice(0, 12) + '…' : text; };
  function freeSlot() { const used = new Set([...shown.values()].map(s => s.slot)); const slot = FILL.find(i => !used.has(i)); return slot === undefined ? -1 : slot; }
  function setProducts(list) {
    const next = new Map();
    for (const p of (list || []).slice(0, SLOTS.length)) if (p && typeof p.key === 'string') next.set(p.key, p);
    for (const [key, s] of shown) if (!next.has(key) && !s.leaving) { s.leaving = clock || .0001; if (named === s) named = null; }
    for (const [key, p] of next) {
      const old = shown.get(key), label = short(p.name) + (p.count > 1 ? ' ×' + p.count : ''), price = typeof p.price === 'number' ? won(p.price) : null;
      if (old && !old.leaving) { old.label = label; old.price = price; continue; }
      if (old) shown.delete(key);
      const slot = freeSlot(); if (slot < 0) continue;
      shown.set(key, {key, slot, kind: kindOf(p), label, price, born: running ? clock : clock - 1, leaving: 0});
    }
  }
  function say(text, seconds) { bot.text = text || ''; bot.until = seconds ? clock + seconds : Infinity; }
  function route(tx, ty) {       // walk along the aisles between the stands, never across one
    const points = []; let x = bot.x, y = bot.y;
    if (y > 9.2) { points.push([4.7, 9]); x = 4.7; y = 9; }
    const door = ty > 9.2, gx = door ? 4.7 : tx, gy = door ? 9 : ty;
    if (Math.abs(y - gy) > .05) { const mid = (x + gx) / 2, aisle = AISLES.reduce((best, a) => Math.abs(a - mid) < Math.abs(best - mid) ? a : best); points.push([aisle, y], [aisle, gy]); }
    points.push([gx, gy]); if (door) points.push([tx, ty]); return points;
  }
  function event(kind, payload) {
    if (kind === 'stall') { stalled = Boolean(payload); bot.steps = []; say(stalled ? '점검 중이에요' : '다시 영업합니다!', stalled ? 0 : 2.5); if (!stalled) bot.wave = clock + 2.5; return; }
    if (stalled) { if (kind === 'arrive' && payload) payload(); return; }
    if (kind === 'inquiry') {
      guest = {x: 5.4, y: 11, tx: 5.4, ty: 9, state: 'in', until: 0, moving: true, color: [C.mint, C.honey, C.blush, C.leafLight][Math.floor(Math.random() * 4)]};
      bot.speed = 2.6; bot.steps = [{go: [4.3, 9], speed: 2.6}, {fn() { say('어서 오세요!', 3); bot.wave = clock + 3; bot.look = 1; }}, {wait: 3}];
    }
    if (kind === 'sold') { say('감사합니다!', 2.8); bot.wave = clock + 2.8; if (guest && guest.state !== 'out') { guest.state = 'out'; guest.tx = 5.4; guest.ty = 11.2; } }
    if (kind === 'arrive') {
      const slot = freeSlot(); if (slot < 0) { if (payload) payload(); return; }
      truck.state = 'in'; truck.x = 18; bot.speed = 2.6;
      bot.steps = [{go: DOOR, speed: 2.6}, {until: () => truck.state === 'wait'}, {wait: .4}, {fn() { bot.carry = true; truck.state = 'out'; }}, {go: stand(slot), speed: 2},
        {wait: .25}, {fn() { bot.carry = false; if (payload) payload(); say('새 물건 들어왔어요', 2.6); bot.wave = clock + 1.6; }}, {wait: 1.6}];
    }
  }
  function update(dt) {
    if (truck.state === 'in') { truck.x = Math.max(3.5, truck.x - dt * Math.max(2.5, (truck.x - 3.5) * 3.2)); if (truck.x <= 3.52) truck.state = 'wait'; }
    else if (truck.state === 'out') { truck.x -= dt * Math.min(9, 2 + (3.5 - truck.x) * 4); if (truck.x < -12) truck.state = 'none'; }
    if (guest) {
      const dx = guest.tx - guest.x, dy = guest.ty - guest.y, d = Math.hypot(dx, dy), go = dt * 1.9; guest.moving = d > .02;
      if (d <= go) { guest.x = guest.tx; guest.y = guest.ty; if (guest.state === 'in') { guest.state = 'stay'; guest.until = clock + 5; } else if (guest.state === 'out') guest = null; }
      else { guest.x += dx / d * go; guest.y += dy / d * go; }
      if (guest && guest.state === 'stay' && clock > guest.until) { guest.state = 'out'; guest.ty = 11.2; }
    }
    for (const [key, s] of shown) if (s.leaving && clock - s.leaving > .8) shown.delete(key);
    if (named && clock > named.until) named = null;
    if (bot.text && clock > bot.until) bot.text = '';
    if (stalled) { bot.moving = false; return; }
    if (bot.path.length) {
      const [tx, ty] = bot.path[0], dx = tx - bot.x, dy = ty - bot.y, d = Math.hypot(dx, dy), go = dt * bot.speed; bot.moving = true; bot.phase += dt * Math.min(1.4, bot.speed / 1.8);
      if (Math.abs(dx - dy) > .01) bot.look = dx - dy > 0 ? 1 : -1;
      if (d <= go) { bot.x = tx; bot.y = ty; bot.path.shift(); } else { bot.x += dx / d * go; bot.y += dy / d * go; }
      return;
    }
    bot.moving = false; const step = bot.steps[0];
    if (!step) {
      if (reduced) return;
      bot.pause -= dt; if (bot.pause > 0) return;
      const live = [...shown.values()].filter(s => !s.leaving), pick = Math.random() < .2 || !live.length ? HOME : stand(live[Math.floor(Math.random() * live.length)].slot);
      bot.pause = 1.8 + Math.random() * 3; if (Math.hypot(pick[0] - bot.x, pick[1] - bot.y) > .1) { bot.speed = 1.3; bot.path = route(pick[0], pick[1]); } else bot.look = 0;
    } else if (step.go) { bot.steps.shift(); bot.speed = step.speed || 2.2; bot.path = route(step.go[0], step.go[1]); }
    else if (step.wait != null) { step.wait -= dt; if (step.wait <= 0) bot.steps.shift(); }
    else if (step.until) { if (step.until()) bot.steps.shift(); }
    else { bot.steps.shift(); step.fn(); }
  }

  // ---- one frame, back to front ----
  function pill(sx, sy, lines, dark, tail) {
    const size = Math.max(10, Math.min(15, U * .3)); ctx.save(); ctx.font = '700 ' + size + 'px ' + FONT; ctx.textAlign = 'center'; ctx.textBaseline = 'middle';
    const w = Math.max(...lines.map(t => ctx.measureText(t).width)) + size * 1.3, h = lines.length * size * 1.35 + size * .55;
    const x = Math.max(4, Math.min(W - w - 4, sx - w / 2)), y = Math.max(4, sy - h); ctx.lineWidth = LW;
    if (tail) { ctx.beginPath(); ctx.moveTo(sx - size * .4, y + h - 1); ctx.lineTo(sx, y + h + size * .5); ctx.lineTo(sx + size * .4, y + h - 1); ctx.closePath(); ctx.fillStyle = dark ? C.ink : C.white; ctx.fill(); ctx.stroke(); }
    rr(x, y, w, h, Math.min(h / 2, size * .9), dark ? C.ink : C.white);
    if (tail) { ctx.fillStyle = dark ? C.ink : C.white; ctx.fillRect(sx - size * .4 + LW, y + h - LW * 1.6, size * .8 - LW * 2, LW * 2.2); }
    ctx.fillStyle = dark ? C.white : C.ink; lines.forEach((t, i) => ctx.fillText(t, x + w / 2, y + size * .28 + size * 1.35 * (i + .5)));
    ctx.restore();
  }
  function draw() {
    ctx.setTransform(dpr, 0, 0, dpr, 0, 0); ctx.lineJoin = 'round'; ctx.lineCap = 'round'; ctx.strokeStyle = C.line; ctx.lineWidth = LW; ctx.globalAlpha = 1;
    ctx.fillStyle = C.grass; ctx.fillRect(0, 0, W, H);
    for (const [x, y] of TUFTS) { const [sx, sy] = px(x, y); ell(sx, sy, U * .9, U * .34, C.grass2, false); }
    flat(-12, 11.1, 36, 1.6, C.road); ctx.save(); ctx.setLineDash([U * .5, U * .45]); ctx.strokeStyle = C.white; ctx.lineWidth = LW * 1.4; seg(...px(-12, 11.9), ...px(24, 11.9)); ctx.restore();
    flat(4.1, 10.25, 1.8, .85, C.tile);
    for (const [x, y, s] of TREES) sprite(x, y, 0, s, tree);
    // the yard floor, its tile lines and the dashed places where goods stand
    flat(0, 0, 10, 10, C.floor); ctx.save(); ctx.strokeStyle = C.tile; ctx.lineWidth = LW * .8;
    for (let i = 1; i < 10; i++) { seg(...px(i, 0), ...px(i, 10)); seg(...px(0, i), ...px(10, i)); } ctx.restore();
    ctx.save(); ctx.setLineDash([U * .26, U * .24]); ctx.strokeStyle = C.white; ctx.lineWidth = LW * 1.5;
    for (const [x, y] of SLOTS) flat(x - .9, y - .9, 1.8, 1.8, null); ctx.restore();
    flat(4.2, 9.35, 1.6, .6, C.roof); flat(4.4, 9.5, 1.2, .3, C.honey, false);
    // back walls and the little shop house in the corner
    box(-.25, -.25, 0, 10.5, .25, .9, C.roof, C.wall, C.wallDark); box(-.25, 0, 0, .25, 10.25, .9, C.roof, C.wall, C.wallDark);
    box(.3, .3, 0, 3, 2.2, 1.5, C.wall, C.cream, C.wallDark);
    poly([px(3.3, .3, 1.5), px(3.3, 2.5, 1.5), px(3.3, 1.4, 2.5)], C.wallDark);
    face(3.3, 2.5, 0, 'right', () => { rr(.75, -1.1, .7, .55, .06, C.sky); seg(1.1, -1.1, 1.1, -.55); });
    face(.3, 2.5, 0, 'left', () => { rr(1.15, -.95, .7, .95, .08, C.wood); circ(1.7, -.45, .05, C.honey); rr(.25, -.85, .65, .5, .06, C.sky); rr(2.1, -.85, .65, .5, .06, C.sky); seg(.575, -.85, .575, -.35); seg(2.425, -.85, 2.425, -.35); });
    poly([px(.12, 2.72, 1.38), px(3.48, 2.72, 1.38), px(3.48, 1.4, 2.5), px(.12, 1.4, 2.5)], C.roof);
    ctx.save(); ctx.strokeStyle = C.roofDark; ctx.lineWidth = LW * .8; for (const t of [.34, .67]) seg(...px(.12, 2.72 - 1.32 * t, 1.38 + 1.12 * t), ...px(3.48, 2.72 - 1.32 * t, 1.38 + 1.12 * t)); ctx.restore();
    { const [sx, sy] = px(.72, 2.74, 1.5), size = U * .34; ctx.save(); ctx.translate(sx, sy); ctx.transform(1, .5, 0, 1, 0, 0); ctx.lineWidth = LW; rr(0, -U * .3, U * 2.16, U * .56, U * .12, C.white);
      ctx.font = '800 ' + size + 'px ' + FONT; ctx.textAlign = 'center'; ctx.textBaseline = 'middle'; ctx.fillStyle = C.roofDark; ctx.fillText('살림채움', U * 1.08, -U * .01); ctx.restore(); }
    // everything standing in the yard, sorted so nearer things cover farther ones
    const things = [
      [5.5 + 1.5, () => { box(4.4, 1.1, 0, 2.2, .8, .75, C.woodLight, C.wood, C.woodDark); box(4.65, 1.3, .75, .55, .42, .3, C.cream, C.wall, C.wallDark); sprite(6.25, 1.5, .75, .6, plant); }],
      [8.4 + .75, () => { box(7.5, .5, 0, 1.8, .5, .38, C.woodLight, C.wood, C.woodDark); }], [9.4 + 1.6, () => sprite(9.3, 1.7, 0, .9, plant)],
      [.85 + 4.05, () => box(.4, 3.6, 0, .9, .9, .7, C.cardLight, C.card, C.cardDark)],
      [.85 + 5.15, () => { box(.4, 4.7, 0, .9, .9, .7, C.cardLight, C.card, C.cardDark); box(.5, 4.8, .7, .7, .7, .5, C.cream, C.wall, C.wallDark); }],
      [.9 + 6.3, () => sprite(.9, 6.3, 0, 1.25, sack)], [1.5 + 6.9, () => sprite(1.5, 6.95, 0, 1.05, sack)], [.8 + 8.2, () => sprite(.8, 8.2, 0, 1, plant)],
      [6.7 + 9.45, () => sprite(6.7, 9.45, 0, .9, board)], [9.3 + 9.3, () => sprite(9.3, 9.3, 0, 1, plant)],
      [bot.x + bot.y, () => sprite(bot.x, bot.y, 0, 1.08, robot)],
    ];
    if (guest) things.push([guest.x + guest.y, () => sprite(guest.x, guest.y, 0, 1, person)]);
    const goods = new Map(); for (const s of shown.values()) goods.set(s.slot, s);
    SLOTS.forEach(([x, y], slot) => things.push([x + y, () => {
      box(x - .56, y - .56, 0, 1.12, 1.12, .26, C.woodLight, C.wood, C.woodDark);
      ctx.save(); ctx.lineWidth = LW * .7; seg(...px(x - .19, y - .56, .26), ...px(x - .19, y + .56, .26)); seg(...px(x + .19, y - .56, .26), ...px(x + .19, y + .56, .26)); ctx.restore();
      const s = goods.get(slot); if (!s) return;
      const age = (clock - s.born) / .45, pop = age >= 1 ? 1 : Math.max(.01, 1 + 2.7 * Math.pow(age - 1, 3) + 1.7 * Math.pow(age - 1, 2)), gone = s.leaving ? Math.min(1, (clock - s.leaving) / .8) : 0;
      if (!gone) sprite(x, y, .26, 1.5, () => { ctx.translate(0, .12); shadow(.4, .15); });
      sprite(x, y, .26, 1.5 * pop, () => { ctx.translate(0, .12); DRAW[s.kind](); }, 1 - gone, gone * .9);
    }]));
    things.sort((a, b) => a[0] - b[0]); for (const [, paint] of things) paint();
    // the low curb in front, things outside it, the delivery truck
    box(10, -.25, 0, .25, 10.5, .2, C.roof, C.wall, C.wallDark); box(-.25, 10, 0, 4.35, .25, .2, C.roof, C.wall, C.wallDark); box(5.9, 10, 0, 4.1, .25, .2, C.roof, C.wall, C.wallDark);
    for (const [x, y, s, paint] of FRONT) sprite(x, y, 0, s, paint);
    if (truck.state !== 'none') lorry();
    for (const [x, y, s, paint] of BELOW) sprite(x, y, 0, s, paint);
    // price tags, the name of a tapped product, speech
    for (const s of shown.values()) {
      const [x, y] = SLOTS[s.slot], [sx, sy] = px(x, y, .26);
      if (s.leaving) { const t = Math.min(1, (clock - s.leaving) / .8); ctx.save(); ctx.globalAlpha = 1 - t; ctx.font = '800 ' + Math.max(12, U * .36) + 'px ' + FONT; ctx.textAlign = 'center'; ctx.fillStyle = C.roofDark; ctx.fillText(s.price ? '+' + s.price : '', sx, sy - U * (1.3 + t * .9)); ctx.restore(); continue; }
      if (clock - s.born < .3) continue;
      if (named === s) pill(sx, sy - U * 1.3, [s.label, s.price ? s.price + ' 크레딧' : '가격 문의'], true, true); else pill(sx, sy - U * 1.22, [s.price || '문의'], false, false);
    }
    if (guest && guest.state !== 'out') { const [sx, sy] = px(guest.x, guest.y); pill(sx, sy - U * 1.25, ['?'], false, true); }
    if (bot.text) { const [sx, sy] = px(bot.x, bot.y); pill(sx, sy - U * 1.78, [bot.text], false, true); }
    else if (stalled) { const [sx, sy] = px(bot.x, bot.y); pill(sx, sy - U * 1.78, ['z z z'], false, true); }
  }

  // ---- size, taps, the loop ----
  function resize() {
    const r = canvas.getBoundingClientRect(); if (!r.width || !r.height) return;
    dpr = Math.min(2, window.devicePixelRatio || 1); W = r.width; H = r.height; canvas.width = Math.round(W * dpr); canvas.height = Math.round(H * dpr);
    U = Math.min(W / 15.5, H / 12); LW = Math.max(1.3, U * .055); ox = W / 2; oy = H / 2 - 3.7 * U;
  }
  let down = null;
  canvas.addEventListener('pointerdown', e => { down = [e.clientX, e.clientY]; });
  canvas.addEventListener('pointerup', e => {
    if (!down || Math.hypot(e.clientX - down[0], e.clientY - down[1]) > 8) { down = null; return; }
    down = null; const r = canvas.getBoundingClientRect(), mx = e.clientX - r.left, my = e.clientY - r.top; let best = null, near = U * 1.1;
    for (const s of shown.values()) { if (s.leaving) continue; const [x, y] = SLOTS[s.slot], [sx, sy] = px(x, y, .26), d = Math.hypot(mx - sx, my - (sy - U * .55)); if (d < near) { near = d; best = s; } }
    named = best && named !== best ? best : null; if (named) named.until = clock + 4; if (!running) draw();
  });
  if (window.ResizeObserver) new ResizeObserver(() => { resize(); if (!running) draw(); }).observe(canvas); else window.addEventListener('resize', resize);
  function frame(now) {
    if (!running) return; raf = requestAnimationFrame(frame);
    const dt = Math.max(0, Math.min(.05, (now - last) / 1000)); last = now; clock += dt; update(dt); draw();
  }
  function halt() { running = false; cancelAnimationFrame(raf); }
  document.addEventListener('visibilitychange', () => { if (document.hidden) halt(); else if (wanted) start(); });
  function start() { wanted = true; if (running || document.hidden) return; running = true; last = performance.now(); resize(); raf = requestAnimationFrame(frame); }
  return {setProducts, event, start, stop() { wanted = false; halt(); }};
}

// ---- the switch on the shelf tab: off until the visitor turns it on, remembered on this device ----
// shelf.js hands over each snapshot's product list; changes between two snapshots become the robot's errands.
(() => {
  'use strict';
  if (typeof document === 'undefined' || !document.getElementById) return;
  const $ = id => document.getElementById(id);
  let stage = null, failed = false, on = false, latest = null, shownKeys = null, replies = null, stale = false;
  function fail(text) { failed = true; const n = document.createElement('p'); n.className = 'empty'; n.textContent = text; $('stage-box').replaceChildren(n); }
  function show(next) {
    const button = $('stage-toggle'), box = $('stage-box'); if (!button || !box) return;
    on = next; button.setAttribute('aria-pressed', String(on)); box.hidden = !on;
    try { localStorage.setItem('shelf-scene', on ? '1' : '0'); } catch (error) { /* the choice is simply not remembered */ }
    if (!on) { if (stage) stage.stop(); return; }
    if (!stage && !failed) stage = ShelfStage($('stage-canvas'), fail);
    if (!stage) return;
    if (latest) { stage.setProducts(latest); shownKeys = new Set(latest.map(g => g.key)); }
    if (stale) stage.event('stall', true);
    stage.start();
  }
  function feed(list, info) {
    latest = list; const count = info.replies, asked = replies !== null && count !== replies && Boolean(count);   // count = time of the newest reply to a customer replies = count;
    const wasStale = stale; stale = !info.fresh;
    if (!on || !stage) return;
    if (stale !== wasStale) stage.event('stall', stale);
    const fresh = shownKeys ? list.filter(g => !shownKeys.has(g.key)) : [];
    shownKeys = new Set(list.map(g => g.key));
    if (fresh.length && !stale) { stage.setProducts(list.filter(g => !fresh.includes(g))); stage.event('arrive', () => { if (stage && latest) stage.setProducts(latest); }); return; }
    stage.setProducts(list);
    if (info.sold) stage.event('sold'); else if (asked) stage.event('inquiry');
  }
  window.ShopStage = {feed};
  const begin = () => {
    const button = $('stage-toggle'); if (!button) return;
    button.addEventListener('click', () => show(!on));
    let remembered = '0'; try { remembered = localStorage.getItem('shelf-scene') || '0'; } catch (error) { /* stays off */ }
    if (remembered === '1') show(true);
  };
  if (document.readyState === 'loading') document.addEventListener('DOMContentLoaded', begin); else begin();
})();
