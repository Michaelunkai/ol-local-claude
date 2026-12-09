# CSV and JSON import/export for a CLI

## When to use
`tool export out.csv` and `tool import in.json` (or the reverse) with a stable column order and clear errors for a bad file.

## Files to change
- `__APP_IDENT__/io_formats.py` (new) - paste the code below.

## Code
```python
from __future__ import annotations

import csv
import json
from pathlib import Path

FIELDS = ["id", "text", "done"]


def write_rows(path: Path, rows: list[dict]) -> int:
    if path.suffix.lower() == ".json":
        path.write_text(json.dumps(rows, indent=2, ensure_ascii=False), encoding="utf-8")
    else:
        with path.open("w", newline="", encoding="utf-8") as fh:
            writer = csv.DictWriter(fh, fieldnames=FIELDS, extrasaction="ignore")
            writer.writeheader()
            for row in rows:
                writer.writerow(row)
    return len(rows)


def read_rows(path: Path) -> list[dict]:
    if path.suffix.lower() == ".json":
        data = json.loads(path.read_text(encoding="utf-8"))
        if not isinstance(data, list):
            raise ValueError("JSON must be a list of objects")
        rows = data
    else:
        with path.open("r", newline="", encoding="utf-8-sig") as fh:  # BOM-safe for Excel exports
            rows = list(csv.DictReader(fh))
    clean = []
    for i, row in enumerate(rows, start=1):
        if not str(row.get("text", "")).strip():
            raise ValueError(f"row {i}: 'text' is empty")
        clean.append({"id": int(row.get("id") or i), "text": str(row["text"]).strip(),
                      "done": str(row.get("done", "")).lower() in {"1", "true", "yes"}})
    return clean


if __name__ == "__main__":
    import tempfile
    d = Path(tempfile.mkdtemp())
    write_rows(d / "a.csv", [{"id": 1, "text": "milk, eggs", "done": False}])
    print(read_rows(d / "a.csv"))
```

## Test idea
Round-trip: `write_rows(p, rows)` then `read_rows(p) == rows` for both `.csv` and `.json`. A CSV with a blank `text` must raise `ValueError` naming the row.

## DEMANDS line example
`run: "python -m tasks export out.csv"` then `file: "out.csv"` and `out: "milk, eggs"` (quoted in the file).

## Pitfalls
- Open CSV with `newline=""` on both read and write, or Windows adds blank lines.
- Use `utf-8-sig` on read so a BOM from Excel does not corrupt the first header name.
- Validate imported types; `int("abc")` should be a clean error, not a traceback.
