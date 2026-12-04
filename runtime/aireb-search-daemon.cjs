'use strict';
// aireb-search-daemon.cjs — real web search + page fetch for every gateway model (S16).
// 127.0.0.1:4017 only. Single instance (port bind). Started on demand by aireb-search.cjs.
//   GET /health                         -> {ok, browser, served, uptime}
//   GET /search?q=..&max=10&allowed=a.com,b.org&blocked=x.com
//                                       -> {engine, ms, results:[{title,url,snippet,page_age}], errors}
//   GET /fetch?url=..&max=60000         -> {ms, url, title, text}
// Engines (2026-10-30 measurements from this host):
//   google via headless Edge  ~0.5s serp + 0.25s link resolve  (works)
//   brave plain HTTP          works until it 429s the IP (then 10 min cooldown)
//   bing plain HTTP           intermittent "There are no results" soft block
//   ddg / startpage / mojeek / yahoo: JS or captcha walls -> not used
const http = require('http');
const fs = require('fs');
const path = require('path');
const lib = require('./aireb-search.cjs');

const PORT = Number(process.env.AIREB_SEARCH_PORT || 4017);
const HOST = '127.0.0.1';
const PROFILE = path.join(__dirname, 'search-profile');
const LOG = path.join(__dirname, 'search-daemon.log');
const IDLE_CLOSE_MS = 15 * 60 * 1000;
const PW = path.join(__dirname, 'mcp-playwright', 'node_modules', 'playwright-core');

function log(m) {
  const line = new Date().toISOString() + ' ' + m + '\n';
  try {
    if (fs.existsSync(LOG) && fs.statSync(LOG).size > 2 * 1024 * 1024) fs.renameSync(LOG, LOG + '.1');
    fs.appendFileSync(LOG, line);
  } catch (_) {}
}

let ctx = null, ctxPromise = null, lastUse = Date.now(), served = 0;
const started = Date.now();
const CACHE = new Map();

async function browser() {
  lastUse = Date.now();
  if (ctx) return ctx;
  if (ctxPromise) return ctxPromise;
  ctxPromise = (async () => {
    const { chromium } = require(PW);
    const t = Date.now();
    let c;
    for (const channel of ['msedge', 'chrome']) {
      try {
        const opts = { channel, headless: true, locale: 'en-US',
          args: ['--disable-blink-features=AutomationControlled', '--no-first-run', '--disable-extensions'] };
        c = await chromium.launchPersistentContext(PROFILE, opts);
        // 2026-12-03: headless reports "HeadlessChrome" in its user agent -> Reddit (and other bot walls) answer
        // "blocked by network security". Relaunch once with the same UA minus "Headless" (verified: reddit 403 -> 200).
        try {
          const pg = c.pages()[0] || await c.newPage();
          const ua = await pg.evaluate(() => navigator.userAgent);
          if (/Headless/i.test(ua)) { await c.close(); ctx = null; c = await chromium.launchPersistentContext(PROFILE, Object.assign({ userAgent: ua.replace(/Headless/gi, '') }, opts)); }
        } catch (e) { log('ua fix failed: ' + String(e.message).split('\n')[0]); }
        log('browser up channel=' + channel + ' in ' + (Date.now() - t) + 'ms');
        break;
      } catch (e) { log('browser launch ' + channel + ' failed: ' + String(e.message).split('\n')[0]); }
    }
    if (!c) throw new Error('no browser could launch');
    c.on('close', () => { ctx = null; ctxPromise = null; log('browser closed'); });
    ctx = c;
    return c;
  })();
  try { return await ctxPromise; } catch (e) { ctxPromise = null; throw e; }
}
setInterval(() => {
  if (ctx && Date.now() - lastUse > IDLE_CLOSE_MS) { log('idle -> closing browser'); ctx.close().catch(() => {}); ctx = null; ctxPromise = null; }
}, 60000).unref();

async function withPage(fn) {
  const c = await browser();
  const page = await c.newPage();
  try { return await fn(page); } finally { page.close().catch(() => {}); lastUse = Date.now(); }
}

