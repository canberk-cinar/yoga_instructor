---
name: knowledge-book
description: Maintain the project's study "knowledge book" in backend/docs/knowledge-book/ — a textbook-style record of every piece of code added to the yoga_instructor backend and WHY it was written that way. Use this after finishing any implementation step in this repo (a new module, a migration, a phase task, a bug fix, a refactor), and whenever the user asks to "update the book", "document what you did", "explain the code you added", or wants to study/learn the logic behind the work. If code changed and the book was not updated, this skill applies.
---

# Knowledge Book

The user is learning from this project. They read the knowledge book like course material to understand
**which code was added, why, and how the pieces fit together** — not just what exists today. Code tells
them *what*; the book has to tell them *why* and *how to think about it*. Write for a motivated developer
who did not watch you work.

## Where it lives

```
backend/docs/knowledge-book/
├── README.md                    # index: chapter list + one-line summary each + "how to read this book"
├── 00-skeleton.md               # one chapter per phase of backend/plan.md
├── 01-ingestion-parsing.md
├── 02-...
└── glossary.md                  # terms introduced across chapters (FTS, uuid5, bbox, RRF, ...)
```

- One chapter per phase in `backend/plan.md`. File name: `NN-short-slug.md` (NN = phase number).
- A phase spanning several sessions keeps **one** chapter; append new sections rather than starting new files.
- Language: **Turkish** — the user's explicit choice for this book (an exception to the repo's English-only
  rule). Quoted code stays exactly as in the repo (English comments); file names, headings of code
  identifiers and technical terms may stay English where that is clearer (e.g. "bbox", "leader line").

## When to write

After each completed step — before telling the user the work is done. Small steps get a short section;
a finished phase gets a closing "Phase recap". Do not batch several phases into one late write-up: the
reasoning is freshest right after the work.

## Chapter structure

Use this skeleton for each chapter (sections can grow over several steps):

```markdown
# Phase N — <title>

> Status: in progress | done · Last updated: YYYY-MM-DD · Plan: backend/plan.md#phase-n

## 1. The problem
What we needed and why the obvious approach fails. Include the concrete evidence that drove
the design (measurements, a page that broke the naive approach, numbers).

## 2. Key concepts
Short explanations of ideas the reader needs first (e.g. "PDF coordinates", "async session").
Add new terms to glossary.md too.

## 3. What we built, step by step
### 3.x <step name>
**Files:** `path/to/file.py` (new) · `other.py` (changed)
**Code:**
```python
# the essential excerpt — not the whole file; 5–40 lines that carry the idea
```
**Why it looks like this:** the reasoning, line by line where it matters.
**Alternatives we rejected:** option → why not (license, RAM, complexity, correctness).
**Gotchas:** traps hit while building it.

## 4. How to verify it yourself
Exact commands to run and what output to expect.

## 5. Exercises
3–5 questions or small tasks that test understanding (with short answers in a <details> block).

## 6. Phase recap (when the phase closes)
What exists now, what was deferred, and how this phase feeds the next one.
```

## Writing guidance

- **Quote real code from the repo**, copied from the file as it is now, with the file path. Do not
  invent illustrative code that differs from the repo — the reader will compare them.
- **Explain decisions, not syntax.** "`expire_on_commit=False` because the service returns ORM objects
  after commit and an async session cannot lazy-load" beats "this sets expire_on_commit to False".
- **Show the evidence.** If a decision came from a measurement or a surprising PDF structure, show the
  numbers or the snippet of output that proved it.
- **Connect the layers.** End each step with one or two sentences on where it is used next.
- **Mermaid diagrams** are welcome when a flow or data shape is easier to see than to read.
- Keep the README index current: chapter title, status, one-line summary.
- After writing, tell the user in one line which chapter/sections were added.

## Backfilling

If a chapter for an already-finished phase is missing (e.g. Phase 0 before this skill existed), write
it from the repo and git history before or alongside the current chapter.
