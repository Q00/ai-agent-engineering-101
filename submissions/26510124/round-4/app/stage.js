// Shop picture for the shelf tab (the '가게 풍경 보기' switch). The stage is one function: it takes a canvas, and
// the page tells it what is on the shelf (setProducts) and what just happened (event). It asks the server for nothing.
// The static shop interior is drawn from /stage-bg.jpg; dynamic stands, products, the shop robot, guests and delivery
// truck are projected onto the exact isometric floor tiles of that illustration.
function ShelfStage(canvas, onFail) {
  'use strict';
  const ctx = canvas.getContext ? canvas.getContext('2d') : null;
  if (!ctx) { onFail('이 기기에서는 가게 그림을 그릴 수 없습니다.'); return null; }
  const C = {grass: '#c8da98', floor: '#f2bfa0', tile: '#f8d7bf', cream: '#fff7e8', wall: '#fdeed8', wallDark: '#f0d5b4',
    roof: '#df7d5c', roofDark: '#b4502b', wood: '#dfa970', woodDark: '#c48d57', woodLight: '#f0cb96', card: '#e6b888', cardDark: '#cf9b68', cardLight: '#f3d4aa',
    line: '#5b3f30', ink: '#3a2a21', leaf: '#8eb36e', leafLight: '#aecb8d', honey: '#f2c15d', mint: '#a8d5c2', mintDark: '#7bb8a2',
    blush: '#f4a395', screen: '#4b352b', white: '#fffaf2', red: '#e06e50', sky: '#cfe6df', coffee: '#946243', shade: 'rgba(91,63,48,.16)'};
  const FONT = '-apple-system,BlinkMacSystemFont,"Apple SD Gothic Neo","Noto Sans KR",sans-serif';
  const reduced = window.matchMedia && matchMedia('(prefers-reduced-motion: reduce)').matches;
  const IMG_W = 1376, IMG_H = 768, IMG_RATIO = IMG_W / IMG_H;
  // Exact four inner corners of the tiled floor in normalized image space (u, v):
  // T=(0,0) back corner, R=(10,0) right corner, L=(0,10) left corner, B=(10,10) bottom corner.
  const FLOOR = {Tu: .493, Tv: .174, Ru: .916, Rv: .542, Lu: .018, Lv: .600, Bu: .448, Bv: .992, Zv: .076};
  let W = 0, H = 0, U = 20, LW = 1.5, ix = 0, iy = 0, iw = IMG_W, ih = IMG_H, dpr = 1, clock = 0;

  const bg = typeof Image === 'function' ? new Image() : null;
  let bgReady = false;
  if (bg) {
    bg.onload = () => { bgReady = bg.naturalWidth > 0; if (!running && W && H) draw(); };
    bg.src = '/stage-bg.jpg';
  }

  // ---- drawing helpers: world (x, y on the shop floor 0..10, z up) to screen ----
  const uv = (u, v) => [ix + u * iw, iy + v * ih];
  function px(x, y, z = 0) {
    const tx = x / 10, ty = y / 10, ax = 1 - tx, ay = 1 - ty;
    const u = ax * ay * FLOOR.Tu + tx * ay * FLOOR.Ru + ax * ty * FLOOR.Lu + tx * ty * FLOOR.Bu;
    const v = ax * ay * FLOOR.Tv + tx * ay * FLOOR.Rv + ax * ty * FLOOR.Lv + tx * ty * FLOOR.Bv - z * FLOOR.Zv;
    return [ix + u * iw, iy + v * ih];
  }
  function poly(points, fill, stroke) {
    ctx.beginPath(); points.forEach((p, i) => i ? ctx.lineTo(p[0], p[1]) : ctx.moveTo(p[0], p[1])); ctx.closePath();
    if (fill) { ctx.fillStyle = fill; ctx.fill(); } if (stroke !== false) ctx.stroke();
  }
  const flat = (x, y, w, d, fill, stroke, z = 0) => poly([px(x, y, z), px(x + w, y, z), px(x + w, y + d, z), px(x, y + d, z)], fill, stroke);
  function box(x, y, z, w, d, h, top, left, right) {     // left = face toward lower-left (+y), right = face toward lower-right (+x)
    poly([px(x, y + d, z), px(x + w, y + d, z), px(x + w, y + d, z + h), px(x, y + d, z + h)], left);
    poly([px(x + w, y, z), px(x + w, y + d, z), px(x + w, y + d, z + h), px(x + w, y, z + h)], right);
    poly([px(x, y, z + h), px(x + w, y, z + h), px(x + w, y + d, z + h), px(x, y + d, z + h)], top);
  }
  function sprite(x, y, z, size, draw, alpha, lift) {   // upright drawing standing at a ground point; 1 unit = one floor tile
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
  const shadow = (rx, ry) => ell(0, 0, rx, ry || rx * .42, C.shade, false);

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

  // ---- the shop robot, a visitor, and the delivery truck on the front-right sidewalk ----
  const HOME = [4.6, 2.7], DOOR = [9.1, 4.5];
  const bot = {x: HOME[0], y: HOME[1], path: [], steps: [], speed: 1.3, phase: 0, moving: false, carry: false, wave: 0, look: 0, pause: 1.5, text: '', until: 0};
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
  // Truck drives along the front-right sidewalk parallel to the entrance wall (t = 0 offscreen right -> 0.52 outside door -> 1.35 offscreen bottom).
  const truck = {t: 0, state: 'none'};
  function lorry() {
    const u0 = 1.08 - truck.t * .42, v0 = .74 + truck.t * .36;
    const [sx, sy] = uv(u0, v0), s = U * .95;
    ctx.save(); ctx.translate(sx, sy); ctx.scale(s, s); ctx.lineWidth = LW / s;
    ell(0, .1, 1.05, .34, C.shade, false);
    // Cargo box and cab facing down-left along the sidewalk
    ctx.beginPath(); ctx.moveTo(-.15, -.78); ctx.lineTo(.92, -1.25); ctx.lineTo(.92, -.38); ctx.lineTo(-.15, .08); ctx.closePath(); ctx.fillStyle = C.cream; ctx.fill(); ctx.stroke();
    ctx.beginPath(); ctx.moveTo(-.15, -.78); ctx.lineTo(.92, -1.25); ctx.lineTo(.42, -1.48); ctx.lineTo(-.65, -1.01); ctx.closePath(); ctx.fillStyle = C.white; ctx.fill(); ctx.stroke();
    ctx.beginPath(); ctx.moveTo(-.15, -.38); ctx.lineTo(.92, -.85); ctx.lineTo(.92, -.66); ctx.lineTo(-.15, -.19); ctx.closePath(); ctx.fillStyle = C.roof; ctx.fill(); ctx.stroke();
    ctx.beginPath(); ctx.moveTo(-.88, -.46); ctx.lineTo(-.15, -.78); ctx.lineTo(-.15, .08); ctx.lineTo(-.88, .4); ctx.closePath(); ctx.fillStyle = C.roof; ctx.fill(); ctx.stroke();
    ctx.beginPath(); ctx.moveTo(-.88, -.46); ctx.lineTo(-.15, -.78); ctx.lineTo(-.52, -.94); ctx.lineTo(-1.12, -.66); ctx.closePath(); ctx.fillStyle = C.blush; ctx.fill(); ctx.stroke();
    ctx.beginPath(); ctx.moveTo(-.78, -.36); ctx.lineTo(-.28, -.58); ctx.lineTo(-.28, -.28); ctx.lineTo(-.78, -.06); ctx.closePath(); ctx.fillStyle = C.sky; ctx.fill(); ctx.stroke();
    for (const [wx, wy] of [[-.58, .32], [.52, -.16]]) { ell(wx, wy, .19, .22, C.screen); ell(wx, wy, .08, .09, C.cream, false); }
    ctx.restore();
  }

  // ---- the shelf: nine wooden stands on the open center floor; each product keeps the stand it was first put on ----
  const SLOTS = []; for (const y of [4.2, 6.2, 8.2]) for (const x of [2.3, 4.7, 7.1]) SLOTS.push([x, y]);
  const FILL = [4, 3, 5, 1, 7, 0, 2, 6, 8], AISLES = [1.1, 3.5, 5.9, 8.3];
  const stand = slot => [SLOTS[slot][0], SLOTS[slot][1] + .95];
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
    if (x > 8.6) { points.push([8.3, y]); x = 8.3; }
    const door = tx > 8.6, gx = door ? 8.3 : tx, gy = door ? DOOR[1] : ty;
    if (Math.abs(y - gy) > .05) { const mid = (x + gx) / 2, aisle = AISLES.reduce((best, a) => Math.abs(a - mid) < Math.abs(best - mid) ? a : best); points.push([aisle, y], [aisle, gy]); }
    points.push([gx, gy]); if (door) points.push([tx, ty]); return points;
  }
  function event(kind, payload) {
    if (kind === 'stall') { stalled = Boolean(payload); bot.steps = []; say(stalled ? '점검 중이에요' : '다시 영업합니다!', stalled ? 0 : 2.5); if (!stalled) bot.wave = clock + 2.5; return; }
    if (stalled) { if (kind === 'arrive' && payload) payload(); return; }
    if (kind === 'inquiry') {
      guest = {x: 9.7, y: 4.5, tx: 8.4, ty: 4.5, state: 'in', until: 0, moving: true, color: [C.mint, C.honey, C.blush, C.leafLight][Math.floor(Math.random() * 4)]};
      bot.speed = 2.6; bot.steps = [{go: [7.5, 3.3], speed: 2.6}, {fn() { say('어서 오세요!', 3); bot.wave = clock + 3; bot.look = 1; }}, {wait: 3}];
    }
    if (kind === 'sold') { say('감사합니다!', 2.8); bot.wave = clock + 2.8; if (guest && guest.state !== 'out') { guest.state = 'out'; guest.tx = 9.8; guest.ty = 4.5; } }
    if (kind === 'arrive') {
      const slot = freeSlot(); if (slot < 0) { if (payload) payload(); return; }
      truck.state = 'in'; truck.t = -.15; bot.speed = 2.6;
      bot.steps = [{go: DOOR, speed: 2.6}, {until: () => truck.state === 'wait'}, {wait: .4}, {fn() { bot.carry = true; truck.state = 'out'; }}, {go: stand(slot), speed: 2},
        {wait: .25}, {fn() { bot.carry = false; if (payload) payload(); say('새 물건 들어왔어요', 2.6); bot.wave = clock + 1.6; }}, {wait: 1.6}];
    }
  }
  function update(dt) {
    if (truck.state === 'in') { truck.t = Math.min(.52, truck.t + dt * Math.max(.26, (.52 - truck.t) * 2.1)); if (truck.t >= .515) truck.state = 'wait'; }
    else if (truck.state === 'out') { truck.t += dt * Math.min(1.1, .28 + (truck.t - .52) * 2.2); if (truck.t > 1.35) truck.state = 'none'; }
    if (guest) {
      const dx = guest.tx - guest.x, dy = guest.ty - guest.y, d = Math.hypot(dx, dy), go = dt * 1.9; guest.moving = d > .02;
      if (d <= go) { guest.x = guest.tx; guest.y = guest.ty; if (guest.state === 'in') { guest.state = 'stay'; guest.until = clock + 5; } else if (guest.state === 'out') guest = null; }
      else { guest.x += dx / d * go; guest.y += dy / d * go; }
      if (guest && guest.state === 'stay' && clock > guest.until) { guest.state = 'out'; guest.tx = 9.8; guest.ty = 4.5; }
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
      const live = [...shown.values()].filter(s => !s.leaving), pick = Math.random() < .25 || !live.length ? HOME : stand(live[Math.floor(Math.random() * live.length)].slot);
      bot.pause = 1.8 + Math.random() * 3; if (Math.hypot(pick[0] - bot.x, pick[1] - bot.y) > .1) { bot.speed = 1.3; bot.path = route(pick[0], pick[1]); } else bot.look = 0;
    } else if (step.go) { bot.steps.shift(); bot.speed = step.speed || 2.2; bot.path = route(step.go[0], step.go[1]); }
    else if (step.wait != null) { step.wait -= dt; if (step.wait <= 0) bot.steps.shift(); }
    else if (step.until) { if (step.until()) bot.steps.shift(); }
    else { bot.steps.shift(); step.fn(); }
  }

  // ---- one frame, back to front ----
  function pill(sx, sy, lines, dark, tail) {
    const size = Math.max(10, Math.min(15, U * .28)); ctx.save(); ctx.font = '700 ' + size + 'px ' + FONT; ctx.textAlign = 'center'; ctx.textBaseline = 'middle';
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
    if (bgReady) ctx.drawImage(bg, ix, iy, iw, ih);
    else { ctx.fillStyle = C.grass; ctx.fillRect(0, 0, W, H); flat(0, 0, 10, 10, C.floor); }
    // soft floor markers under each display stand
    ctx.save(); ctx.setLineDash([U * .2, U * .2]); ctx.strokeStyle = 'rgba(255,248,236,.75)'; ctx.lineWidth = LW * 1.1;
    for (const [x, y] of SLOTS) flat(x - .72, y - .72, 1.44, 1.44, null);
    ctx.restore();
    // everything standing inside the shop, sorted back-to-front by isometric depth (x + y)
    const things = [
      [bot.x + bot.y, () => sprite(bot.x, bot.y, 0, 1.08, robot)],
    ];
    if (guest) things.push([guest.x + guest.y, () => sprite(guest.x, guest.y, 0, 1, person)]);
    const goods = new Map(); for (const s of shown.values()) goods.set(s.slot, s);
    SLOTS.forEach(([x, y], slot) => things.push([x + y, () => {
      flat(x - .62, y - .56, 1.24, 1.2, C.shade, false, 0);
      box(x - .58, y - .58, 0, 1.16, 1.16, .28, C.woodLight, C.wood, C.woodDark);
      ctx.save(); ctx.lineWidth = LW * .65; seg(...px(x - .19, y - .58, .28), ...px(x - .19, y + .58, .28)); seg(...px(x + .19, y - .58, .28), ...px(x + .19, y + .58, .28)); ctx.restore();
      const s = goods.get(slot); if (!s) return;
      const age = (clock - s.born) / .45, pop = age >= 1 ? 1 : Math.max(.01, 1 + 2.7 * Math.pow(age - 1, 3) + 1.7 * Math.pow(age - 1, 2)), gone = s.leaving ? Math.min(1, (clock - s.leaving) / .8) : 0;
      if (!gone) sprite(x, y, .28, 1.48, () => { ctx.translate(0, .12); shadow(.4, .15); });
      sprite(x, y, .28, 1.48 * pop, () => { ctx.translate(0, .12); DRAW[s.kind](); }, 1 - gone, gone * .9);
    }]));
    things.sort((a, b) => a[0] - b[0]); for (const [, paint] of things) paint();
    if (truck.state !== 'none') lorry();
    // price tags, the name of a tapped product, speech
    for (const s of shown.values()) {
      const [x, y] = SLOTS[s.slot], [sx, sy] = px(x, y, .28);
      if (s.leaving) { const t = Math.min(1, (clock - s.leaving) / .8); ctx.save(); ctx.globalAlpha = 1 - t; ctx.font = '800 ' + Math.max(12, U * .36) + 'px ' + FONT; ctx.textAlign = 'center'; ctx.fillStyle = C.roofDark; ctx.fillText(s.price ? '+' + s.price : '', sx, sy - U * (1.28 + t * .9)); ctx.restore(); continue; }
      if (clock - s.born < .3) continue;
      if (named === s) pill(sx, sy - U * 1.28, [s.label, s.price ? s.price + ' 크레딧' : '가격 문의'], true, true); else pill(sx, sy - U * 1.2, [s.price || '문의'], false, false);
    }
    if (guest && guest.state !== 'out') { const [sx, sy] = px(guest.x, guest.y); pill(sx, sy - U * 1.22, ['?'], false, true); }
    if (bot.text) { const [sx, sy] = px(bot.x, bot.y); pill(sx, sy - U * 1.75, [bot.text], false, true); }
    else if (stalled) { const [sx, sy] = px(bot.x, bot.y); pill(sx, sy - U * 1.75, ['z z z'], false, true); }
  }

  // ---- size, taps, the loop ----
  function resize() {
    const r = canvas.getBoundingClientRect(); if (!r.width || !r.height) return;
    dpr = Math.min(2, window.devicePixelRatio || 1); W = r.width; H = r.height; canvas.width = Math.round(W * dpr); canvas.height = Math.round(H * dpr);
    if (W / H > IMG_RATIO) { iw = W; ih = W / IMG_RATIO; ix = 0; iy = (H - ih) / 2; }
    else { ih = H; iw = H * IMG_RATIO; ix = (W - iw) * .52; iy = 0; }
    U = iw * .044; LW = Math.max(1.3, U * .05);
  }
  let down = null;
  canvas.addEventListener('pointerdown', e => { down = [e.clientX, e.clientY]; });
  canvas.addEventListener('pointerup', e => {
    if (!down || Math.hypot(e.clientX - down[0], e.clientY - down[1]) > 8) { down = null; return; }
    down = null; const r = canvas.getBoundingClientRect(), mx = e.clientX - r.left, my = e.clientY - r.top; let best = null, near = U * 1.1;
    for (const s of shown.values()) { if (s.leaving) continue; const [x, y] = SLOTS[s.slot], [sx, sy] = px(x, y, .28), d = Math.hypot(mx - sx, my - (sy - U * .55)); if (d < near) { near = d; best = s; } }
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
    latest = list; const count = info.replies, asked = replies !== null && count !== replies && Boolean(count);   // count = time of the newest reply to a customer
    replies = count;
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
