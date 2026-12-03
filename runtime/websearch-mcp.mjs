#!/usr/bin/env node
// websearch-mcp.mjs v2 (daemon-first search/fetch) - zero-dependency stdio MCP server: online search for EVERY lane.
//
// Why: Claude Code offers no WebSearch/WebFetch tools when riding non-first-party
// backends (NIM shim / ollama / bridge), so no model on any lane could search online.
// MCP tools execute CLIENT-side (this process), making them provider-agnostic: NIM,
// ollama, and bridge models all just call them as plain function tools.
//
// Laws: zero dependencies (node stdlib only). No API keys (DuckDuckGo HTML endpoints).
// stdout carries ONLY JSON-RPC (stray logs break the protocol - use stderr). Never
// crash: every tool error returns as tool text so the model can adapt and retry.
import https from 'node:https';
import http from 'node:http';
import { URL } from 'node:url';
import { createRequire } from 'node:module';

// v2 (2026-10-30): DuckDuckGo html/lite now answer 202 captcha from this host. Search and fetch go through
// aireb-search.cjs first (search daemon :4017 = headless Google via Edge; Brave/Bing HTTP fallback).
let aire = null;
try { aire = createRequire(import.meta.url)('F:/backup/AI/aireb-tools/aireb-search.cjs'); } catch (e) { process.stderr.write('aireb-search unavailable: ' + e.message + '\n'); }

const UA = 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36';

function fetchText(url, { timeoutMs = 12000, maxBytes = 3000000 } = {}) {
  return new Promise((resolve, reject) => {
    const go = (u, left) => {
      if (left < 0) return reject(new Error('too many redirects'));
      let parsed;
      try { parsed = new URL(u); } catch (e) { return reject(new Error('bad URL')); }
      const lib = parsed.protocol === 'http:' ? http : https;
      const req = lib.get(parsed, {
        headers: { 'user-agent': UA, accept: '*/*', 'accept-language': 'en-US,en;q=0.9,he;q=0.8' },
        timeout: timeoutMs,
      }, res => {
        if (res.statusCode >= 300 && res.statusCode < 400 && res.headers.location) {
          res.resume();
          return go(new URL(res.headers.location, parsed).href, left - 1);
        }
        if (res.statusCode < 200 || res.statusCode >= 300) { res.resume(); return reject(new Error('HTTP ' + res.statusCode)); }
        const chunks = []; let n = 0;
        res.on('data', c => { n += c.length; if (n <= maxBytes) chunks.push(c); else req.destroy(); });
        res.on('end', () => resolve({ body: Buffer.concat(chunks).toString('utf8'), contentType: String(res.headers['content-type'] || '') }));
        res.on('close', () => { if (!res.complete && n <= maxBytes) reject(new Error('connection interrupted')); });
      });
      req.on('timeout', () => req.destroy(new Error('timeout after ' + timeoutMs + 'ms')));
      req.on('error', reject);
    };
    go(url, 5);
  });
}

