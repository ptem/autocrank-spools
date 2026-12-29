# autocrank-spools: Agent Instructions

This repository owns `.spool` corpus converters, regression tests, `registry.toml`, and the shared audit gate for `autocrank`.

## Hard rules

1. **Never commit `.spool` binaries, full JSONL dumps, or scraped upstream caches.** Only commit converter code, tests, small editorial `patches.jsonl` overlays, docs, and `registry.toml`. Keep downloaded sources in `cache/<name>/` and built packs in `dist/<name>.spool`.
2. **Fix root causes in converters, never hand-patch SQLite rows.** Add a regression test in `converters/<name>/` for every bug class fixed.
3. **Keep `q-series` in its own workspace repository (`../q-series`).** Only update its entry in `registry.toml` when a fresh `q-series.spool` is packed there.
4. **Check `redistributable` before publishing binaries.** Never upload packs marked `redistributable = false` to public releases or mirrors.

## Required audit gate before updating `registry.toml`

Every new or refreshed `.spool` must pass all 7 checks before updating its hash in `registry.toml`:
1. `./scripts/build.py test <name>` passes.
2. `./scripts/build.py build <name> --determinism` produces identical SHA-256 across two consecutive builds.
3. `./scripts/build.py audit <name> --strict` passes with zero `autocrank spool lint --strict` defects, zero `scan_flags`, zero SQLite/graph errors, and zero KaTeX parse errors across 100% of math spans.
4. Coverage counts reconcile against the upstream source with zero silent drops.
5. At least 30 sampled items (top cited, stratified random, and stress items) are verified verbatim against upstream source material.
6. Commutative diagrams (`xymatrix`/`tikzcd`) and complex formulas render cleanly in a live `autocrank serve` check (`scripts/spool-live-qa.py`).
7. `autocrank search`, `autocrank show`, `autocrank neighbors`, and `autocrank card adopt` work end-to-end on a temporary workspace mounting the rebuilt `.spool`.
