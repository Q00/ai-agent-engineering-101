// Local UI preview only. Messages live in this tab and never reach the market.
(() => {
  const listeners = new Set()
  const state = {
    agent: '상점 미리보기',
    chat: [],
    consents: [],
    moves: [{ action: '재고 조회', thought: '미리보기용 예시입니다.' }],
    forged: { pricing_check: '판매가 확인' },
    app_tools: {},
  }
  const render = () => listeners.forEach(listener => listener(state))

  window.miniapp = {
    onState(listener) {
      listeners.add(listener)
      queueMicrotask(() => listener(state))
    },
    async offer(name, description) {
      state.app_tools[name] = description
      return { ok: true }
    },
    async chat(text, user) {
      const ts = Date.now() / 1000
      state.chat.push(
        { who: user, text, ts },
        { who: 'agent', text: '미리보기에서는 실제 메시지 전송이나 포럼 게시가 이루어지지 않습니다.', ts },
      )
      render()
      return { ok: true }
    },
  }
  // The live connection timer has no server to poll in this mode.
  const status = document.getElementById('st')
  status.querySelector('#stt').hidden = true
  status.querySelector('.dot').hidden = true
  status.append('로컬 미리보기')
})()
