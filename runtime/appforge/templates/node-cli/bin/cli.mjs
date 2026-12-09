#!/usr/bin/env node
// __APP_NAME__ CLI entry point. Logic lives in src/core.mjs; this file only parses args and prints.
import { parseArgs } from 'node:util';
import { homedir } from 'node:os';
import { join, resolve } from 'node:path';
import { addItem, formatList, markDone, readStore, writeStore } from '../src/core.mjs';

const HELP = `__APP_NAME__ - keep a simple list of items.

Usage:
  __APP_SLUG__ add <text>     Add an item
  __APP_SLUG__ list           Show all items
  __APP_SLUG__ done <id>      Mark an item as done
  __APP_SLUG__ help           Show this help

Options:
  --file <path>   Data file (default: $APP_DATA_FILE or ~/.__APP_SLUG__/data.json)
`;

function dataFile(explicit) {
  return resolve(explicit || process.env.APP_DATA_FILE || join(homedir(), '.__APP_SLUG__', 'data.json'));
}

function main(argv) {
  let parsed;
  try {
    parsed = parseArgs({
      args: argv,
      allowPositionals: true,
      strict: true,
      options: {
        file: { type: 'string' },
        help: { type: 'boolean', short: 'h' },
      },
    });
  } catch (e) {
    console.error(`Error: ${e.message}`);
    console.error(HELP);
    return 2;
  }
  const { values, positionals } = parsed;
  const [cmd, ...rest] = positionals;
  if (values.help || !cmd || cmd === 'help') {
    console.log(HELP);
    return 0;
  }
  const file = dataFile(values.file);
  try {
    if (cmd === 'add') {
      const { store, item } = addItem(readStore(file), rest.join(' '));
      writeStore(file, store);
      console.log(`Added #${item.id}: ${item.text}`);
      return 0;
    }
    if (cmd === 'list') {
      console.log(formatList(readStore(file).items));
      return 0;
    }
    if (cmd === 'done') {
      const { store, item } = markDone(readStore(file), rest[0]);
      writeStore(file, store);
      console.log(`Done #${item.id}: ${item.text}`);
      return 0;
    }
    console.error(`Unknown command "${cmd}". Run: __APP_SLUG__ help`);
    return 2;
  } catch (e) {
    console.error(`Error: ${e.message}`);
    return 1;
  }
}

process.exitCode = main(process.argv.slice(2));
