# research/ — the artifact store

This directory **stores artifacts; it does not plan work**.
[TASKS.md](../TASKS.md) alone defines tasks, their reading pairings, their
order, their outcomes, and their status.

## What lives here

One module directory per task that has actually begun, containing some of:

- one primary readable report (the task's answer, in plain language);
- the implementation scripts that produced it;
- tests;
- compact derived outputs (`outputs/`);
- specifications and manifests, where the task produces a contract rather
  than an analysis.

Category folders (`01_Foundation/` … `05_Prediction_Markets/`) mirror the
reading folders at the repository root and exist purely to group task
modules by the reading they pair with.

## What does not live here

PDFs and reading material (repository-root numbered folders), raw datasets
(outside the repository entirely), production v10 code (read-only, outside),
and any duplicate roadmap, milestone list, or status tracker — status lives
in TASKS.md only.

## Rules

- Task directories are created **only when work begins**; no empty
  placeholder directories for planned modules.
- Existing audited paths are never moved, renamed, or rewritten outside
  their own audited revision cycles.
- Integration and forward-validation work (TASKS rows 16–17) will receive
  locations when those tasks begin — they are synthesis tasks, not
  paper-specific modules.
