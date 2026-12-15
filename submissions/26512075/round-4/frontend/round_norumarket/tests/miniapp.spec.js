import { test, expect } from '@playwright/test'

const me = 'test-operator'
const request = '포럼에 표백제 C등급 2개 홍보글 올려 주세요'
const conversation = [
  { who: me, ts: 1, text: request, conversation: me },
  { who: 'agent', ts: 2, text: '게시 권한이 필요합니다.', conversation: me },
]

const emit = (page, state) => page.evaluate(s => window.shopTest.emit(s), state)
const calls = page => page.evaluate(() => window.shopTest.calls)

test.beforeEach(async ({ page, baseURL }) => {
  await page.route('**/*', route => {
    const url = new URL(route.request().url())
    if (url.origin !== baseURL) return route.abort()
    if (url.pathname === '/miniapp.js') return route.fulfill({ path: 'tests/miniapp.mock.js' })
    return route.continue()
  })
  await page.addInitScript(user => localStorage.setItem('miniapp-user', user), me)
  await page.goto('/')
  await emit(page, {})
})

test('저장된 내 이름과 에이전트, 다른 손님의 말풍선을 구분하고 HTML은 문자로 표시한다', async ({ page }) => {
  const text = '<b>쌀 1포</b>'
  await emit(page, { chat: [
    { who: me, ts: 1, text },
    { who: 'agent', ts: 2, text: '재고가 있습니다.' },
    { who: 'someone', ts: 3, text: '가격은요?' },
  ] })
  await expect(page.locator('.row.me .bubble')).toHaveText(text)
  await expect(page.locator('.bubble b')).toHaveCount(0)
  await expect(page.locator('.row.agent .bubble')).toHaveText('재고가 있습니다.')
  await expect(page.locator('.row.other .bubble')).toHaveText('가격은요?')
})

test('공백, 한글 조합 중 Enter와 Shift+Enter는 전송하지 않고 일반 Enter는 게시 권한을 주지 않는다', async ({ page }) => {
  const input = page.locator('#t')
  await input.fill('   ')
  await expect(page.locator('#go')).toBeDisabled()
  await expect(page.locator('#forum-post')).toBeDisabled()
  await input.fill('표백제 포럼 글 조회')
  await input.dispatchEvent('keydown', { key: 'Enter', isComposing: true })
  await input.press('Shift+Enter')
  expect((await calls(page)).chat).toHaveLength(0)
  await input.press('Enter')
  await expect(input).toHaveValue('')
  expect((await calls(page)).chat).toEqual([
    expect.objectContaining({ user: me, text: '표백제 포럼 글 조회', forumPost: false }),
  ])
})

test('포럼 버튼은 새로 입력한 게시 요청을 이전 대화보다 우선한다', async ({ page }) => {
  await emit(page, { chat: conversation })
  await expect(page.locator('#resume-forum')).toBeVisible()
  const text = '세탁망 홍보글 게시해 주세요'
  await page.locator('#t').fill(text)
  await page.locator('#forum-post').click()
  expect((await calls(page)).chat).toEqual([
    expect.objectContaining({ user: me, text, forumPost: true }),
  ])
})

test('빈 입력창에서 이전 게시 요청을 이어 보내고 새로고침 후에도 같은 요청 ID를 사용한다', async ({ page }) => {
  await emit(page, { chat: conversation })
  const button = page.locator('#forum-post')
  await expect(button).toHaveText('이전 요청으로 포럼 게시')
  await button.click()
  const [sent] = (await calls(page)).chat
  expect(sent).toEqual({ text: request, user: me, forumPost: true, requestId: expect.stringMatching(/^[a-f0-9]{32}$/) })
  await page.reload()
  await emit(page, { chat: conversation })
  await page.locator('#resume-forum').click()
  expect((await calls(page)).chat).toEqual([sent])
})

for (const [reason, chat] of [
  ['다른 사람의 대화', conversation.map(row => ({ ...row, conversation: 'another' }))],
  ['취소 요청', [...conversation, { conversation: me, ts: 3, who: me, text: '게시 중단' }]],
  ['게시 완료', [...conversation, { conversation: me, ts: 3, who: 'agent', text: '게시 완료', forum_post_id: 42 }]],
]) {
  test(`${reason} 이후에는 게시 재개를 허용하지 않는다`, async ({ page }) => {
    await emit(page, { chat })
    await expect(page.locator('#resume-forum')).toHaveCount(0)
    await expect(page.locator('#forum-post')).toBeDisabled()
    expect((await calls(page)).chat).toHaveLength(0)
  })
}

test('전송 실패 시 대기 말풍선을 지우고 다음 정상 전송에서 오류를 해제한다', async ({ page }) => {
  await page.evaluate(() => {
    const chat = window.miniapp.chat
    window.miniapp.chat = async () => {
      window.miniapp.chat = chat
      throw new Error('offline')
    }
  })
  await page.locator('#t').fill('재고 있어요?')
  await page.locator('#go').click()
  await expect(page.locator('#send-error')).toBeVisible()
  await expect(page.locator('.pending, .typing')).toHaveCount(0)
  await page.locator('#t').fill('다시 조회')
  await page.locator('#go').click()
  await expect(page.locator('#send-error')).toBeHidden()
  expect((await calls(page)).chat).toHaveLength(1)
})

