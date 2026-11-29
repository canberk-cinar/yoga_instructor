---
name: test-report
description: Run the yoga_instructor backend's full verification suite (pytest unit + integration, Alembic migration round-trip and drift check, import/compile check, app boot smoke test) and present a structured test report. Use this at the end of every implementation step or phase in this repo, before saying work is done, and whenever the user asks to "test it", "run the tests", "give me a test report", "did everything pass?", or "verify the code". If code in backend/ changed and no report was produced yet, this skill applies.
---

# Test Report

The user wants proof, not assurances: after each piece of work, run the checks, then show what passed,
what failed, and what was *not* covered. A report that hides a skipped check is worse than no report.

## 1. Run the checks

Run the bundled script from the repo root:

```bash
bash .claude/skills/test-report/scripts/run_checks.sh
```

It runs, in order, and never stops early (each step's result is recorded):

| Step | Command | What it proves |
|---|---|---|
| compile | `python -m compileall -q src tests migrations` | No syntax errors anywhere |
| imports | `python -c "import src.app; ..."` | App and models import cleanly |
| pytest | `pytest -q -rA --junitxml=...` | Unit + integration tests (uses the `yoga_test` DB) |
| migrations | `alembic upgrade head` → `downgrade base` → `upgrade head` on `yoga_test` | Migrations are reversible |
| drift | `alembic check` | ORM models and migrations agree |
| boot | start uvicorn on a free port, GET `/api/v1/health/ready`, stop it | The real app starts and reaches the DB |

Raw logs land in `backend/docs/test-reports/raw/<timestamp>/` (gitignored; the script keeps only the last 5
runs). The script ends with a plain-text summary block and exits non-zero if any step failed.

If the script itself cannot run (e.g. Postgres is down), report that as a failed check with the error —
do not silently fall back to running a subset.

## 2. Add task-specific checks

The script covers generic health. Also run whatever proves *this step's* feature works — e.g. a dry-run
of the ingestion CLI on two PDFs, a `psql` count query, a curl to a new endpoint. List each one in the
report under "Feature checks" with the exact command and the key output.

## 3. Write the report

Save to `backend/docs/test-reports/YYYY-MM-DD-<phase-or-topic>.md` (English, repo rule) using:

```markdown
# Test Report — <phase / topic>
Date: YYYY-MM-DD HH:MM · Commit: <short sha or "uncommitted"> · Verdict: ✅ PASS | ❌ FAIL | ⚠️ PASS WITH GAPS

## Summary
| Check | Result | Details |
|---|---|---|
| compile | ✅ | |
| pytest | ✅ 12 passed, 0 failed, 0 skipped | 1.4 s |
| ... | | |

## Feature checks
- `<command>` → <key result>

## Failures
For each failure: test/check name, the assertion or error (short excerpt), likely cause, proposed fix.
"None" if none.

## Coverage gaps
What this step changed that no test exercises yet, and why (e.g. needs real PDFs, deferred to Phase N).

## New / changed tests
List the test files and test names added in this step.
```

Verdict rules: any failed check → ❌ FAIL. All green but known untested behaviour → ⚠️ PASS WITH GAPS.
Only ✅ PASS when everything ran and nothing important is uncovered.

## 4. Present it

In chat (Turkish, as the user speaks Turkish): the verdict, the summary table, any failures with the
proposed fix, and the report file path. Keep it short; the file holds the detail.

Never mark a failed or skipped check as passed, and never edit tests just to make them green — if a
test is wrong, say so and explain the change.
