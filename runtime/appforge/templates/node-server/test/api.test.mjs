import { test, before, after } from 'node:test';
import assert from 'node:assert/strict';
import fs from 'node:fs';
import os from 'node:os';
import path from 'node:path';
import { start } from '../src/server.mjs';

let server;
let base;
let dir;

before(async () => {
  dir = fs.mkdtempSync(path.join(os.tmpdir(), '__APP_SLUG__-test-'));
  const started = await start(0, path.join(dir, 'items.json'));
  server = started.server;
  base = `http://127.0.0.1:${started.port}`;
});

after(async () => {
  server.closeAllConnections();
  await new Promise((resolve) => server.close(resolve));
  fs.rmSync(dir, { recursive: true, force: true });
});

async function call(method, route, { json, raw } = {}) {
  const headers = {};
  let body;
  if (raw !== undefined) { body = raw; headers['Content-Type'] = 'application/json'; }
  else if (json !== undefined) { body = JSON.stringify(json); headers['Content-Type'] = 'application/json'; }
  const res = await fetch(base + route, { method, headers, body });
  const text = await res.text();
  let data = null;
  try { data = JSON.parse(text); } catch { /* not JSON */ }
  return { status: res.status, data, text, headers: res.headers };
}

test('GET /health returns 200 with status ok', async () => {
  const r = await call('GET', '/health');
  assert.equal(r.status, 200);
  assert.equal(r.data.status, 'ok');
});

test('POST /api/items creates an item (201) and GET lists it', async () => {
  const created = await call('POST', '/api/items', { json: { title: 'Milk' } });
  assert.equal(created.status, 201);
  assert.equal(created.data.title, 'Milk');
  assert.ok(Number.isInteger(created.data.id));
  const list = await call('GET', '/api/items');
  assert.equal(list.status, 200);
  assert.ok(list.data.some((it) => it.title === 'Milk'));
});

test('POST /api/items rejects a missing title with 422', async () => {
  const r = await call('POST', '/api/items', { json: { name: 'Bread' } });
  assert.equal(r.status, 422);
  assert.match(r.data.error, /title is required/);
});

test('POST /api/items rejects invalid JSON with 400', async () => {
  const r = await call('POST', '/api/items', { raw: '{not json' });
  assert.equal(r.status, 400);
  assert.match(r.data.error, /valid JSON/);
});

test('DELETE /api/items/:id removes the item (204), unknown id gives 404', async () => {
  const created = await call('POST', '/api/items', { json: { title: 'Eggs' } });
  const gone = await call('DELETE', `/api/items/${created.data.id}`);
  assert.equal(gone.status, 204);
  const list = await call('GET', '/api/items');
  assert.ok(!list.data.some((it) => it.id === created.data.id));
  const missing = await call('DELETE', `/api/items/${created.data.id}`);
  assert.equal(missing.status, 404);
});

test('unknown route gives 404 and wrong method gives 405', async () => {
  const notFound = await call('GET', '/nope');
  assert.equal(notFound.status, 404);
  const wrongMethod = await call('DELETE', '/health');
  assert.equal(wrongMethod.status, 405);
});

test('GET / serves the HTML UI with CORS header on API responses', async () => {
  const page = await call('GET', '/');
  assert.equal(page.status, 200);
  assert.match(page.headers.get('content-type'), /text\/html/);
  assert.match(page.text, /<title>/);
  const api = await call('GET', '/api/items');
  assert.equal(api.headers.get('access-control-allow-origin'), '*');
});
