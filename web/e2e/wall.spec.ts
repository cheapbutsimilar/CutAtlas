import { test, expect, type Page, type Locator } from '@playwright/test'

const button = (page: Page, name: string) => page.getByRole('button', { name, exact: true })
const firstVideo = (page: Page) => page.locator('article[data-video-id="testvideo01"]').first()
const failures = new WeakMap<Page, string[]>()

test.beforeEach(async ({ page }) => {
  const errors: string[] = []
  failures.set(page, errors)
  page.on('pageerror', (error) => errors.push(error.message))
  page.on('response', (r) => {
    if (r.status() >= 400) errors.push(r.status() + ' ' + r.url())
  })
  await page.goto('/')
  await expect(page.locator('.wallLayout .card')).toHaveCount(5)
})
test.afterEach(async ({ page }) => expect(failures.get(page)).toEqual([]))

const style = (node: Locator, key: string) =>
  node.evaluate((el, k) => getComputedStyle(el).getPropertyValue(k), key)

test('월·카드 전환과 크기, 검색, 로컬 조건, 새로고침', async ({ page }) => {
  await expect(button(page, '월 뷰')).toHaveAttribute('aria-pressed', 'true')
  await expect(page.locator('.wallLayout')).toHaveCSS('column-gap', '3px')
  await expect(firstVideo(page)).toHaveCSS('border-radius', '2px')
  await expect(page.locator('.wallInfo').first()).toHaveCSS('opacity', '0')
  await expect(page.locator('.cardDetails')).toHaveCount(0)
  await page.getByLabel('썸네일 크기').fill('4')
  await page.getByRole('switch', { name: '로컬 전용' }).click()
  await expect(page.locator('.card')).toHaveCount(2)
  await page.getByLabel('영상 검색').fill('Raiden')
  await expect(page.locator('.card')).toHaveCount(1)
  await button(page, '카드 그리드').click()
  await expect(page.locator('.gridLayout .card')).toHaveCount(1)
  await expect(page.locator('.cardMeta')).toContainText('캐릭터 PV')
  await expect(page.locator('.cardMeta .tier')).toContainText('공식')
  await expect(page.locator('.duration')).toContainText('00:03')
  await expect(page.getByRole('switch', { name: '로컬 전용' })).toBeChecked()
  await expect(page.getByLabel('영상 검색')).toHaveValue('Raiden')
  await page.reload()
  await expect(page.locator('.gridLayout .card')).toHaveCount(5)
  await expect(page.getByLabel('썸네일 크기')).toHaveValue('4')
  await button(page, '월 뷰').click()
  await button(page, '추출 샷').click()
  await expect(page.locator('.shotTile')).toHaveCount(48)
  await page.reload()
  await expect(button(page, '추출 샷')).toHaveAttribute('aria-pressed', 'true')
  await expect(page.locator('.shotTile')).toHaveCount(48)
})

test('두 보기의 무음 반복, 크로스페이드, 떠날 때 정지, 미보관 영상은 전송하지 않음', async ({ page }) => {
  const media: string[] = []
  page.on('request', (req) => {
    if (req.url().endsWith('/media')) media.push(req.url())
  })
  await page.locator('[data-video-id="testvideo02"]').hover()
  await expect(page.locator('[data-video-id="testvideo02"] .wallInfo')).toHaveCSS('opacity', '1')
  await expect(page.locator('video')).toHaveCount(0)
  expect(media).toEqual([])
  for (const mode of ['월 뷰', '카드 그리드']) {
    await button(page, mode).click()
    const card = firstVideo(page)
    await card.hover()
    const v = card.locator('video')
    await expect(v).toHaveCSS('opacity', '1')
    await expect.poll(() => v.evaluate((el) => el.currentTime)).toBeGreaterThan(0.1)
    expect(await v.evaluate((el) => el.muted && el.loop && !el.paused && el.playsInline)).toBeTruthy()
    expect(await style(v, 'transition-property')).toContain('opacity')
    if (mode === '월 뷰') {
      await expect(card.locator('.wallInfo')).toContainText('라이덴 쇼군')
      await expect(card.locator('.gameBadge')).toContainText('원신')
      await v.evaluate((el) => (el.currentTime = 2.9))
      await expect.poll(() => v.evaluate((el) => el.currentTime)).toBeLessThan(1)
    }
    const handle = await v.elementHandle()
    await page.getByLabel('영상 검색').hover()
    await expect.poll(() => handle!.evaluate((el) => (el as HTMLVideoElement).paused)).toBeTruthy()
    await expect(page.locator('video')).toHaveCount(0)
    await card.hover()
    await expect(v).toHaveCSS('opacity', '1')
    await card.locator('.cardMain').click()
    await expect(page.locator('.preview')).toHaveCount(0)
    await expect(page.locator('.movie video')).toHaveCount(1)
    await button(page, '닫기').click()
  }
  expect(media.length).toBeGreaterThan(0)
  expect(media.every((url) => url.includes('testvideo01'))).toBeTruthy()
})

