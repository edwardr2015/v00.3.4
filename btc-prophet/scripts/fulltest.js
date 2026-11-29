// Click EVERY control on the one page and check what each one does. Throwaway database copy, port 8772.
const { chromium } = require('playwright');
const fs = require('fs');
const BASE = 'http://127.0.0.1:8772', DATA = '/home/user/clicktest';
(async () => {
  const b = await chromium.launch(); const p = await b.newPage({ viewport: { width: 1440, height: 900 } });
  const errs = [], bad = [], results = [];
  p.on('pageerror', e => errs.push(e.message));
  p.on('response', r => { if (r.status() >= 500) bad.push(r.status() + ' ' + r.url().replace(BASE, '')); });
  p.on('dialog', d => d.accept());                      // answer OK to every confirmation
  const ok = (name, pass, detail) => results.push([pass ? 'PASS' : 'FAIL', name, detail || '']);
  const text = id => p.$eval('#' + id, e => e.textContent.trim());
  const api = async u => (await p.request.get(BASE + u)).json();
  await p.goto(BASE + '/', { waitUntil: 'networkidle' }); await p.waitForTimeout(5000);

  // sections filled
  const n = await p.evaluate(() => ({ paths: document.querySelectorAll('#t-paths tr').length, rules: document.querySelectorAll('#t-rules tr').length,
    flags: document.querySelectorAll('#t-flags tr').length, check: document.querySelectorAll('#t-check .check').length,
    read: document.querySelectorAll('#t-read .check').length, models: document.querySelectorAll('#t-models tr').length }));
  ok('Paths table filled', n.paths >= 10, n.paths + ' rows'); ok('Master sheet filled', n.rules >= 10, n.rules + ' rows');
  ok('Flags filled', n.flags >= 1, n.flags + ' rows'); ok('Go-live checklist filled', n.check === 6, n.check + ' items');
  ok('Market read filled', n.read >= 1, n.read + ' lines'); ok('What is running filled', n.models >= 6, n.models + ' rows');
  ok('This round: price to beat', /\$\d/.test(await text('p-ptb')), await text('p-ptb'));
  ok('This round: timer', /\d:\d\d/.test(await text('d-timer')), await text('d-timer'));
  ok('Real money status', (await text('r-status')).length > 1, await text('r-status'));
  ok('Status line has no stale "Press Resume"', !/Press Resume/.test(await text('c-msg')), await text('c-msg'));

  // nav anchors
  for (const a of ['real', 'research', 'round', 'paths', 'caution', 'controls', 'paper']) {
    const exists = await p.$('#' + a); ok('Nav link #' + a + ' has a target', !!exists);
  }
  // clear lock (shown when paper is not running)
  if (await p.isVisible('#cc-clear')) {
    await p.click('#cc-clear'); await p.waitForTimeout(1500);
    const st = await api('/api/state'); ok('Clear lock and resume paper', st.mode === 'SIMULATE', 'paper ' + st.mode);
  }
  // pause / resume
  await p.click('#c-pause'); await p.waitForTimeout(1200); let st = await api('/api/state');
  ok('Pause paper', st.mode === 'OFF', 'paper ' + st.mode + ' · ' + await text('c-msg'));
  await p.click('#c-resume'); await p.waitForTimeout(1200); st = await api('/api/state');
  ok('Resume paper', st.mode === 'SIMULATE', 'paper ' + st.mode + ' · ' + await text('c-msg'));
  // AUTO / Pin buttons
  for (const f of ['selective', 'adaptive', 'auto']) {
    await p.click(`.cc-switch button[data-f="${f}"]`); await p.waitForTimeout(1000);
    const r = await api('/api/live/follow'); ok('Follow button: ' + f, r.follows === f, 'now ' + r.follows);
  }
  // real money switch (no API key on this copy: PREVIEW/LIVE must refuse with a clear message; OFF must work)
  await p.click('#c-preview'); await p.waitForTimeout(1200);
  ok('PREVIEW button answers', /key setup|PREVIEW/i.test(await text('c-live-msg')), await text('c-live-msg'));
  await p.click('#c-live'); await p.waitForTimeout(1200);
  ok('Go LIVE button answers (asks to confirm, sends the real-money header)', /key setup|LIVE|test order/i.test(await text('c-live-msg')), await text('c-live-msg'));
  fs.writeFileSync(DATA + '/live-mode', 'PREVIEW'); await p.waitForTimeout(6000);   // pretend real money is on
  await p.waitForSelector('#r-stop', { state: 'visible', timeout: 8000 }).catch(() => {});
  ok('Stop button appears when real money is on', await p.isVisible('#r-stop'));
  if (await p.isVisible('#r-stop')) { await p.click('#r-stop'); await p.waitForTimeout(1500); }
  ok('Stop button turns real money OFF', fs.readFileSync(DATA + '/live-mode', 'utf8').trim() === 'OFF', fs.readFileSync(DATA + '/live-mode', 'utf8'));
  fs.writeFileSync(DATA + '/live-mode', 'PREVIEW'); await p.waitForTimeout(11000);
  await p.click('#c-off'); await p.waitForTimeout(1200);
  ok('Real money OFF button', fs.readFileSync(DATA + '/live-mode', 'utf8').trim() === 'OFF', await text('c-live-msg'));
  // updates
  await p.click('#c-check'); await p.waitForTimeout(8000);
  ok('Check for update answers', !/Checking GitHub/.test(await text('c-msg')), await text('c-msg'));
  await p.click('#c-install'); await p.waitForTimeout(2000);
  ok('Install update answers', (await text('c-msg')).length > 3, await text('c-msg'));
  // sound
  await p.click('#ls-sound'); await p.waitForTimeout(500); ok('Enable win sound', /sound/i.test(await text('ls-sound')), await text('ls-sound'));
  await p.click('#ls-test'); await p.waitForTimeout(800); ok('Test sound shows the win banner', await p.isVisible('#ls-win'));
  if (await p.isVisible('#ls-win')) await p.click('#ls-win');
  // report links
  for (const [name, href] of [['Quick report', '/api/export/quick.xlsx'], ['All reports', '/reports/excel']]) {
    const r = await p.request.get(BASE + href); ok(name + ' link', r.status() === 200, r.status() + ' · ' + (await r.body()).length + ' bytes');
  }
  // paper research section opens
  await p.click('#paper summary'); await p.waitForTimeout(500);
  ok('Paper research opens', await p.isVisible('#ls-accounts'), (await p.$$('#ls-accounts .ls-row')).length + ' accounts');
  const classic = await p.request.get(BASE + '/classic'); ok('Full research dashboard link', classic.status() === 200);
  // phone width
  const m = await b.newPage({ viewport: { width: 390, height: 844 } }); await m.goto(BASE + '/', { waitUntil: 'networkidle' }); await m.waitForTimeout(3000);
  const overflow = await m.evaluate(() => document.documentElement.scrollWidth - window.innerWidth);
  ok('Phone width: no sideways scrolling of the page', overflow <= 2, overflow + 'px');
  await p.waitForTimeout(1000); ok('Stop-loss test card filled', (await text('st-verdict')).length > 5, await text('st-verdict'));
  ok('No page errors', errs.length === 0, errs.slice(0, 3).join(' | '));
  ok('No server errors', bad.length === 0, bad.slice(0, 3).join(' | '));
  console.log(JSON.stringify(results));
  await b.close();
})();