const ENT = { amp: '&', lt: '<', gt: '>', quot: '"', apos: "'", nbsp: ' ' };
const decodeEnt = s => s
  .replace(/&#x([0-9a-fA-F]+);/g, (_, h) => { try { return String.fromCodePoint(parseInt(h, 16)); } catch { return ''; } })
  .replace(/&#(\d+);/g, (_, d) => { try { return String.fromCodePoint(+d); } catch { return ''; } })
  .replace(/&([a-zA-Z]+);/g, (m, n) => ENT[n] ?? m);
const stripTags = s => decodeEnt(String(s).replace(/<[^>]*>/g, ' ')).replace(/\s+/g, ' ').trim();

function cleanLink(href) {
  let u;
  try { u = new URL(href, 'https://duckduckgo.com'); } catch { return null; }
  const uddg = u.searchParams.get('uddg');
  if (uddg) { try { return decodeURIComponent(uddg); } catch { return null; } }
  if (/duckduckgo\.com\/(y\.js|ad_domain|help|about)/i.test(u.href)) return null; // ads/internal
  return u.href;
}

function parseDDG(html, anchorRe, snippetRe) {
  const out = [];
  const snips = [...html.matchAll(snippetRe)].map(m => stripTags(m[1]));
  let m, i = 0;
  while ((m = anchorRe.exec(html)) !== null && out.length < 12) {
    const link = cleanLink(m[1]);
    const title = stripTags(m[2]);
    if (!link || !title) continue;
    out.push({ title, url: link, snippet: snips[out.length] || '' });
    i++;
  }
  return out;
}

async function doSearch(args) {
  const query = String(args.query || '').trim();
  const max = Math.min(Math.max(parseInt(args.max_results, 10) || 6, 1), 10);
  if (!query) return 'Error: query is required.';
  if (aire) {
    try {
      const r = await aire.smartSearch(query, { max });
      if (r && r.results && r.results.length) {
        return 'Web search results for "' + query + '" (' + r.engine + '):\n\n' +
          r.results.slice(0, max).map((x, k) => `${k + 1}. ${x.title}\n   ${x.url}${x.page_age ? '\n   (' + x.page_age + ')' : ''}\n   ${x.snippet || ''}`).join('\n\n') +
          '\n\nUse web_fetch on any URL above for the full page content.';
      }
    } catch (e) { process.stderr.write('smartSearch: ' + e.message + '\n'); }
  }
  const q = encodeURIComponent(query);
  const attempts = [
    ['https://html.duckduckgo.com/html/?q=' + q,
      /<a[^>]*class="[^"]*result__a[^"]*"[^>]*href="([^"]+)"[^>]*>([\s\S]*?)<\/a>/g,
      /class="[^"]*result__snippet[^"]*"[^>]*>([\s\S]*?)<\/[at]>/g],
    ['https://lite.duckduckgo.com/lite/?q=' + q,
      /<a[^>]*rel="nofollow"[^>]*href="(https?:\/\/[^"]+)"[^>]*>([\s\S]*?)<\/a>/g,
      /class="result-snippet"[^>]*>([\s\S]*?)<\/td>/g],
  ];
  const errors = [];
  for (const [url, anchorRe, snippetRe] of attempts) {
    try {
      const { body } = await fetchText(url);
      const results = parseDDG(body, anchorRe, snippetRe).slice(0, max);
      if (results.length === 0) { errors.push('no results from ' + new URL(url).host); continue; }
      return 'Web search results for "' + query + '":\n\n' +
        results.map((r, k) => `${k + 1}. ${r.title}\n   ${r.url}\n   ${r.snippet}`).join('\n\n') +
        '\n\nUse web_fetch on any URL above for the full page content.';
    } catch (e) { errors.push(new URL(url).host + ': ' + e.message); }
  }
  return 'Error: search failed (' + errors.join('; ') + '). Retry with a simpler query.';
}

