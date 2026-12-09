# Node CLI argument parsing with util.parseArgs

## When to use
A Node CLI (`bin/tasks.mjs`) that needs flags and positional args without installing commander or yargs. `node:util` `parseArgs` is built in on Node 18.3+ and 20+.

## Files to change
- `bin/tasks.mjs` - replace the argument handling with the code below; it imports `src/core.mjs` for logic.

## Code
```javascript
#!/usr/bin/env node
// bin/tasks.mjs - argument parsing only; logic lives in src/core.mjs.
import { parseArgs } from "node:util";

const HELP = `tasks - keep a list

Usage:
  tasks add <text...>
  tasks list [--done] [--json]
  tasks --version

Options:
  -h, --help      show help
  -V, --version   show version
  --json          print JSON
  --done          only finished tasks
`;

const VERSION = "0.1.0";

export function parseCli(argv) {
  const { values, positionals } = parseArgs({
    args: argv,
    allowPositionals: true,
    strict: true,
    options: {
      help: { type: "boolean", short: "h" },
      version: { type: "boolean", short: "V" },
      json: { type: "boolean" },
      done: { type: "boolean" },
    },
  });
  if (values.help) return { cmd: "help" };
  if (values.version) return { cmd: "version" };
  const [cmd, ...rest] = positionals;
  if (cmd === "add") {
    if (rest.length === 0) throw new Error("add needs text");
    return { cmd: "add", text: rest.join(" ") };
  }
  if (cmd === "list") return { cmd: "list", done: values.done, json: values.json };
  if (cmd === undefined) return { cmd: "help" };
  throw new Error(`unknown command: ${cmd}`);
}

function main() {
  let parsed;
  try {
    parsed = parseCli(process.argv.slice(2));
  } catch (err) {
    console.error(`error: ${err.message}`);
    process.exitCode = 2;
    return;
  }
  if (parsed.cmd === "help") console.log(HELP);
  else if (parsed.cmd === "version") console.log(`tasks ${VERSION}`);
  else console.log(JSON.stringify(parsed));
}

if (import.meta.url === `file://${process.argv[1].replace(/\\/g, "/")}`) main();
```

## Test idea
`node --test` with `parseCli(["add","buy","milk"]).text === "buy milk"`; `parseCli(["--version"]).cmd === "version"`; `parseCli(["bogus"])` throws. `node bin/tasks.mjs --nope` must print an error and exit 2.

## DEMANDS line example
`run: "node bin/tasks.mjs --version"` => `"tasks 0.1.0"`.

## Pitfalls
- `strict: true` (default) throws on unknown flags; catch it and set exit code 2.
- The `import.meta.url` check above is Windows-aware; a plain string compare fails on `C:\` paths.
- Requires Node 18.3+ for `parseArgs`. Check with `node --version` before relying on it.
