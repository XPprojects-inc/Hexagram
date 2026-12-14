const { chromium } = require('playwright')
const { pathToFileURL } = require('node:url')
const path = require('node:path')
const assert = require('node:assert/strict')
async function test() {
  const browser = await chromium.launch({ channel: 'chrome', headless: true })
  try {
    const page = await browser.newPage({ offline: true })
    const errors = []
    page.on('pageerror', (err) => errors.push(err.message))
    await page.goto(pathToFileURL(path.resolve('dist/Hexagram-Unslop.html')).href)
    const items = page.locator('#screens button')
    assert.equal(await items.count(), 9)
    for (let i = 0; i < 9; i++) {
      await items.nth(i).click()
      const [before, after] = await page.locator('#pair img').evaluateAll((imgs) =>
        Promise.all(
          imgs.map(async (img) => {
            await img.decode()
            return [img.naturalWidth, img.naturalHeight, img.src.startsWith('data:image/png')]
          }),
        ),
      )
      assert.deepEqual(before, after)
      assert.ok(before[0] > 300 && before[2])
    }
    await page.getByText('Только после').click()
    assert.equal(await page.locator('#pair figure:visible').count(), 1)
    await page.locator('#right img').click()
    await page.waitForSelector('dialog[open] img')
    await page.keyboard.press('Escape')
    for (const width of [375, 1180]) {
      await page.setViewportSize({ width, height: 780 })
      assert.ok(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth))
    }
    await page.evaluate(() =>
      Promise.all(
        Array.from(document.querySelectorAll('.more img, .latest-grid img'), (img) => img.decode()),
      ),
    )
    assert.equal(await page.locator('.latest-grid img').count(), 3)
    await page.locator('.latest-grid img').first().click()
    await page.waitForSelector('dialog[open] img')
    await page.keyboard.press('Escape')
    assert.deepEqual(errors, [])
    console.log('Offline report OK, 11 pairs and 5 additional views')
  } finally {
    await browser.close()
  }
}
test().catch((err) => {
  console.error(err)
  process.exitCode = 1
})