test('샷별 5색과 톤 필터, 타임코드 진입, 팔레트 복사, 프레임 조작과 단축키', async ({ page }) => {
  await page.evaluate(() =>
    Object.defineProperty(navigator, 'clipboard', {
      configurable: true,
      value: {
        writeText: async (s: string) => {
          document.body.dataset.copied = s
        },
      },
    })
  )
  await button(page, '추출 샷').click()
  await expect(page.locator('.total')).toHaveText('213')
  await expect(page.locator('.gameRow').filter({ hasText: '실버 팰리스' }).locator('small')).toHaveText(
    '210'
  )
  await page.locator('.gameRow').filter({ hasText: '원신' }).click()
  await expect(page.locator('.shotTile')).toHaveCount(3)
  const shot = page.locator('[data-shot-index="2"]')
  const hexes = await shot.locator('.palette>span').allTextContents()
  expect(hexes).toHaveLength(5)
  expect(hexes.every((x) => /^#[0-9A-F]{6}$/.test(x))).toBeTruthy()
  await button(page, '색상 · 톤').click()
  const blue = page.getByRole('checkbox', { name: /파랑/ })
  await expect(blue.locator('small')).toHaveText('1')
  await blue.click()
  await expect(page.locator('.shotTile')).toHaveCount(1)
  await expect(shot).toBeVisible()
  await shot.hover()
  await expect(shot.locator('.palette span span').first()).toHaveCSS('opacity', '1')
  await expect
    .poll(() => shot.locator('video').evaluate((el: HTMLVideoElement) => el.currentTime))
    .toBeGreaterThan(1)
  await shot.locator('.cardMain').click()
  await expect(page).toHaveURL(/v=testvideo01&t=1$/)
  await expect(page.locator('.clock span')).toHaveText('00:01.000')
  await expect(page.locator('.currentShot img')).toHaveAttribute('alt', '2번 샷')
  const colors = page.locator('.currentPalette button')
  await expect(colors).toHaveText(hexes)
  await colors.first().click()
  await expect(page.locator('body')).toHaveAttribute('data-copied', hexes[0])
  await button(page, '현재 샷을 IN/OUT으로 설정').click()
  await expect(page.getByLabel('IN 시간')).toHaveValue('00:01.000')
  await expect(page.getByLabel('OUT 시간')).toHaveValue('00:02.000')
  await page.keyboard.press('.')
  await expect(page.locator('.clock span')).toHaveText('00:01.033')
  await page.keyboard.press(',')
  await expect(page.locator('.clock span')).toHaveText('00:01.000')
  await page.keyboard.press('Space')
  await expect(button(page, '일시정지')).toBeVisible()
  await page.keyboard.press('Space')
  await expect(button(page, '재생')).toBeVisible()
  await page.keyboard.press(']')
  await expect(page.locator('.currentPalette')).toHaveAttribute('data-shot', '3')
  await expect(colors.first()).not.toHaveText(hexes[0])
  await button(page, '정보 패널 접기').click()
  await expect(page.locator('.inspector')).toBeHidden()
  await button(page, '정보 패널 펼치기').click()
  await button(page, '닫기').click()
  await expect(blue).toBeChecked()
  await expect(shot).toBeInViewport()
  await blue.click()
  await expect(page.locator('.shotTile')).toHaveCount(3)
  await shot.locator('.cardMain').click()
  await button(page, '다음 샷 열기').click()
  await expect(page.locator('.clock span')).toHaveText('00:02.000')
  await button(page, '이전 샷 열기').click()
  await expect(page.locator('.clock span')).toHaveText('00:01.000')
})

test('샷 페이지 경계에서 같은 영상의 48번과 49번 비교', async ({ page }) => {
  await button(page, '추출 샷').click()
  await page.locator('.gameRow').filter({ hasText: '실버 팰리스' }).click()
  await expect(page.locator('.total')).toHaveText('210')
  await page.locator('[data-shot-index="48"] .cardMain').click()
  await expect(page.locator('.currentShot img')).toHaveAttribute('alt', '48번 샷')
  await button(page, '다음 샷 열기').click()
  await expect(page.locator('.currentShot img')).toHaveAttribute('alt', '49번 샷')
  await expect(page.locator('.currentPalette button')).toHaveCount(5)
  await button(page, '이전 샷 열기').click()
  await expect(page.locator('.currentShot img')).toHaveAttribute('alt', '48번 샷')
  await button(page, '닫기').click()
  await expect(page.locator('[data-shot-index="48"]')).toBeInViewport()
})

test('미보관 항목과 추출 샷의 빠른 북마크는 독립적으로 유지', async ({ page, request }) => {
  const remote = page.locator('[data-video-id="testvideo03"]')
  await remote.hover()
  await remote.getByRole('button', { name: '영상 북마크' }).click()
  await expect(remote.getByRole('button', { name: '북마크 보기' })).toHaveCount(1)
  await remote.getByRole('button', { name: '북마크 보기' }).click()
  await expect(page.locator('.stamp')).toHaveText('영상 북마크')
  await expect(page.locator('.stamp')).toBeDisabled()
  await button(page, '닫기').click()
  await button(page, '추출 샷').click()
  await page.locator('.gameRow').filter({ hasText: '원신' }).click()
  await expect(page.locator('.shotTile')).toHaveCount(3)
  const tile = page.locator('[data-shot-index="3"]')
  await tile.hover()
  await tile.getByRole('button', { name: '이 샷 북마크' }).click()
  await expect(tile.getByRole('button', { name: '샷 북마크 보기' })).toHaveCount(1)
  for (const [id, t] of [
    ['testvideo01', 2],
    ['testvideo03', 0],
  ] as const) {
    const entry = await (await request.get('/api/videos/' + id)).json()
    const mark = entry.bookmarks.find((x: { seconds: number }) => x.seconds === t)
    expect(mark).toBeTruthy()
    await request.delete('/api/bookmarks/' + mark.id)
  }
})

test('카드에서 정밀 범위를 지정하고 빠른 복사로 파일 내보내기', async ({ page, request }) => {
  await button(page, '카드 그리드').click()
  await firstVideo(page).locator('.cardMain').click()
  await page.locator('.shotStrip button').nth(1).click()
  await page.keyboard.press('i')
  await page.locator('.shotStrip button').nth(2).click()
  await page.keyboard.press('o')
  await page.getByLabel('내보내기 방식').selectOption('copy')
  const started = page.waitForResponse((r) => r.url().endsWith('/clips') && r.request().method() === 'POST')
  await button(page, '클립 내보내기').click()
  const response = await started
  expect(response.status()).toBe(202)
  expect(response.request().postDataJSON()).toEqual({ start: 1, end: 2, mode: 'copy' })
  const result = page.locator('.clipRow').filter({ hasText: '빠른 복사' })
  await expect(result).toHaveCount(1, { timeout: 20000 })
  const url = await result.getByRole('link', { name: '클립 파일 저장' }).getAttribute('href')
  const file = await request.get(url!)
  expect(file.ok()).toBeTruthy()
  expect((await file.body()).byteLength).toBeGreaterThan(100)
  expect(file.headers()['content-disposition']).toContain('attachment')
})

test('데스크톱부터 좁은 화면까지 가로 잘림 없이 이동', async ({ page }) => {
  for (const size of [
    { width: 1920, height: 1080 },
    { width: 1024, height: 768 },
    { width: 820, height: 900 },
    { width: 390, height: 844 },
    { width: 320, height: 640 },
  ]) {
    await page.setViewportSize(size)
    for (const selector of ['.topbar', '.titleRow', '.workspace', '.content']) {
      expect(
        await page.locator(selector).evaluate((el) => el.scrollWidth - el.clientWidth)
      ).toBeLessThanOrEqual(1)
    }
    await firstVideo(page).locator('.cardMain').click()
    await expect(page.locator('.currentPalette button')).toHaveCount(5)
    await expect(button(page, '클립 내보내기')).toBeInViewport()
    const bounds = await page.locator('.playerModal').boundingBox()
    expect(bounds!.width).toBeGreaterThanOrEqual(size.width * 0.91)
    expect(bounds!.height).toBeGreaterThanOrEqual(size.height * 0.91)
    for (const selector of [
      '.playerHeader',
      '.viewer',
      '.trimLine',
      '.shotHeading',
      '.controls',
      '.playerLayout',
    ]) {
      expect(
        await page.locator(selector).evaluate((el) => el.scrollWidth - el.clientWidth)
      ).toBeLessThanOrEqual(1)
    }
    await button(page, '닫기').click()
  }
})

test.describe('모바일 터치', () => {
  test.use({ viewport: { width: 390, height: 844 }, hasTouch: true, isMobile: true })
  test('데스크톱에서 접은 필터는 모바일에서 다시 열리고 320px 샷 메뉴가 시간을 가리지 않음', async ({
    page,
  }) => {
    await page.setViewportSize({ width: 1366, height: 768 })
    await button(page, '사이드바 접기').tap()
    await expect(button(page, '사이드바 펼치기')).toBeVisible()
    await page.setViewportSize({ width: 320, height: 640 })
    await button(page, '메뉴 열기').tap()
    await expect(button(page, '결과 보기')).toBeInViewport()
    await page.locator('.gameRow').filter({ hasText: '원신' }).tap()
    await button(page, '추출 샷').tap()
    await expect(page.locator('.shotTile')).toHaveCount(3)
    const tile = page.locator('.shotTile').nth(1)
    await tile.getByRole('button', { name: '빠른 작업 열기' }).tap()
    await expect(tile.locator('.quickActions')).toHaveCSS('opacity', '1')
    const actions = await tile.locator('.quickActions').boundingBox()
    const caption = await tile.locator('.wallCaption').boundingBox()
    expect(actions!.y + actions!.height).toBeLessThanOrEqual(caption!.y)
    await tile.getByRole('button', { name: '빠른 작업 닫기' }).tap()
    await expect(tile.locator('.wallInfo')).toHaveCSS('opacity', '0')
    await page.setViewportSize({ width: 1366, height: 768 })
    await expect(button(page, '사이드바 펼치기')).toBeVisible()
  })

  test('호버 없는 작업 메뉴와 필터, 샷 선택, 창 회전 후 검색', async ({ page }) => {
    const card = firstVideo(page)
    await card.getByRole('button', { name: '빠른 작업 열기' }).tap()
    await expect(card.locator('.quickActions')).toHaveCSS('opacity', '1')
    await expect(page.locator('video')).toHaveCount(0)
    await card.getByRole('button', { name: '샷 3개 보기' }).tap()
    await expect(button(page, '클립 내보내기')).toBeInViewport()
    await button(page, '닫기').tap()
    await button(page, '메뉴 열기').tap()
    await page.getByRole('switch', { name: '로컬 전용' }).tap()
    await button(page, '결과 보기').tap()
    await expect(page.locator('.card')).toHaveCount(2)
    await button(page, '추출 샷').tap()
    await expect(page.locator('.shotTile')).toHaveCount(48)
    await page.locator('.shotTile').nth(1).locator('.cardMain').tap()
    await expect(page.locator('.currentPalette')).toHaveAttribute('data-shot', '2')
    await expect(button(page, '클립 내보내기')).toBeInViewport()
    await button(page, '닫기').tap()
    await button(page, '메뉴 열기').tap()
    await page.setViewportSize({ width: 1100, height: 768 })
    await page.getByLabel('영상 검색').fill('Raiden')
    await expect(page.locator('.shotTile')).toHaveCount(3)
  })
})