async function doFetch(args) {
  const url = String(args.url || '').trim();
  const maxChars = Math.min(Math.max(parseInt(args.max_chars, 10) || 8000, 500), 20000);
  if (!/^https?:\/\//i.test(url)) return 'Error: url must start with http:// or https://';
  if (aire) {
    try {
      const r = await aire.smartFetch(url, { max: maxChars + 1000 });
      if (r && r.failed) {
        // never a bare "HTTP Error 404": say what happened and what to do next
        const dead = r.liveStatus === 404 || r.liveStatus === 410;
        return 'web_fetch could not get ' + url + ' - ' + (r.note || 'unknown failure') + '.\n' +
          (dead ? 'This URL does not exist (it may be guessed, moved or deleted). Do NOT retry it or guess similar URLs/APIs: run web_search for the topic and web_fetch a URL taken from the results.'
                : 'Try a different result from web_search for the same information.') +
          (String(r.text || '').trim().length > 50 ? '\n\nPartial content seen:\n' + String(r.text).trim().slice(0, Math.min(1500, maxChars)) : '');
      }
      if (r && r.text && (r.text.length > 200 || r.status < 400)) {
        const clean = String(r.text).trim();
        return (r.note ? '[' + r.note + ']\n' : '') + (r.title ? r.title + '\n\n' : '') + clean.slice(0, maxChars) +
          (clean.length > maxChars ? '\n\n[truncated at ' + maxChars + ' chars - refetch with a higher max_chars if needed]' : '');
      }
    } catch (e) { process.stderr.write('smartFetch: ' + e.message + '\n'); }
  }
  try {
    const { body, contentType } = await fetchText(url);
    if (!/text\/|json|xml/i.test(contentType) && contentType !== '')
      return 'Error: unsupported content-type "' + contentType + '" - only text/html/json/xml pages can be fetched.';
    const titleM = body.match(/<title[^>]*>([\s\S]*?)<\/title>/i);
    const text = body
      .replace(/<script[\s\S]*?<\/script>/gi, ' ')
      .replace(/<style[\s\S]*?<\/style>/gi, ' ')
      .replace(/<noscript[\s\S]*?<\/noscript>/gi, ' ')
      .replace(/<[^>]*>/g, ' ');
    const clean = decodeEnt(text).replace(/[ \t]+/g, ' ').replace(/\n\s*\n+/g, '\n').trim();
    const title = titleM ? stripTags(titleM[1]) : '';
    return (title ? title + '\n\n' : '') + clean.slice(0, maxChars) +
      (clean.length > maxChars ? '\n\n[truncated at ' + maxChars + ' chars - refetch with a higher max_chars if needed]' : '');
  } catch (e) {
    return 'Error fetching ' + url + ': ' + e.message;
  }
}

const TOOLS = [
  {
    name: 'web_search',
    description: 'Search the web (Google via the local search daemon) for current online information - news, docs, versions, prices, anything not in your training data. Supports site: and other search operators. Returns ranked titles, URLs, and snippets; follow up with web_fetch for full page content.',
    inputSchema: { type: 'object', properties: { query: { type: 'string', description: 'The search query' }, max_results: { type: 'number', description: 'Number of results 1-10 (default 6)' } }, required: ['query'] },
  },
  {
    name: 'web_fetch',
    description: 'Download a web page by URL and return its readable text content (HTML stripped, up to max_chars). Use after web_search to read a result page in full, or for any known URL.',
    inputSchema: { type: 'object', properties: { url: { type: 'string', description: 'Full http(s) URL' }, max_chars: { type: 'number', description: 'Max characters to return, 500-20000 (default 8000)' } }, required: ['url'] },
  },
];

const send = o => process.stdout.write(JSON.stringify(o) + '\n');

let pending = 0;
async function handle(msg) {
  pending++;
  const { id, method, params } = msg;
  try {
    if (method === 'initialize') return send({ jsonrpc: '2.0', id, result: { protocolVersion: '2024-11-05', capabilities: { tools: {} }, serverInfo: { name: 'websearch', version: '1.0.0' } } });
    if (method === 'ping') return send({ jsonrpc: '2.0', id, result: {} });
    if (method === 'tools/list') return send({ jsonrpc: '2.0', id, result: { tools: TOOLS } });
    if (method === 'tools/call') {
      const name = params && params.name;
      const a = (params && params.arguments) || {};
      let text;
      if (name === 
 'web_search') text = await doSearch(a);
      else if (name === 'web_fetch') text = await doFetch(a);
      else return send({ jsonrpc: '2.0', id, error: { code: -32602, message: 'unknown tool ' + name } });
      return send({ jsonrpc: '2.0', id, result: { content: [{ type: 'text', text }] } });
    }
    if (id !== undefined) send({ jsonrpc: '2.0', id, result: {} });
  } catch (e) {
    if (id !== undefined) send({ jsonrpc: '2.0', id, error: { code: -32000, message: String((e && e.message) || e) } });
  } finally { pending--; }
}

let buf = '';
process.stdin.setEncoding('utf8');
process.stdin.on('data', d => {
  buf += d;
  let nl;
  while ((nl = buf.indexOf('\n')) >= 0) {
    const line = buf.slice(0, nl).trim();
    buf = buf.slice(nl + 1);
    if (!line) continue;
    try { handle(JSON.parse(line)); } catch (e) { process.stderr.write('bad json line: ' + e.message + '\n'); }
  }
});
process.stdin.on('end', () => {
  const w = setInterval(() => { if (pending === 0) { clearInterval(w); process.exit(0); } }, 50);
});
