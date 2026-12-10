# ool/ol history findings (team run 930008509432)

Status legend: **applied** = present in runtime/ and passing tests. **candidate, not yet in runtime/** = staged only in docs/candidates/ or the scratchpad; leader decides.

Sources read: headings/first lines of report files under scratchpad sub/, sub2/ and sub3/. sub3/ is empty (no reports). Full reports were not re-read here.

## Failure classes (verified from reports)

1. **Context overflow on local Qwen lane** (sub2/b10/summary.md)
   - Qwen input tokens p50 24.7k, max 32548 vs engine wall 32768 (headroom 220).
   - 10 requests >30k, 0 >32k. One real /compact fired at ~32.5k and succeeded (32.5k -> 23.4k).
   - No real context-exceeded errors in Qwen records. Status: observed, mitigated by compaction. Candidate guard work: a07/a09.
2. **Sub-agent count violations** (a07 subgate)
   - Parent sent N Agent calls where the SUB LAW requires exactly N. Gate text in ol-subgate.cjs.
   - Status: **candidate, not yet in runtime/** (docs/candidates/ol-subgate.cjs; test in tests/ol-regression/ol-subgate.test.cjs passes against the candidate).
3. **Windows path handling in PowerShell commands** (b07 guards)
   - POSIX drive paths (/f/x) inside `powershell -Command` strings do not resolve. Fix rewrites to F:/x.
   - Status: **candidate, not yet in runtime/** (docs/candidates/guards.cjs; tests/ol-regression/guards.test.cjs passes).
4. **Tool-call shape / fuzz gaps** (a08)
   - toolcall-fuzz.cjs and toolcall-fix.cjs stress tool_use payloads. Fuzz script has hard-coded scratchpad and aireb-tools paths; not portable.
   - Status: **candidate, not yet in runtime/**. Not run in this session.
5. **Thinking-conflict and trim rules** (b06 gap tests)
   - slimText, trimCtx and the thinking-conflict rule are checked against the live shim source.
   - Status: **applied** (runtime/ol-shim.cjs contains slimText/trimCtx; tests/ol-regression/ol-gap.test.cjs passes).
6. **Web / ToolSearch / slow failure** (sub2/b08)
   - 0 olweb calls from local models. websearch calls: 18, all is_error=false.
   - ToolSearch loads are batches of 2-6 names. Risk: model calls a tool it has not loaded.
   - gh 404 hits: 9, none from websearch tools.
   - fetchText timeout 12000 ms; search failure returns after all engines error.
   - Status: informational. websearch-mcp.mjs already returns "do not retry" on dead links (applied).
7. **Memory pressure on llama** (sub/a13)
   - llama-server private 31.4 GB, working set 9.8 GB. ~21 GB paged out. Memory Compression WS 21.5 GB.
   - Status: observation only; no fix proposed in runtime.
8. **Speculative decoding not possible** (sub/a15)
   - GGUF has no nextn_predict_layers / MTP tensors. Draft-MTP impossible with this file; ngram only.
   - Status: observation only.
9. **OS / CPU tuning** (sub/a05, sub/a16)
   - Power plan already High Performance; SMT off; single CCD with 96 MB L3.
   - Status: read-only proposals, no changes applied.
10. **Per-request payload size** (sub/a09)
    - Sizes only (ol-shim-lastreq.json). Proposal for a fixed per-request payload budget.
    - Status: **candidate, not yet in runtime/**.
11. **Shim/guard syntax checks** (sub/a20)
    - Verify run: TOTAL PASS=12 FAIL=0 SKIP=18 (node --check gates; .py/.diff skipped).
    - Status: passing check, no runtime change.

## Candidate fixes (NOT in runtime/)

| Candidate | Location | Test | Runtime state |
|---|---|---|---|
| ol-subgate.cjs | docs/candidates/ | tests/ol-regression/ol-subgate.test.cjs | candidate, not yet in runtime/ |
| guards.cjs | docs/candidates/ | tests/ol-regression/guards.test.cjs | candidate, not yet in runtime/ |
| toolcall-fix.cjs | docs/candidates/ | none (fuzz only) | candidate, not yet in runtime/ |
| toolcall-fuzz.cjs | docs/candidates/ | self-run, not executed | candidate tooling |
| a07 changes (Get-Ool4CmdLineOnPort) | scratchpad sub/a07 | none | candidate, not yet in runtime/ |
| a09 payload proposal | scratchpad sub/a09 | none | candidate, not yet in runtime/ |

## Applied (verified)

- runtime/ol-shim.cjs: slimText / trimCtx / thinking-conflict rule. Verified by tests/ol-regression/ol-gap.test.cjs (passes against runtime path).
- websearch-mcp.mjs dead-link guard (sub2/b08).

## Test status

- `node --test tests/ol-regression/` from repo root: 25 tests, 25 pass, 0 fail.
- Candidate tests import from docs/candidates/ by relative path; they test candidate code, not live code.

## Open items for leader

- Decide which candidates in docs/candidates/ go into runtime/ (only after verification on this machine and live apply to F:/backup/AI/aireb-tools).
- toolcall-fuzz.cjs needs path parameterisation before it can run from the repo.
- sub3/ has no reports; coverage gap for that lane.
