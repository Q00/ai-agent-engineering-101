(function (root) {
  'use strict';
  function create() {
    let initialized = false, seen = new Set(), unread = 0;
    const key = msg => JSON.stringify([msg.ts, msg.text]);
    return {
      observe(chat, hidden) {
        const messages = chat.filter(msg => msg.who === 'agent' && msg.first === true);
        const fresh = initialized ? messages.filter(msg => !seen.has(key(msg))) : [];
        seen = new Set(messages.map(key)); initialized = true;
        unread = hidden ? unread + fresh.length : 0;
        return {unread, fresh};
      },
      clear() { unread = 0; }
    };
  }
  if (typeof module === 'object' && module.exports) module.exports = {create};
  else root.ShopUpdates = {create};
})(typeof window !== 'undefined' ? window : globalThis);
