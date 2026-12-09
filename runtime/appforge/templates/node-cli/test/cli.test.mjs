import { test } from 'node:test';
import assert from 'node:assert/strict';
import { spawnSync } from 'node:child_process';
import { mkdtempSync } from 'node:fs';
import { tmpdir } from 'node:os';
import { join, dirname, resolve } from 'node:path';
import { fileURLToPath } from 'node:url';

const bin = resolve(dirname(fileURLToPath(import.meta.url)), '..', 'bin', 'cli.mjs');

function cli(args, dataFile) {
  const r = spawnSync(process.execPath, [bin, ...args], {
    env: { ...process.env, APP_DATA_FILE: dataFile },
    encoding: 'utf8',
  });
  return { code: r.status, out: r.stdout, err: r.stderr };
}

const tmpFile = () => join(mkdtempSync(join(tmpdir(), 'cli-')), 'data.json');

test('help prints usage and exits 0', () => {
  const r = cli(['--help'], tmpFile());
  assert.equal(r.code, 0);
  assert.match(r.out, /Usage:/);
});

test('add then list shows the item', () => {
  const f = tmpFile();
  const add = cli(['add', 'milk'], f);
  assert.equal(add.code, 0);
  assert.match(add.out, /Added #1: milk/);
  const list = cli(['list'], f);
  assert.match(list.out, /1\. \[ \] milk/);
});

test('done marks an item and list reflects it', () => {
  const f = tmpFile();
  cli(['add', 'bread'], f);
  const done = cli(['done', '1'], f);
  assert.equal(done.code, 0);
  assert.match(cli(['list'], f).out, /\[x\] bread/);
});

test('unknown command exits 2 with a hint', () => {
  const r = cli(['explode'], tmpFile());
  assert.equal(r.code, 2);
  assert.match(r.err, /Unknown command "explode"/);
});

test('done with a bad id exits 1 with an error message', () => {
  const r = cli(['done', '42'], tmpFile());
  assert.equal(r.code, 1);
  assert.match(r.err, /No item with id 42/);
});
