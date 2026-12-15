// a2ui.js: a small A2UI renderer for the Kiro Select owner app (2026-12-14).
//
// It follows the message shape of A2UI v1.0 (https://a2ui.org/specification/v1.0-a2ui/): messages carry one of
// createSurface, updateComponents, updateDataModel or deleteSurface; components are a flat list with ids, containers
// name their children by id, and {"@path": "/a/b"} binds a value to the surface's data model. It is not the official
// renderer (that needs a framework); it draws only the parts in PARTS, with the page's own styles.
//
// Safety: nothing from a message becomes HTML or code. Text goes in with textContent, and a button can only raise
// one of the actions the page passes in `actions`; an unknown part or action is shown as plain text.
(() => {
  const PARTS = new Set(['Card', 'Column', 'Row', 'List', 'Text', 'Button', 'Divider',
                         'KiroChip', 'KiroStat', 'KiroDiff']);     // Kiro* = this shop's own catalog
  const MAX_NODES = 160, MAX_DEPTH = 10;

  function el(tag, cls, text) {
    const e = document.createElement(tag);
    if (cls) e.className = cls;
    if (text != null) e.textContent = String(text);
    return e;
  }

  function pointer(data, path) {                     // JSON Pointer (RFC 6901), enough for /a/b/0
    if (typeof path !== 'string' || !path.startsWith('/')) return undefined;
    let cur = data;
    for (const raw of path.slice(1).split('/')) {
      const k = raw.replace(/~1/g, '/').replace(/~0/g, '~');
      if (cur == null || typeof cur !== 'object') return undefined;
      cur = cur[k];
    }
    return cur;
  }

  function val(v, data) {
    if (v && typeof v === 'object' && !Array.isArray(v) && '@path' in v) return pointer(data, v['@path']);
    return v;
  }

  function str(v, data) {
    const x = val(v, data);
    if (x == null) return '';
    return typeof x === 'object' ? JSON.stringify(x) : String(x);
  }

  // messages: an array of A2UI messages, one message, or {messages: [...]}. Returns {surfaces, errors}.
  function collect(messages) {
    const list = Array.isArray(messages) ? messages : messages && Array.isArray(messages.messages) ? messages.messages : [messages];
    const surfaces = new Map(), errors = [];
    const get = id => {
      const key = String(id || 'main');
      if (!surfaces.has(key)) surfaces.set(key, {id: key, components: new Map(), data: {}});
      return surfaces.get(key);
    };
    for (const m of list) {
      if (!m || typeof m !== 'object') { errors.push('메시지가 객체가 아닙니다'); continue; }
      if (m.createSurface) {
        const s = get(m.createSurface.surfaceId);
        if (m.createSurface.dataModel && typeof m.createSurface.dataModel === 'object') s.data = m.createSurface.dataModel;
      } else if (m.updateComponents) {
        const s = get(m.updateComponents.surfaceId);
        for (const c of m.updateComponents.components || []) {
          if (c && typeof c === 'object' && c.id != null) s.components.set(String(c.id), c);
        }
      } else if (m.updateDataModel) {
        const u = m.updateDataModel, s = get(u.surfaceId);
        const path = typeof u.path === 'string' ? u.path : '/';
        if (path === '/') { if (u.value && typeof u.value === 'object') s.data = u.value; }
        else {
          const keys = path.slice(1).split('/');
          let cur = s.data;
          for (const k of keys.slice(0, -1)) cur = (cur[k] = cur[k] && typeof cur[k] === 'object' ? cur[k] : {});
          if (u.value === null) delete cur[keys.at(-1)]; else cur[keys.at(-1)] = u.value;
        }
      } else if (m.deleteSurface) {
        surfaces.delete(String(m.deleteSurface.surfaceId));
      } else {
        errors.push('알 수 없는 메시지: ' + Object.keys(m).filter(k => k !== 'version').join(','));
      }
    }
    return {surfaces, errors};
  }

  function drawSurface(s, actions, onAction) {
    let count = 0;
    const seen = new Set();
    const draw = (id, depth) => {
      const c = s.components.get(String(id));
      if (!c) return el('div', 'a2-missing', `(부품 ${id} 없음)`);
      if (seen.has(c.id) || depth > MAX_DEPTH || ++count > MAX_NODES) return el('div', 'a2-missing', '(너무 깊거나 반복되는 카드)');
      seen.add(c.id);
      const kids = key => (Array.isArray(c[key]) ? c[key] : []).map(k => draw(k, depth + 1));
      const one = key => c[key] != null ? [draw(c[key], depth + 1)] : [];
      const d = s.data;
      let e;
      switch (PARTS.has(c.component) ? c.component : '') {
        case 'Card':
          e = el('div', 'a2-card');
          one('child').concat(kids('children')).forEach(k => e.append(k));
          break;
        case 'Column': case 'List':
          e = el('div', c.component === 'List' ? 'a2-list' : 'a2-col');
          kids('children').forEach(k => e.append(k));
          break;
        case 'Row':
          e = el('div', 'a2-row');
          kids('children').forEach(k => e.append(k));
          break;
        case 'Text': {
          const v = ['title', 'body', 'caption', 'mono'].includes(c.variant) ? c.variant : 'body';
          e = el(v === 'title' ? 'div' : 'p', 'a2-text a2-' + v, str(c.text, d));
          break;
        }
        case 'Divider':
          e = el('hr', 'a2-divider');
          break;
        case 'KiroChip': {
          const tone = ['navy', 'sky', 'blue', 'ok', 'warn', 'bad'].includes(c.tone) ? c.tone : 'sky';
          e = el('span', 'chip chip-' + tone, str(c.text, d));
          break;
        }
        case 'KiroStat':
          e = el('div', 'a2-stat');
          e.append(el('span', 'a2-stat-l', str(c.label, d)), el('span', 'a2-stat-v', str(c.value, d)));
          break;
        case 'KiroDiff': {
          e = el('div', 'a2-diff');
          const rows = Array.isArray(val(c.rows, d)) ? val(c.rows, d) : [];
          for (const r of rows.slice(0, 30)) {
            const row = el('div', 'a2-diff-row');
            row.append(el('span', 'a2-diff-l', str(r && r.label, d)), el('span', 'a2-diff-b', str(r && r.before, d)),
                       el('span', 'a2-diff-arrow', '→'), el('span', 'a2-diff-a', str(r && r.after, d)));
            e.append(row);
          }
          break;
        }
        case 'Button': {
          const ev = c.action && c.action.event || {};
          const name = String(ev.name || '');
          let label = c.label != null ? str(c.label, d) : '';
          if (!label && c.child != null) {
            const lc = s.components.get(String(c.child));
            label = lc ? str(lc.text, d) : '';
          }
          e = el('button', 'btn ' + (c.variant === 'primary' ? 'btn-primary' : 'btn-secondary'), label || name || '버튼');
          e.type = 'button';
          e.dataset.cid = String(c.id);
          if (!actions.has(name)) {
            e.disabled = true;
            e.title = '이 화면에서 쓸 수 없는 버튼입니다';
          } else {
            const ctx = {};
            for (const [k, v] of Object.entries(ev.context || {})) ctx[k] = val(v, d);
            e.onclick = () => onAction(name, ctx, {surfaceId: s.id, sourceComponentId: c.id, button: e});
          }
          break;
        }
        default:
          e = el('p', 'a2-text a2-caption', `(이 화면이 모르는 부품: ${String(c.component || '?')})`);
      }
      return e;
    };
    const root = s.components.has('root') ? 'root' : s.components.keys().next().value;
    const box = el('div', 'a2ui');
    box.dataset.surface = s.id;
    if (root != null) box.append(draw(root, 0));
    return box;
  }

  // Draw every surface in `messages`. actions: a Set of the event names the page handles.
  function render(messages, actions, onAction) {
    const {surfaces, errors} = collect(messages);
    const wrap = el('div', 'a2ui-wrap');
    for (const s of surfaces.values()) if (s.components.size) wrap.append(drawSurface(s, actions, onAction));
    if (errors.length && !wrap.childElementCount) wrap.append(el('p', 'a2-text a2-caption', '(카드를 그리지 못했습니다: ' + errors[0] + ')'));
    return wrap;
  }

  window.A2UI = {render, collect, PARTS};
})();
