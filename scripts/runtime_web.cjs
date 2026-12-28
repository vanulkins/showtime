// Drive the app in one session. Plans describe interactions, never DOM edits.
const {createRequire} = require('node:module')
const {resolve, join} = require('node:path')
const {readFileSync, writeFileSync} = require('node:fs')
const {capture} = require('./web_capture.cjs')
const local = createRequire(resolve('package.json'))
let driver
try { driver = local('playwright') } catch { driver = local('playwright-core') }

async function run(input, directory) {
  const {url, states, viewport, scale, isolated, engine} = JSON.parse(readFileSync(input))
  const options = engine === 'chromium'
    ? {chromiumSandbox: true, channel: process.env.SHOWTIME_CHROME || undefined} : {}
  const browser = await driver[engine].launch(options)
  try {
    const page = await browser.newPage({viewport: {width:viewport[0],height:viewport[1]},
      deviceScaleFactor:scale, isMobile:true, hasTouch:true, serviceWorkers:'block'})
    const origin = new URL(url).origin
    const broken = new Set()
    function inspect(response) {
      if (response.status() >= 400 && ['script','stylesheet','image','font','document'].includes(response.request().resourceType()))
        broken.add(new URL(response.url()).pathname)
    }
    page.on('response', inspect)
    page.on('requestfailed', r => {
      if (['font','image','stylesheet','script'].includes(r.resourceType()) && !r.failure()?.errorText.includes('ABORTED'))
        broken.add(new URL(r.url()).pathname)
    })
    if (isolated) {
      await page.route('**/*', route => new URL(route.request().url()).origin === origin
        ? route.continue() : route.abort())
      await page.routeWebSocket('**/*', ws => ws.close())
    }
    page.setDefaultTimeout(12000)
    const nav = await page.goto(url,{waitUntil:'domcontentloaded'})
    if (!nav?.ok()) throw Error('Application entry did not load')
    const result = []
    for (const state of states) {
      for (const step of state.steps || []) {
        const item = step.action === 'back' ? null : page.locator(step.selector)
        switch(step.action) {
          case 'tap': await item.tap(); break
          case 'scroll': await item.scrollIntoViewIfNeeded(); break
          case 'wait': await item.waitFor({state:'visible'}); break
          case 'back': await page.goBack(); break
          default: throw Error('Unsupported browser action')
        }
      }
      const ready = page.locator(state.ready)
      await ready.waitFor({state:'visible'})
      if (!await ready.evaluate(node => {
        const r = node.getBoundingClientRect()
        return r.bottom>0 && r.right>0 && r.top<innerHeight && r.left<innerWidth
      })) throw Error('Ready element outside viewport')
      if (new URL(page.url()).origin !== origin) throw Error('App left the target origin')
      const file = join(directory,state.name+'.png')
      if (state.motion) {
        const {selector, frame} = state.motion
        if (!Number.isSafeInteger(frame) || frame < 0) throw Error('Expected nonnegative animation frame')
        await page.locator(selector).evaluate((element, frame) => {
          const tracks = element.getAnimations({subtree:true})
          if (!tracks.length) throw Error('No active project animation at selector')
          for (const track of tracks) {
            track.pause()
            track.currentTime = frame * 1000 / 60
          }
        }, frame)
      }
      await capture(page,state.ready,file, Boolean(state.motion))
      await ready.waitFor({state:'visible'})
      if (broken.size || await page.evaluate(()=>[...document.fonts].some(f=>f.status==='error')))
        throw Error('Missing app resources: '+[...broken].slice(0,5).join(', '))
      result.push({name:state.name, motion:state.motion, engine, version:browser.version(), path:new URL(page.url()).pathname})
    }
    writeFileSync(join(directory,'observed.json'),JSON.stringify(result))
  } finally { await browser.close() }
}
run(...process.argv.slice(2)).catch(err=>{console.error(err.message);process.exitCode=1})