let googleCoolUntil = 0;
async function googleBrowser(q, max) {
  if (Date.now() < googleCoolUntil) throw new Error('google cooling down (captcha seen)');
  return withPage(async (page) => {
    await page.goto('https://www.google.com/search?q=' + encodeURIComponent(q) + '&hl=en&num=' + Math.min(20, max + 2), { waitUntil: 'domcontentloaded', timeout: 9000 });
    const ok = await page.waitForSelector('a h3', { timeout: 5000 }).then(() => true).catch(() => false);
    if (!ok) {
      const u = page.url();
      if (/sorry|captcha/i.test(u) || /unusual traffic/i.test(await page.content())) { googleCoolUntil = Date.now() + 15 * 60 * 1000; throw new Error('google captcha'); }
      throw new Error('google 0 results');
    }
    const items = await page.$$eval('a h3', (hs) => hs.map((h) => {
      const a = h.closest('a'); const title = h.textContent.trim();
      let box = a;
      for (let i = 0; i < 8 && box && box.parentElement; i++) {
        box = box.parentElement;
        if (box.querySelectorAll('h3').length > 1) { box = null; break; }
        if (box.innerText.length > title.length + 120) break;
      }
      let snip = box ? box.innerText : '';
      let age = '';
      const lines = snip.split('\n').map((l) => l.trim()).filter((l) => l && l !== title && !/›/.test(l) && l.length > 25);
      snip = lines.join(' ');
      const m = snip.match(/^(\d{1,2} [A-Z][a-z]{2,8} \d{4}|[A-Z][a-z]{2} \d{1,2}, \d{4}|\d+ (?:minute|hour|day|week|month|year)s? ago)\s*[—-]\s*/);
      if (m) { age = m[1]; snip = snip.slice(m[0].length); }
      return { title, href: a.getAttribute('href') || '', snippet: snip.slice(0, 500), page_age: age || null };
    }));
    const top = items.filter((x) => x.title && x.href).slice(0, max + 2);
    const res = await Promise.all(top.map(async (it) => {
      let url = it.href;
      if (url.startsWith('/goto') || url.startsWith('/url')) {
        try {
          const r = await page.request.get('https://www.google.com' + url, { maxRedirects: 0, timeout: 4000 });
          url = r.headers()['location'] || '';
          if (!url) { const m = it.href.match(/[?&](?:q|url)=(https?[^&]+)/); url = m ? decodeURIComponent(m[1]) : ''; }
        } catch (_) { url = ''; }
      }
      if (url.startsWith('/')) url = 'https://www.google.com' + url;
      return { title: it.title, url, snippet: it.snippet, page_age: it.page_age };
    }));
    const out = res.filter((r) => /^https?:\/\//.test(r.url) && !/^https?:\/\/(www\.)?google\.[a-z.]+\/(search|sorry)/.test(r.url));
    if (!out.length) throw new Error('google results unresolvable');
    return out;
  });
}

// TAVILY (2026-10-30): API engine that tops up thin google pages and stands in when google / brave / bing are all
// cooling down. The key lives in the vault and is only ever held in memory (never logged, never echoed).
// Free-tier credits are finite, so it runs only when google returned < MERGE_MIN results; quota errors cool it 1 h.
const TAVILY_KEY_FILE = 'F:/backup/windowsapps/credentials/Tavily/api.txt';
let tavilyCoolUntil = 0;
function tavily(q, max) {
  if (Date.now() < tavilyCoolUntil) return Promise.reject(new Error('tavily cooling down'));
  let key = '';
  try { key = fs.readFileSync(TAVILY_KEY_FILE, 'utf8').trim(); } catch (_) { }
  if (!key) return Promise.reject(new Error('tavily key missing'));
  const https = require('https');
  const body = JSON.stringify({ query: q, max_results: Math.min(10, max), search_depth: 'basic', include_answer: false });
  return new Promise((resolve, reject) => {
    const req = https.request({ host: 'api.tavily.com', path: '/search', method: 'POST', timeout: 9000,
      headers: { 'content-type': 'application/json', authorization: 'Bearer ' + key, 'content-length': Buffer.byteLength(body) } }, (res) => {
      let s = ''; res.on('data', (d) => { s += d; }); res.on('end', () => {
        if (res.statusCode === 429 || res.statusCode === 432 || res.statusCode === 401) { tavilyCoolUntil = Date.now() + 60 * 60 * 1000; return reject(new Error('tavily HTTP ' + res.statusCode + ' (cooling 1h)')); }
        if (res.statusCode !== 200) return reject(new Error('tavily HTTP ' + res.statusCode));
        try {
          const j = JSON.parse(s);
          resolve((j.results || []).map((r) => ({ title: String(r.title || '').slice(0, 200), url: String(r.url || ''), snippet: String(r.content || '').replace(/\s+/g, ' ').trim().slice(0, 500), page_age: r.published_date || null })));
        } catch (e) { reject(new Error('tavily bad json')); }
      });
    });
    req.on('timeout', () => req.destroy(new Error('tavily timeout')));
    req.on('error', (e) => reject(new Error(String(e.message).replace(/tvly-[A-Za-z0-9_-]+/g, '<key>'))));
    req.end(body);
  });
}

function hostOf(u) { try { return new URL(u).hostname.toLowerCase(); } catch (_) { return ''; } }
function domainMatch(h, d) { d = String(d).toLowerCase().replace(/^\*\./, ''); return h === d || h.endsWith('.' + d); }

async function doSearch(q, max, allowed, blocked) {
  const engineQ = allowed.length ? q + ' ' + allowed.slice(0, 3).map((d) => 'site:' + d).join(' OR ') : q;
  const key = engineQ + '|' + blocked.join(',') + '|' + max;
  const hit = CACHE.get(key);
  if (hit && Date.now() - hit.t < 5 * 60 * 1000) return { engine: hit.engine + '(cache)', results: hit.results, errors: [] };
  const errors = [];
  // MERGE LAW (2026-10-30, S16: google often returns only 2-4 results, and small models then answered from one weak
  // snippet - codestral "server-cuda", ministral-14b "v3"): engines run in order and their results are MERGED (google
  // order first, de-duplicated by URL) until MERGE_MIN usable results exist. The next engine runs only when needed.
  const MERGE_MIN = Math.min(5, max);
  const engines = [
    ['google', () => googleBrowser(engineQ, max)],
    ['tavily', () => tavily(engineQ, max)],
    ['lib', async () => { const r = await lib.search(engineQ, { max, timeoutMs: 6000 }); if (!r.results.length) throw new Error(r.errors.join('; ')); errors.push(...r.errors); return { engine: r.engine, results: r.results }; }],
  ];
  const merged = [], used = [], seen = new Set();
  const forceFail = String(process.env.OL_WEB_FAIL || '').split(',').map((x) => x.trim()).filter(Boolean);   // test knob: simulate provider failure
  for (const [name, fn] of engines) {
    if (merged.length >= MERGE_MIN) break;
    if (forceFail.includes(name)) { errors.push(name + ': forced failure (OL_WEB_FAIL)'); continue; }
    if (name === 'lib' && merged.length >= 3) break;   // brave/bing over HTTP: only when the page is still very thin
    try {
      let r = await fn();
      let engine = name;
      if (r && !Array.isArray(r)) { engine = r.engine; r = r.results; }
      let added = 0;
      for (const x of r) {
        const h = hostOf(x.url);
        if (!h || seen.has(x.url)) continue;
        if (blocked.some((d) => domainMatch(h, d))) continue;
        if (allowed.length && !allowed.some((d) => domainMatch(h, d))) continue;
        seen.add(x.url); merged.push(x); added++;
      }
      if (added) used.push(engine + ':' + added); else errors.push(name + ': 0 after filter');
    } catch (e) { errors.push(name + ': ' + String(e && e.message || e).split('\n')[0]); }
  }
  if (!merged.length) return { engine: 'none', results: [], errors };
  const engine = used.join('+');
  const results = merged.slice(0, max);
  CACHE.set(key, { t: Date.now(), engine, results });
  if (CACHE.size > 300) CACHE.delete(CACHE.keys().next().value);
  return { engine, results, errors };
}

async function doFetch(url, maxChars) {
  // old.reddit.com now demands a login; www.reddit.com renders the same posts/comments for a normal browser.
  url = url.replace(/^(https?:\/\/)(old|np|i)\.reddit\.com/i, '$1www.reddit.com');
  // 2026-12-03 resilient chain: real browser (waits out JS bot checks) -> Wayback Machine copy -> r.jina.ai reader.
  // Every step's result is checked (HTTP status + still-walled + empty) and the first GOOD one wins; if none is good
  // the best partial comes back with a note saying exactly what happened, so the model never dead-ends on a bare error.
  const tried = [];
  const live = await browserFetch(url, maxChars).catch((e) => ({ status: 0, url, title: '', text: '', note: 'browser: ' + String(e.message).split('\n')[0] }));
  if (isGood(live)) return live;
  tried.push('live ' + describe(live));
  const arch = await waybackFetch(url, maxChars).catch((e) => ({ status: 0, text: '', note: 'wayback: ' + String(e.message).split('\n')[0] }));
  if (isGood(arch)) return Object.assign(arch, { note: 'LIVE PAGE UNAVAILABLE (' + tried.join('; ') + ') - this is the Internet Archive copy from ' + arch.archived });
  tried.push('archive ' + describe(arch));
  let jt = '';
  try { jt = String(await lib.fetchText(url, 15000) || ''); } catch (e) { jt = ''; }
  const jina = { status: /Target URL returned error (\d{3})/.test(jt) ? Number(RegExp.$1) : 200, url, title: '', text: jt.slice(0, maxChars) };
  if (isGood(jina)) return Object.assign(jina, { note: 'fetched via reader proxy (' + tried.join('; ') + ')' });
  tried.push('reader ' + describe(jina));
  // short but real pages (not a wall, not an error) are a success: prefer the live one
  const gone = live.status === 404 || live.status === 410;   // a dead URL stays dead: a reader's "Not Found" text is not a page
  const ok = gone ? [] : [live, arch, jina].filter((r) => r && r.status < 400 && !walled(r) && String(r.text || '').trim().length > 0);
  if (ok.length) return ok[0] === live ? live : Object.assign(ok[0], { note: 'short page; ' + tried.join('; ') });
  const best = [live, arch, jina].sort((a, b) => (b.text || '').length - (a.text || '').length)[0];
  return Object.assign({}, best, { url, failed: true, liveStatus: live.status, note: 'COULD NOT GET A USABLE PAGE: ' + tried.join('; ') });
}

const WALL = /just a moment|attention required|security (check|verification)|checking your browser|verify you are human|are you a robot|access denied|you('ve| have) been blocked|request (has been )?blocked|enable javascript and cookies|ddos protection/i;
function walled(r) { const t = String(r.text || ''); return WALL.test(r.title || '') || (t.trim().length < 2500 && WALL.test(t.slice(0, 600))); }   // real articles are long; bot walls are short
function isGood(r) { return r && r.status < 400 && !walled(r) && String(r.text || '').trim().length > 200; }
function describe(r) {
  if (!r) return 'no result';
  if (r.status >= 400) return 'HTTP ' + r.status + (r.status === 404 || r.status === 410 ? ' (page does not exist)' : '');
  if (walled(r)) return 'bot-check page';
  if (!String(r.text || '').trim()) return r.note || 'empty';
  return 'too little text (' + String(r.text).trim().length + ' chars)';
}

async function browserFetch(url, maxChars) {
  return withPage(async (page) => {
    let resp = null;
    try { resp = await page.goto(url, { waitUntil: 'domcontentloaded', timeout: 20000 }); }
    catch (e) { if (!/Timeout/i.test(e.message)) throw e; }   // slow page: read whatever rendered
    await page.waitForLoadState('networkidle', { timeout: 3000 }).catch(() => {});
    let status = resp ? resp.status() : 0;
    // Cloudflare / DDoS-Guard / Sucuri interstitials clear themselves in a real browser: wait them out (up to 25 s).
    const peek = async () => ({ title: await page.title().catch(() => ''), text: await page.evaluate(() => (document.body && document.body.innerText || '').slice(0, 600)).catch(() => '') });
    if (walled(await peek()) || status === 403 || status === 503 || status === 429) {
      const t0 = Date.now();
      while (Date.now() - t0 < 25000) {
        await page.waitForTimeout(700);
        const p = await peek();
        if (!walled(p) && p.text.trim().length > 200) { status = 200; break; }
      }
      await page.waitForLoadState('networkidle', { timeout: 3000 }).catch(() => {});
    }
    const title = await page.title().catch(() => '');
    const text = await page.evaluate(() => {
      for (const s of document.querySelectorAll('script,style,noscript,svg')) s.remove();
      const main = document.querySelector('main, article, [role=main]');
      return ((main && main.innerText.length > 400) ? main.innerText : (document.body && document.body.innerText)) || '';
    }).catch(() => '');
    return { status, url: page.url(), title, text: text.replace(/\n{3,}/g, '\n\n').slice(0, maxChars) };
  });
}

function getJson(u, timeoutMs) {
  const https = require('https');
  return new Promise((resolve, reject) => {
    const req = https.get(u, { timeout: timeoutMs, headers: { 'user-agent': lib.UA || 'Mozilla/5.0' } }, (res) => {
      let s = ''; res.setEncoding('utf8'); res.on('data', (d) => { s += d; });
      res.on('end', () => { try { resolve(JSON.parse(s)); } catch (e) { reject(new Error('bad json HTTP ' + res.statusCode)); } });
    });
    req.on('timeout', () => req.destroy(new Error('timeout')));
    req.on('error', reject);
  });
}
async function waybackFetch(url, maxChars) {
  const j = await getJson('https://archive.org/wayback/available?url=' + encodeURIComponent(url), 10000);
  const snap = j && j.archived_snapshots && j.archived_snapshots.closest;
  if (!snap || !snap.available || !snap.url) return { status: 404, text: '', note: 'no archived copy' };
  const ts = snap.timestamp || '';
  const raw = snap.url.replace(/\/web\/(\d+)\//, '/web/$1id_/');   // id_ = original page without the archive toolbar
  const r = await browserFetch(raw, maxChars);
  r.archived = ts ? ts.slice(0, 4) + '-' + ts.slice(4, 6) + '-' + ts.slice(6, 8) : 'unknown date';
  return r;
}

function send(res, code, obj) {
  const b = JSON.stringify(obj);
  res.writeHead(code, { 'content-type': 'application/json; charset=utf-8', 'content-length': Buffer.byteLength(b) });
  res.end(b);
}

const server = http.createServer(async (req, res) => {
  const u = new URL(req.url, 'http://' + HOST);
  const t = Date.now();
  try {
    if (u.pathname === '/health') return send(res, 200, { ok: true, browser: !!ctx, served, uptime: Math.round((Date.now() - started) / 1000), pid: process.pid });
    if (u.pathname === '/search') {
      const q = (u.searchParams.get('q') || '').trim();
      const max = Math.max(1, Math.min(20, Number(u.searchParams.get('max')) || 10));
      const list = (k) => (u.searchParams.get(k) || '').split(',').map((s) => s.trim()).filter(Boolean);
      if (!q) return send(res, 400, { error: 'q required' });
      const r = await doSearch(q, max, list('allowed'), list('blocked'));
      served++;
      log('search ' + JSON.stringify(q.slice(0, 120)) + ' -> ' + r.engine + ' n=' + r.results.length + ' ' + (Date.now() - t) + 'ms' + (r.errors.length ? ' errs=' + JSON.stringify(r.errors) : ''));
      return send(res, 200, Object.assign({ ms: Date.now() - t }, r));
    }
    if (u.pathname === '/fetch') {
      const url = u.searchParams.get('url') || '';
      if (!/^https?:\/\//.test(url)) return send(res, 400, { error: 'url must be http(s)' });
      const maxChars = Math.max(1000, Math.min(400000, Number(u.searchParams.get('max')) || 60000));
      const r = await doFetch(url, maxChars);
      served++;
      log('fetch ' + url.slice(0, 160) + ' -> ' + r.text.length + ' chars ' + (Date.now() - t) + 'ms');
      return send(res, 200, Object.assign({ ms: Date.now() - t }, r));
    }
    send(res, 404, { error: 'not found' });
  } catch (e) {
    log('ERR ' + u.pathname + ' ' + String(e && e.stack || e).split('\n')[0]);
    send(res, 500, { error: String(e && e.message || e) });
  }
});
server.on('error', (e) => {
  if (e.code === 'EADDRINUSE') { log('port ' + PORT + ' already served -> exiting (single instance)'); process.exit(0); }
  log('server error ' + e.message);
});
server.listen(PORT, HOST, () => log('listening ' + HOST + ':' + PORT + ' pid=' + process.pid));
process.on('uncaughtException', (e) => log('uncaught ' + String(e && e.stack || e).split('\n').slice(0, 3).join(' | ')));
process.on('unhandledRejection', (e) => log('unhandled ' + String(e && e.stack || e).split('\n').slice(0, 3).join(' | ')));
