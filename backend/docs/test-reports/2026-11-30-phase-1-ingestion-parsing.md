# Test Report — Phase 1: ingestion parsing + figures
Date: 2026-11-30 01:22 · Commit: f50b5d8 + uncommitted Phase 1 changes · Verdict: ⚠️ PASS WITH GAPS

## Summary
| Check | Result | Details |
|---|---|---|
| compile | ✅ | 0.1 s |
| imports | ✅ | `src.app`, `src.database.models`, `src.ingestion` |
| pytest | ✅ 31 passed, 0 failed, 0 errors, 0 skipped | 3.7 s (unit + integration on `yoga_test`) |
| migrations | ✅ | upgrade → downgrade → upgrade on `yoga_test` |
| drift | ✅ | `alembic check`: no new upgrade operations |
| boot | ✅ | uvicorn started, `/api/v1/health/ready` → 200 |

## Feature checks
- `python -m src.ingestion.cli parse data/` → 72/72 files, 0 failures, 204 pages, 232 figures, 733 labels,
  87 captions, 91 figures without labels, 3 warnings, 26.5 s, peak RSS 276.5 MB.
- Vrksasana p.46 main figure → 13 labels, matching the 13 names printed in the book
  (`Psoas major … Tibialis anterior, Soleus`).
- Label leakage: for every document, no figure label string appears as a ≤ 9.5 pt line in that document's
  body text → 0 occurrences.
- Visual QA (manual, earlier in the session): 12 random crops (6 with labels, 6 without) — no clipped
  labels, no neighbouring text; the 6 label-less figures genuinely have no labels.

## Failures
None.

## Coverage gaps
- **Real-PDF behaviour is verified by the feature checks above, not by pytest.** The source PDFs are
  copyrighted and not in the repo; pytest uses a generated fixture PDF and synthetic layouts.
- **3 intro captions unattached** ("Figure 1.12", "1.16", "2.15"): they stay in the body text with a
  warning. Not covered by a test; to be revisited if the intro chapter matters for retrieval.
- **7 pt footnotes** remain in body text as `small_dark`; their handling is a Phase 2 decision.
- **Blue-stroked frames** (fix made during this phase) have no dedicated unit test yet.
- **Rendering masks** are checked visually only; no pixel-level test asserts that foreign text is hidden.

## New / changed tests
- `tests/fixtures/make_pdf.py` — hand-written fixture PDF generator (new)
- `tests/unit/test_ingestion_geometry_layout.py` — bbox math, word→line grouping, manifest, role enum (new, 11 tests)
- `tests/unit/test_ingestion_figures.py` — leader ownership, label merging, reading order, caption blocks,
  free/framed figure detection, tiny-image filter (new, 10 tests)
- `tests/integration/test_ingestion_parse.py` — end-to-end parse, content-addressed idempotent PNGs,
  CLI report (new, 3 tests)
