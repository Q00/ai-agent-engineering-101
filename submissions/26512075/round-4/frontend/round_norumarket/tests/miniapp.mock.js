// Served only by Playwright in place of the shop's /miniapp.js.
const listeners = []
const calls = { chat: [], consent: [], publish: [] }
const tools = {}
window.shopTest = {
  calls, tools,
  emit(state) {
    const view = { agent: '상점', chat: [], consents: [], ...state }
    for (const listener of listeners) listener(view)
  },
}
window.miniapp = {
  onState(listener) { listeners.push(listener) },
  async offer(name, description, handler) {
    tools[name] = handler
    return { ok: true }
  },
  async chat(text, user, requestId, forumPost) {
    calls.chat.push({ text, user, requestId, forumPost })
    return {}
  },
  consent(id, approved) { calls.consent.push({ id, approved }) },
  publishForumDraft(id) {
    calls.publish.push(id)
    // Let the test push a second state or click while the first request is in flight.
    return new Promise(resolve => { window.shopTest.finishPublish = resolve })
  },
}
