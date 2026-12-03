'use strict';
// aireb-search.cjs — real web search backend for tach's WEB-SEARCH-EMU law and the web-search MCPs.
// Order: Brave HTML (works without a key) -> Bing HTML -> r.jina.ai(Bing) fallback.
// DuckDuckGo html/lite are bot-walled from this host (2026-10-30) so they are not used.
const https = require('https');
const zlib = require('zlib');

const UA = 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/141.0.0.0 Safari/537.36';
const CACHE = new Map(); // key -> {t, results}
const CACHE_MS = 5 * 60 * 1000;

function get(url, timeoutMs, extraHeaders) {
  return new Promise((resolve, reject) => {
    const u = new URL(url);
    const req = https.request({
      hostname: u.hostname, path: u.pathname + u.search, method: 'GET', timeout: timeoutMs || 6000,
      headers: Object.assign({
        'User-Agent': UA,
        'Accept': 'text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8',
        'Accept-Language': 'en-US,en;q=0.9',
        'Accept-Encoding': 'identity', // Bing serves a JS-only page (no b_algo results) when gzip/br is offered
      }, extraHeaders || {}),
    }, (res) => {
      if (res.statusCode >= 300 && res.statusCode < 400 && res.headers.location) {
        res.resume();
        return get(new URL(res.headers.location, url).toString(), timeoutMs, extraHeaders).then(resolve, reject);
      }
      const chunks = [];
      let stream = res;
      const enc = (res.headers['content-encoding'] || '').toLowerCase();
      try {
        if (enc === 'gzip') stream = res.pipe(zlib.createGunzip());
        else if (enc === 'deflate') stream = res.pipe(zlib.createInflate());
        else if (enc === 'br') stream = res.pipe(zlib.createBrotliDecompress());
      } catch (_) {}
      stream.on('data', (c) => chunks.push(c));
      stream.on('end', () => resolve({ status: res.statusCode, body: Buffer.concat(chunks).toString('utf8') }));
      stream.on('error', reject);
    });
    req.on('timeout', () => { req.destroy(new Error('timeout ' + url.slice(0, 60))); });
    req.on('error', reject);
    req.end();
  });
}

