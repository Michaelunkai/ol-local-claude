# CSV export with safe quoting and browser download

## When to use
A "Export CSV" button that downloads the current list. Values with commas, quotes or newlines must not break the file, and spreadsheet apps must not run formulas from cells.

## Files to change
- `csv.mjs` (new) - paste the code below.
- `app.js` - `document.querySelector("#export").onclick = () => downloadCsv("items.csv", rows);`

## Code
```javascript
// csv.mjs - RFC 4180 quoting plus formula-injection guard for spreadsheets.
export function toCsv(rows, headers) {
  const esc = (v) => {
    let s = v === null || v === undefined ? "" : String(v);
    if (/^[=+\-@\t\r]/.test(s)) s = "'" + s; // stop Excel/Sheets running =FORMULA()
    return /[",\r\n]/.test(s) ? `"${s.replace(/"/g, '""')}"` : s;
  };
  const lines = [headers.map(esc).join(",")];
  for (const row of rows) lines.push(headers.map((h) => esc(row[h])).join(","));
  return lines.join("\r\n") + "\r\n";
}

export function downloadCsv(filename, rows, headers = Object.keys(rows[0] || {})) {
  const blob = new Blob(["﻿" + toCsv(rows, headers)], { type: "text/csv;charset=utf-8" });
  const url = URL.createObjectURL(blob);
  const a = document.createElement("a");
  a.href = url;
  a.download = filename;
  document.body.appendChild(a);
  a.click();
  a.remove();
  setTimeout(() => URL.revokeObjectURL(url), 1000);
}
```

## Test idea
`toCsv([{a:'x,y', b:'say "hi"'}], ['a','b'])` must give `"a,b\r\n\"x,y\",\"say \"\"hi\"\"\"\r\n"`. `toCsv([{a:'=1+1'}], ['a'])` must start the value with `'`.

## DEMANDS line example
`run: "node -e \"import('./csv.mjs').then(m=>process.stdout.write(m.toCsv([{a:'x,y'}],['a'])))\""` => `"x,y"` quoted in the output.

## Pitfalls
- The BOM (`﻿`) makes Excel read UTF-8 correctly; drop it only if the consumer is a script.
- Revoke the object URL after a delay, not immediately, or some browsers cancel the download.
- Browsers may block downloads triggered without a user click; call `downloadCsv` from a click handler.
