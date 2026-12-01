---
name: python-test-failure-reporting
description: Use when python -m unittest output is truncated, failures are hidden behind FAILED summary, or you need the actual traceback for a broken test.
status: kept
---

# Read unittest failures without truncation

**Trigger:** `bash_tool` truncates at 50 KB or 2000 lines so the `FAIL:` / `ERROR:` tracebacks fall off the end and you only see `FAILED (failures=N)`.

## Lesson

Don't fight the bash tool's truncation with bigger greps. Two reliable ways to get the full traceback:

1. **Single write to a scratch file via codemode, then read it:**

```js
// @options: {"max_output_tokens": 8000}
const args = { command: "cd \"/var/home/ki/Documents/Playground Projects/Spitch\" && python3 -m unittest discover -s tests -v 2>&1", timeout: 30 };
const res = await tools.bash(args);
let out = res.output;
if (res.truncated) {
  // full_output_path exists on truncation
  out = await tools.read({ path: res.full_output_path });
  // or read the file directly if stdout capture missed it
}
console.log(out.slice(-12000));
```

2. **Structured parsing in codemode:** run the suite once into a file, then parse only FAIL/ERROR blocks:

```js
const res = await tools.bash({ command: "cd \"/path/to/project\" && python3 -m unittest discover -s tests -v > /tmp/u.txt 2>&1; cat /tmp/u.txt", timeout: 60 });
let out = res.output;
// Split by FAIL:/ERROR: blocks and print last 50 lines of each
let blocks = out.split(/(?=^(?:FAIL|ERROR): )/m);
for (const b of blocks) { if (b.startsWith("FAIL:") || b.startsWith("ERROR:")) console.log(b.slice(0, 6000)); }
```

Key facts:

- Every `bash_tool` call returns `full_output_path` when truncated — read that path with `read_tool` to get the whole log.
- `python3 -m unittest discover -s tests -v 2>&1 | head` loses failures at the tail. Always capture to a file first (`> /tmp/u.txt 2>&1`) then grep/slice that file.
- For one flaky test: `python3 -m unittest tests.test_scaffold.ScaffoldTests.test_result_line_has_bottom_inset -v` gives a short traceback with no truncation.
- `codemode_tool` itself also handles `Promise.allSettled` to run many one-test checks in parallel when several tests fail.

## Verify

After fixing, run `python3 -m unittest discover -s tests` (non-verbose) — should show `OK`. If failures remain, re-run the targeted test and paste its traceback into the response or a local probe file.
