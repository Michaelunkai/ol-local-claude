// __APP_NAME__ - REST API + web UI served with node:http (zero dependencies).
// Routes: GET /health, GET / (UI), GET|POST /api/items, DELETE /api/items/:id
// Env: PORT (default 3000), HOST (default 127.0.0.1), DATA_FILE (JSON storage file).
import http from 'node:http';
import fs from 'node:fs';
import os from 'node:os';
import path from 'node:path';
import { fileURLToPath, pathToFileURL } from 'node:url';

const HERE = path.dirname(fileURLToPath(import.meta.url));
const PUBLIC_DIR = path.join(HERE, '..', 'public');
const MAX_BODY_BYTES = 1024 * 1024;
const MAX_TITLE_LENGTH = 200;
const CORS = {
  'Access-Control-Allow-Origin': '*',
  'Access-Control-Allow-Methods': 'GET, POST, DELETE, OPTIONS',
  'Access-Control-Allow-Headers': 'Content-Type',
};

export function defaultDataFile() {
  return process.env.DATA_FILE || path.join(os.homedir(), '.__APP_SLUG__', 'items.json');
}

// Missing file = empty list. Corrupt file = throw (answered as 500) so data is never silently wiped.
export function loadItems(file) {
  try {
    const data = JSON.parse(fs.readFileSync(file, 'utf8'));
    return Array.isArray(data) ? data : [];
  } catch (err) {
    if (err.code === 'ENOENT') return [];
    throw err;
  }
}

export function saveItems(file, items) {
  fs.mkdirSync(path.dirname(file), { recursive: true });
  const tmp = `${file}.tmp`;
  fs.writeFileSync(tmp, JSON.stringify(items, null, 2));
  fs.renameSync(tmp, file);
}

function httpError(status, message) {
  const err = new Error(message);
  err.status = status;
  return err;
}

function send(res, status, body, type = 'application/json; charset=utf-8') {
  const payload = typeof body === 'string' ? body : JSON.stringify(body);
  res.writeHead(status, { ...CORS, 'Content-Type': type, 'Content-Length': Buffer.byteLength(payload) });
  res.end(payload);
}

function readBody(req) {
  return new Promise((resolve, reject) => {
    const chunks = [];
    let size = 0;
    let tooLarge = false;
    req.on('data', (chunk) => {
      size += chunk.length;
      if (size > MAX_BODY_BYTES) tooLarge = true;
      else chunks.push(chunk);
    });
    req.on('end', () => {
      if (tooLarge) reject(httpError(413, 'request body too large (max 1 MB)'));
      else resolve(Buffer.concat(chunks).toString('utf8'));
    });
    req.on('error', reject);
  });
}

async function createItem(req, res, dataFile) {
  const raw = await readBody(req);
  let body;
  try {
    body = JSON.parse(raw);
  } catch {
    throw httpError(400, 'body must be valid JSON, example: {"title":"Milk"}');
  }
  const title = body && typeof body === 'object' ? body.title : undefined;
  if (typeof title !== 'string' || !title.trim()) {
    throw httpError(422, 'title is required: a non-empty string, example: {"title":"Milk"}');
  }
  if (title.trim().length > MAX_TITLE_LENGTH) {
    throw httpError(422, `title is too long (max ${MAX_TITLE_LENGTH} characters)`);
  }
  const items = loadItems(dataFile);
  const id = items.reduce((max, it) => Math.max(max, Number(it.id) || 0), 0) + 1;
  const item = { id, title: title.trim(), createdAt: new Date().toISOString() };
  items.push(item);
  saveItems(dataFile, items);
  send(res, 201, item);
}

function deleteItem(res, dataFile, id) {
  const items = loadItems(dataFile);
  const kept = items.filter((it) => it.id !== id);
  if (kept.length === items.length) throw httpError(404, `no item with id ${id}`);
  saveItems(dataFile, kept);
  res.writeHead(204, CORS);
  res.end();
}

async function route(req, res, dataFile) {
  const url = new URL(req.url, 'http://localhost');
  const p = url.pathname.replace(/\/+$/, '') || '/';

  if (req.method === 'OPTIONS') {
    res.writeHead(204, CORS);
    res.end();
    return;
  }
  if (p === '/health') {
    if (req.method !== 'GET') throw httpError(405, 'use GET for /health');
    send(res, 200, { status: 'ok', uptime: Math.round(process.uptime()) });
    return;
  }
  if (p === '/' || p === '/index.html') {
    if (req.method !== 'GET') throw httpError(405, 'use GET for the UI');
    send(res, 200, fs.readFileSync(path.join(PUBLIC_DIR, 'index.html'), 'utf8'), 'text/html; charset=utf-8');
    return;
  }
  if (p === '/api/items') {
    if (req.method === 'GET') return send(res, 200, loadItems(dataFile));
    if (req.method === 'POST') return createItem(req, res, dataFile);
    throw httpError(405, 'use GET or POST for /api/items');
  }
  const match = /^\/api\/items\/(\d+)$/.exec(p);
  if (match) {
    if (req.method !== 'DELETE') throw httpError(405, 'use DELETE for /api/items/:id');
    return deleteItem(res, dataFile, Number(match[1]));
  }
  throw httpError(404, `no route for ${req.method} ${p}`);
}

export function createServer(dataFile = defaultDataFile()) {
  return http.createServer(async (req, res) => {
    try {
      await route(req, res, dataFile);
    } catch (err) {
      const status = err.status || 500;
      if (status === 500) console.error(err);
      if (res.headersSent) res.end();
      else send(res, status, { error: status === 500 ? 'internal server error' : err.message });
    }
  });
}

// Resolves { server, port } once listening. Pass port 0 to get any free port (used by tests).
export function start(port = Number(process.env.PORT) || 3000, dataFile = defaultDataFile()) {
  return new Promise((resolve, reject) => {
    const server = createServer(dataFile);
    server.once('error', reject);
    server.listen(port, process.env.HOST || '127.0.0.1', () => {
      resolve({ server, port: server.address().port });
    });
  });
}

// CLI start: `node src/server.mjs` (only when this file is the entry point, not when imported).
if (process.argv[1] && import.meta.url === pathToFileURL(path.resolve(process.argv[1])).href) {
  const dataFile = defaultDataFile();
  start(Number(process.env.PORT) || 3000, dataFile)
    .then(({ port }) => console.log(`__APP_NAME__ listening on http://127.0.0.1:${port} (data: ${dataFile})`))
    .catch((err) => {
      console.error(`Error: could not start the server: ${err.message}`);
      process.exit(1);
    });
}