const ENT = { amp: '&', lt: '<', gt: '>', quot: '"', apos: "'", nbsp: ' ', '#39': "'", '#x27': "'", hellip: '...', mdash: '-', ndash: '-', rsquo: "'", lsquo: "'", rdquo: '"', ldquo: '"' };
function decode(s) {
  return String(s || '')
    .replace(/&#x([0-9a-f]+);/gi, (_, h) => { try { return String.fromCodePoint(parseInt(h, 16)); } catch (_) { return ''; } })
    .replace(/&#(\d+);/g, (_, d) => { try { return String.fromCodePoint(parseInt(d, 10)); } catch (_) { return ''; } })
    .replace(/&([a-z0-9#]+);/gi, (m, n) => (ENT[n.toLowerCase()] != null ? ENT[n.toLowerCase()] : m));
}
function strip(html) {
  return decode(String(html || '').replace(/<!--[\s\S]*?-->/g, '').replace(/<[^>]+>/g, ' ')).replace(/\s+/g, ' ').trim();
}
function hostOf(url) { try { return new URL(url).hostname.toLowerCase(); } catch (_) { return ''; } }
function domainMatch(host, d) { d = String(d).toLowerCase().replace(/^\*\./, ''); return host === d || host.endsWith('.' + d); }

function parseBrave(html) {
  const out = [];
  const parts = html.split(/<div class="snippet[^"]*"[^>]*data-type="web"/);
  for (let i = 1; i < parts.length; i++) {
    const p = parts[i].slice(0, 12000);
    const a = p.match(/<a href="(https?:\/\/[^"]+)"/);
    if (!a) continue;
    const url = decode(a[1]);
    if (/^https?:\/\/(search\.brave\.com|imgs\.search\.brave\.com)/.test(url)) continue;
    let title = '';
    const t1 = p.match(/class="title search-snippet-title[^"]*"[^>]*title="([^"]*)"/) || p.match(/search-snippet-title[^>]*>([\s\S]*?)<\/div>/);
    if (t1) title = strip(t1[1]);
    let snippet = '';
    const c = p.match(/<div class="content [^"]*"[^>]*>([\s\S]*?)<\/div>/);
    if (c) snippet = strip(c[1]);
    let age = '';
    const ag = snippet.match(/^(\d+ (?:minute|hour|day|week|month|year)s? ago|[A-Z][a-z]{2} \d{1,2}, \d{4})\s*-\s*/);
    if (ag) { age = ag[1]; snippet = snippet.slice(ag[0].length); }
    out.push({ title: title || url, url, snippet, page_age: age || null });
  }
  return out;
}

function parseBing(html) {
  const out = [];
  const parts = html.split(/<li class="b_algo/);
  for (let i = 1; i < parts.length; i++) {
    const p = parts[i].replace(/<link[^>]*>/g, '').replace(/<a class="b_algoReadMore[\s\S]*?<\/a>/g, '').slice(0, 12000);
    const h = p.match(/<h2[^>]*>\s*<a[^>]*href="(https?:\/\/[^"]+)"[^>]*>([\s\S]*?)<\/a>/);
    if (!h) continue;
    let url = decode(h[1]);
    // bing click-tracking redirect: ...&u=a1<base64url>
    const m = url.match(/[?&]u=a1([^&]+)/);
    if (/bing\.com\/ck\/a/.test(url) && m) {
      try { url = Buffer.from(m[1].replace(/-/g, '+').replace(/_/g, '/'), 'base64').toString('utf8'); } catch (_) {}
    }
    const sn = p.match(/<p[^>]*>([\s\S]*?)<\/p>/) || p.match(/class="b_caption"[^>]*>([\s\S]*?)<\/div>/);
    out.push({ title: strip(h[2]) || url, url, snippet: sn ? strip(sn[1]) : '', page_age: null });
  }
  return out;
}

function parseJinaMarkdown(md) {
  const out = []; const seen = new Set();
  const re = /\[([^\]]{4,200})\]\((https?:\/\/[^)\s]+)\)/g; let m;
  while ((m = re.exec(md))) {
    const url = m[2]; const h = hostOf(url);
    if (!h || /bing\.com|microsoft\.com|msn\.com|go\.microsoft|jina\.ai|duckduckgo/.test(h)) continue;
    if (seen.has(url)) continue; seen.add(url);
    const tail = md.slice(re.lastIndex, re.lastIndex + 400).replace(/\[[^\]]*\]\([^)]*\)/g, ' ').replace(/[#*_>`]/g, ' ').replace(/\s+/g, ' ').trim();
    out.push({ title: m[1].replace(/!\[[^\]]*\]/g, '').trim(), url, snippet: tail.slice(0, 300), page_age: null });
  }
  return out;
}

let braveCoolUntil = 0; // Brave answers 429 when hit too often; skip it for 10 min after one
async function braveSearch(q, timeoutMs) {
  if (Date.now() < braveCoolUntil) throw new Error('brave cooling down after 429');
  const r = await get('https://search.brave.com/search?q=' + encodeURIComponent(q) + '&source=web', timeoutMs);
  if (r.status === 429) braveCoolUntil = Date.now() + 10 * 60 * 1000;
  if (r.status !== 200) throw new Error('brave http ' + r.status);
  const res = parseBrave(r.body);
  if (!res.length) throw new Error('brave 0 results' + (/captcha|are you a robot/i.test(r.body) ? ' (captcha)' : ''));
  return res;
}
async function bingSearch(q, timeoutMs) {
  const r = await get('https://www.bing.com/search?q=' + encodeURIComponent(q) + '&setlang=en&cc=US', timeoutMs);
  if (r.status !== 200) throw new Error('bing http ' + r.status);
  const res = parseBing(r.body);
  if (!res.length) throw new Error('bing 0 results');
  return res;
}
async function jinaSearch(q, timeoutMs) {
  const r = await get('https://r.jina.ai/https://www.bing.com/search?q=' + encodeURIComponent(q), timeoutMs || 9000, { Accept: 'text/plain', 'X-Return-Format': 'markdown' });
  if (r.status !== 200) throw new Error('jina http ' + r.status);
  const res = parseJinaMarkdown(r.body);
  if (!res.length) throw new Error('jina 0 results');
  return res;
}

// search(query, {max, allowed_domains, blocked_domains, timeoutMs}) -> {engine, results:[{title,url,snippet,page_age}], errors:[]}
async function search(query, opts) {
  opts = opts || {};
  const q = String(query || '').trim();
  if (!q) return { engine: 'none', results: [], errors: ['empty query'] };
  const max = Math.max(1, Math.min(20, opts.max || 10));
  const allowed = (opts.allowed_domains || []).filter(Boolean);
  const blocked = (opts.blocked_domains || []).filter(Boolean);
  // Narrow the engine query when exactly one/few allowed domains are given.
  const engineQ = allowed.length ? q + ' ' + allowed.slice(0, 3).map((d) => 'site:' + d).join(' OR ') : q;
  const key = engineQ + '|' + blocked.join(',');
  const hit = CACHE.get(key);
  if (hit && Date.now() - hit.t < CACHE_MS) return { engine: hit.engine + '(cache)', results: hit.results.slice(0, max), errors: [] };
  const errors = [];
  const engines = [['brave', braveSearch], ['bing', bingSearch], ['jina', jinaSearch]];
  for (const [name, fn] of engines) {
    try {
      let res = await fn(engineQ, opts.timeoutMs || 6000);
      res = res.filter((r) => {
        const h = hostOf(r.url);
        if (!h) return false;
        if (blocked.some((d) => domainMatch(h, d))) return false;
        if (allowed.length && !allowed.some((d) => domainMatch(h, d))) return false;
        return true;
      });
      const seen = new Set();
      res = res.filter((r) => (seen.has(r.url) ? false : (seen.add(r.url), true)));
      if (!res.length) { errors.push(name + ': 0 after domain filter'); continue; }
      CACHE.set(key, { t: Date.now(), engine: name, results: res });
      if (CACHE.size > 200) CACHE.delete(CACHE.keys().next().value);
      return { engine: name, results: res.slice(0, max), errors };
    } catch (e) { errors.push(name + ': ' + (e && e.message || e)); }
  }
  return { engine: 'none', results: [], errors };
}

// fetchText(url) -> plain-ish text of a page (r.jina.ai reader first, raw HTML strip fallback)
async function fetchText(url, timeoutMs) {
  try {
    const r = await get('https://r.jina.ai/' + url, timeoutMs || 12000, { Accept: 'text/plain', 'X-Return-Format': 'markdown' });
    if (r.status === 200 && r.body && r.body.length > 200) return r.body;
  } catch (_) {}
  const r = await get(url, timeoutMs || 12000);
  return strip(r.body.replace(/<script[\s\S]*?<\/script>/gi, ' ').replace(/<style[\s\S]*?<\/style>/gi, ' '));
}

// ---- daemon client (aireb-search-daemon.cjs on 127.0.0.1:4017: headless-Edge Google + HTTP engines) ----
const http = require('http');
const DAEMON_PORT = Number(process.env.AIREB_SEARCH_PORT || 4017);
let lastSpawn = 0;
function daemonGet(pathq, timeoutMs) {
  return new Promise((resolve, reject) => {
    const req = http.get({ host: '127.0.0.1', port: DAEMON_PORT, path: pathq, timeout: timeoutMs }, (res) => {
      let b = ''; res.setEncoding('utf8'); res.on('data', (c) => (b += c));
      res.on('end', () => { try { resolve(JSON.parse(b)); } catch (e) { reject(new Error('daemon bad json')); } });
    });
    req.on('timeout', () => req.destroy(new Error('daemon timeout')));
    req.on('error', reject);
  });
}
function spawnDaemon() {
  if (Date.now() - lastSpawn < 20000) return false;
  lastSpawn = Date.now();
  try {
    const { spawn } = require('child_process');
    const path = require('path');
    const c = spawn(process.execPath, [path.join(__dirname, 'aireb-search-daemon.cjs')], { detached: true, stdio: 'ignore', windowsHide: true, cwd: __dirname });
    c.unref();
    return true;
  } catch (_) { return false; }
}
async function ensureDaemon() {
  try { await daemonGet('/health', 800); return true; } catch (_) {}
  spawnDaemon();
  for (let i = 0; i < 12; i++) {
    await new Promise((r) => setTimeout(r, 250));
    try { await daemonGet('/health', 500); return true; } catch (_) {}
  }
  return false;
}
// rerank(query, results): for "latest / release / version / download" intent, official + release pages first, forums/social last
const LOW_HOSTS = /(^|\.)(reddit\.com|quora\.com|pinterest\.[a-z.]+|facebook\.com|x\.com|twitter\.com|medium\.com|stackexchange\.com|ycombinator\.com)$/;
function rerank(query, results) {
  if (!Array.isArray(results) || results.length < 2) return results;
  const q = String(query || '').toLowerCase();
  const fresh = /(latest|newest|current|release|releases|version|tag|download|changelog|update)/.test(q);
  const score = (r) => {
    const h = hostOf(r.url), u = String(r.url).toLowerCase(); let sc = 0;
    if (LOW_HOSTS.test(h)) sc -= 5;
    if (fresh) {
      if (/github\.com\/[^/]+\/[^/]+\/(releases|tags)/.test(u)) sc += 10;
      else if (/^github\.com$/.test(h) && /^https?:\/\/github\.com\/[^/]+\/[^/]+\/?$/.test(u)) sc += 6;
      if (/(releases|changelog|download|tags)/.test(u)) sc += 3;
      const slug = q.replace(/[^a-z0-9. ]/g, ' ').split(/\s+/).filter((w) => w.length > 3 && !/^(latest|newest|current|release|releases|version|download|changelog|update|what|tag|the|for)$/.test(w));
      if (slug.some((w) => h.includes(w.replace(/\./g, '')) || u.includes('/' + w + '/'))) sc += 2;
    }
    return sc;
  };
  if (process.env.RR_DEBUG) console.error(results.map((r) => [score(r), r.url]));
  return results.map((r, i) => ({ r, i, s: score(r) })).sort((a, b) => (b.s - a.s) || (a.i - b.i)).map((x) => x.r);
}

async function smartSearch(query, opts) {
  opts = opts || {};
  const max = Math.max(1, Math.min(20, opts.max || 10));
  const qs = '/search?q=' + encodeURIComponent(query) + '&max=' + max +
    (opts.allowed_domains && opts.allowed_domains.length ? '&allowed=' + encodeURIComponent(opts.allowed_domains.join(',')) : '') +
    (opts.blocked_domains && opts.blocked_domains.length ? '&blocked=' + encodeURIComponent(opts.blocked_domains.join(',')) : '');
  const errs = [];
  for (let attempt = 0; attempt < 2; attempt++) {
    try {
      const r = await daemonGet(qs, opts.timeoutMs || 20000);
      if (r && Array.isArray(r.results) && r.results.length) { r.results = rerank(query, r.results); return r; }
      errs.push('daemon: ' + ((r && r.errors) || []).join('; '));
      break;
    } catch (e) {
      errs.push('daemon: ' + e.message);
      if (attempt === 0 && /ECONNREFUSED|ECONNRESET/.test(e.message + (e.code || ''))) { if (await ensureDaemon()) continue; }
      break;
    }
  }
  const r = await search(query, opts);
  r.errors = errs.concat(r.errors || []);
  r.results = rerank(query, r.results);
  return r;
}
async function smartFetch(url, opts) {
  opts = opts || {};
  try {
    const r = await daemonGet('/fetch?url=' + encodeURIComponent(url) + '&max=' + (opts.max || 60000), opts.timeoutMs || 100000);   // daemon chain: live (+bot-check wait) -> archive -> reader
    if (r && typeof r.text === 'string' && r.text.length) return r;
  } catch (e) {
    if (/ECONNREFUSED/.test(e.message + (e.code || ''))) { if (await ensureDaemon()) { try { return await daemonGet('/fetch?url=' + encodeURIComponent(url), 25000); } catch (_) {} } }
  }
  return { url, title: '', text: String(await fetchText(url, 12000)).slice(0, opts.max || 60000) };
}

module.exports = { rerank, search, fetchText, smartSearch, smartFetch, ensureDaemon, parseBrave, parseBing, parseJinaMarkdown, UA };

if (require.main === module && process.argv[2] === '--fetch') {
  // webfetch <url> [max-chars]: readable text of any page (rendered by the search daemon's headless Edge, so JS pages work).
  const url = process.argv[3] || '';
  const max = Number(process.argv[4]) || 20000;
  if (!/^https?:\/\//i.test(url)) { console.error('usage: webfetch <http(s)-url> [max-chars]'); process.exit(2); }
  smartFetch(url, { max }).then((r) => {
    const text = String(r.text || '').trim();
    if (!text) { console.error('webfetch: empty page ' + url); process.exit(1); }
    process.stdout.write((r.title ? r.title + '\n\n' : '') + text.slice(0, max) + (text.length > max ? '\n\n[truncated at ' + max + ' chars - pass a larger max-chars]' : '') + '\n');
  }).catch((e) => { console.error('webfetch: ' + (e && e.message || e)); process.exit(1); });
} else if (require.main === module) {
  const q = process.argv.slice(2).join(' ') || 'latest llama.cpp release';
  const t0 = Date.now();
  (process.env.AIREB_SEARCH_DIRECT ? search : smartSearch)(q, { max: 8 }).then((r) => {
    console.log(JSON.stringify({ ms: Date.now() - t0, engine: r.engine, n: r.results.length, errors: r.errors, top: r.results.slice(0, 5) }, null, 1));
  }).catch((e) => { console.error('ERR', e); process.exit(1); });
}