test('초안 갱신은 게시하지 않고 승인 중 다시 클릭해도 표시된 초안 하나만 전송한다', async ({ page }) => {
  const state = { forum_draft: { request_id: 'draft-1', text: 'C등급 표백제 2개 판매' } }
  await emit(page, state)
  await expect(page.locator('#sale-preview')).toHaveText(state.forum_draft.text)
  expect((await calls(page)).publish).toEqual([])
  const button = page.locator('#sale-publish')
  await button.click()
  await emit(page, state)
  await expect(button).toBeDisabled()
  await button.dispatchEvent('click')
  expect((await calls(page)).publish).toEqual(['draft-1'])
  await page.evaluate(() => window.shopTest.finishPublish({ state: 'posted', post: 42 }))
  await expect(page.locator('#sale-result')).toContainText('#42')
  await emit(page, { forum_draft: null })
  await expect(page.locator('#sale-draft')).toBeHidden()
})

for (const [state, message] of [
  ['cooldown', '10분'],
  ['insufficient_stock', '재고가 부족'],
  ['stale', '만료'],
]) {
  test(`포럼 게시 실패 사유를 표시하고 자동 재시도하지 않는다 (${state})`, async ({ page }) => {
    await emit(page, { forum_draft: { request_id: 'draft-2', text: '세탁망 판매' } })
    await page.locator('#sale-publish').click()
    await page.evaluate(reason => window.shopTest.finishPublish({ state: reason, post: 42 }), state)
    await expect(page.locator('#sale-result')).toContainText(message)
    expect((await calls(page)).publish).toEqual(['draft-2'])
  })
}

test('도구 실행 허용과 거절은 요청별로 한 번만 전달한다', async ({ page }) => {
  const consents = [{ id: 'a', name: '입고 견적' }, { id: 'b', name: '매입' }]
  await emit(page, { consents })
  await expect(page.locator('#cname')).toContainText('입고 견적')
  await page.locator('#yes').click()
  await emit(page, { consents })
  await expect(page.locator('#cname')).toContainText('매입')
  await page.locator('#no').click()
  await emit(page, { consents })
  await expect(page.locator('#consent')).toBeHidden()
  expect((await calls(page)).consent).toEqual([{ id: 'a', approved: true }, { id: 'b', approved: false }])
})

test('Home과 About을 전환해도 대화와 작성 중인 메시지를 유지한다', async ({ page }) => {
  const nav = page.getByRole('navigation', { name: 'Main' })
  const home = nav.getByRole('link', { name: 'Home' })
  const about = nav.getByRole('link', { name: 'About' })
  await expect(home).toHaveAttribute('aria-current', 'page')
  await expect(about).toHaveAttribute('href', '/dashboard')
  await emit(page, { chat: conversation })
  await page.locator('#t').fill('작성 중인 문의')
  await about.click()
  await expect(page).toHaveURL('/dashboard')
  await expect(about).toHaveAttribute('aria-current', 'page')
  await expect(home.locator('span')).toHaveAttribute('data-variant', 'glass')
  await expect(about.locator('span')).toHaveAttribute('data-variant', 'filled')
  await expect(page.locator('#scroll')).toBeHidden()
  await expect(page.locator('#t')).toBeHidden()
  await emit(page, { chat: conversation, moves: [{ action: '재고 조회' }], forged: { lookup: '검색' } })
  await expect(page.locator('#about-summary')).toContainText('최근 활동 1건 · 에이전트 도구 1개')
  await home.click()
  await expect(page).toHaveURL('/')
  await expect(page.locator('#dashboard-root')).toBeHidden()
  await expect(page.locator('#log')).toContainText(request)
  await expect(page.locator('#t')).toHaveValue('작성 중인 문의')
  expect((await calls(page)).chat).toEqual([])
  expect((await calls(page)).publish).toEqual([])
})

test('뒤로 가기, 앞으로 가기, 새로고침 후에도 메뉴와 화면이 일치한다', async ({ page }) => {
  const about = page.getByRole('link', { name: 'About' })
  await about.click()
  await expect(page.locator('#dashboard-root')).toBeVisible()
  await page.goBack()
  await expect(page.locator('#scroll')).toBeVisible()
  await expect(page.getByRole('link', { name: 'Home' })).toHaveAttribute('aria-current', 'page')
  await page.goForward()
  await expect(page.locator('#dashboard-root')).toBeVisible()
  await page.reload()
  await expect(about).toHaveAttribute('aria-current', 'page')
  await expect(page.locator('#dashboard-root')).toBeVisible()
  await expect(page.locator('#scroll')).toBeHidden()
})

test('가격 정책 도구가 등록되고 고객과 에이전트의 원가 기준을 구분한다', async ({ page }) => {
  const policy = await page.evaluate(() => window.shopTest.tools.pricing_policy())
  expect(policy).toMatchObject({
    currency: 'credits',
    rate_basis: 'purchase_cost',
    customer: { minimum_profit_bps: 1100 },
    agent: { minimum_profit_bps: 1180 },
    experiments: { automatic: false },
  })
  expect((await calls(page)).publish).toEqual([])
})

test.describe('터치 화면', () => {
  test.use({ hasTouch: true, isMobile: true, viewport: { width: 390, height: 844 } })

  test('Enter는 줄바꿈하고 보내기를 눌러야 전송한다', async ({ page }) => {
    const input = page.locator('#t')
    await input.fill('쌀 1포')
    await input.press('Enter')
    await expect(input).toHaveValue('쌀 1포\n')
    expect((await calls(page)).chat).toEqual([])
    await page.locator('#go').tap()
    expect((await calls(page)).chat).toEqual([
      expect.objectContaining({ user: me, text: '쌀 1포', forumPost: false }),
    ])
  })
})
