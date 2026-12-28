// Optional. Run from a project with Playwright and a browser already installed.
// Reuse capture() on a page after driving its real controls for deeper states.
const { createRequire } = require('node:module')
const { resolve } = require('node:path')

async function capture(page, selector, output, motion = false) {
  await page.locator(selector).first().waitFor({ state: 'visible' })
  await page.evaluate(async () => {
    await document.fonts.ready
    await Promise.all([...document.images].filter(img => {
      const r = img.getBoundingClientRect()
      return r.bottom > 0 && r.top < innerHeight && r.right > 0 && r.left < innerWidth
    }).map(img => img.decode()))
  })
  await page.screenshot({path: output, type: 'png', fullPage: false, animations: motion ? 'allow' : 'disabled', scale: 'device'})
}
module.exports = { capture }

async function main(url, selector, output) {
  if (!output || !/^https?:\/\//i.test(url)) {
    throw new Error('Usage: node web_capture.cjs URL READY_SELECTOR OUTPUT.png')
  }
  const local = createRequire(resolve('package.json'))
  let driver
  try { driver = local('playwright') } catch { driver = local('playwright-core') }
  const browser = await driver.chromium.launch({chromiumSandbox: true, channel: process.env.SHOWTIME_CHROME || undefined})
  try {
    const page = await browser.newPage({viewport: {width: 402, height: 874}, deviceScaleFactor: 3,
      isMobile: true, hasTouch: true})
    await page.goto(url, {waitUntil: 'domcontentloaded'})
    await capture(page, selector, output)
  } finally {
    await browser.close()
  }
}
if (require.main === module) main(...process.argv.slice(2)).catch(err => {
  console.error(err.message)
  process.exitCode = 1
})
