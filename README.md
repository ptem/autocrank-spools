# autocrank-spools

Reproducible corpus converters, regression tests, and shared full-corpus audit tooling for `autocrank` `.spool` reference packs.

Binary `.spool` files and downloaded upstream sources stay out of Git (`dist/` and `cache/` are gitignored). Tracked files are deterministic converters, small editorial `patches.jsonl` overlays, regression tests, the shared audit gate (`lib/audit_spool.py`), and `registry.toml`.

## Repository layout

- `registry.toml`: canonical metadata for all packs (upstream pin, license, `redistributable` flag, SHA-256, `content_hash`, item count).
- `converters/<name>/`: fetcher, converter script, optional `patches.jsonl`, and standalone regression tests for each external corpus (`stacks`, `nlab`, `dlmf`, `kerodon`, `lmfdb`, `symmetricfunctions`, `qseries-modern`, `theorem-search`).
- `../q-series`: remains its own `autocrank` workspace repository (packed via `export_corpus_spool.py`) and is indexed in `registry.toml`.
- `lib/audit_spool.py` and `lib/katex_check.mjs`: shared full-corpus audit gate (`autocrank spool lint --strict`, SQLite/graph/encoding invariants, and 100% real KaTeX parsing via `lib/vendor/katex.min.js`).
- `scripts/build.py` and `scripts/check.sh`: unified build, test, audit, registry verification, and local store installation commands.
- `cache/` and `dist/`: gitignored local upstream scrapes/checkouts and built `.spool` binaries.

## Common commands

```bash
# Inspect registry status against local dist/ and cache/
./scripts/build.py list

# Run all converter tests, verify registry.toml hashes, and run spool lint across dist/
./scripts/check.sh            # converter tests + SQLite + autocrank spool lint --strict
./scripts/check.sh --fast     # skip slow numeric verification in qseries-modern
./scripts/check.sh --full     # add 100% full-corpus Node KaTeX parsing across dist/

# Rebuild a spool deterministically from cache/ into dist/
./scripts/build.py build stacks --determinism
./scripts/build.py audit stacks --strict

# Stage audited dist/*.spool blobs into ~/.local/share/autocrank/spools/blobs/
./scripts/build.py install all
```

---

## Creating a new spool from a source

Follow this workflow whenever you add a new mathematical corpus, textbook, database, or curated literature pack.

### 1. Pick the right architecture and check licensing

Choose between the two spool shapes before writing any code:

- **External-source converter (`converters/<name>/`, `kind = "corpus"`):** Use this when converting an upstream git repository, website, HTML5/LaTeXML build, database dump, or structured API into a `.spool`. Everything lives in this repo.
- **Authored `autocrank` workspace (separate repo, `kind = "cards"` or exported `"corpus"`):** Use this when you are authoring original cards, proofs, and `.evidence/` receipts inside an `autocrank` workspace (like `../q-series`) and packing with `autocrank spool pack` (or a workspace export script). Keep that workspace in its own repo and only index its built SHA-256 in `registry.toml`.

Record the upstream license early. Converter recipes are safe to commit for any source, but set `redistributable = true` in `registry.toml` only when upstream licensing explicitly permits redistributing compiled `.spool` binaries (for example CC BY, CC BY-SA, GFDL, or US Public Domain). Keep uncertain or paper-derived packs at `redistributable = false` (build locally only).

Pick the closest existing converter as a starting template:

| Source type | Starting template in `converters/` |
|---|---|
| LaTeX git checkout with tags/labels | `converters/stacks/` |
| Wiki Markdown + itex2MML / redirects | `converters/nlab/` |
| LaTeXML HTML5 pages + editorial patches | `converters/dlmf/` |
| Tag-indexed HTML + `xymatrix` diagrams | `converters/kerodon/` |
| Structured DB / Postgres / knowls / tables | `converters/lmfdb/` |
| Static HTML/Jekyll catalog with BibTeX | `converters/symmetricfunctions/` |
| Curated literature pack + numeric verification | `converters/qseries-modern/` |
| Hugging Face Parquet dataset + DuckDB join | `converters/theorem-search/` |

### 2. Fetch and cache upstream material politely into `cache/<name>/`

Separate downloading from converting so converter iterations stay fast, offline, and reproducible:

- For Git repositories (Stacks, nLab, `symmetricfunctions.com`), clone into `cache/<name>/` and record the upstream commit SHA or date in `manifest.version` and `manifest.built_at`.
- For websites or APIs (DLMF, Kerodon, LMFDB), write a standalone resumable `converters/<name>/fetch_<name>.py` script with a clear `User-Agent`, polite rate limiting, local response caching under `cache/<name>/`, and validation checks that reject truncated HTML or error pages before caching.
- Never fetch from the network inside the default converter run; read strictly from `cache/<name>/` (allow an optional `--fetch` flag if convenient, as in `convert-kerodon-spool.py`).

### 3. Emit the `autocrank` JSONL interchange stream

Write `converters/<name>/convert-<name>-spool.py` to read from `cache/<name>/` and write one JSON object per line matching `autocrank spool import` (defined in `autocrank/src/spool/import.rs`).

Every line has a `"record"` tag. Supported record types:

1. **`manifest` (required once):**
   ```json
   {"record":"manifest","name":"mycorpus","kind":"corpus","version":"2026-12-29-abc1234","built_at":"2026-12-29T00:00:00Z","cite_key":"mycorpus2026","citation":"Author, Title (License)","bibtex":"@misc{mycorpus2026, author={...}, title={...}, year={2026}}","url_template":"https://example.org/tag/{id}","locator_template":"Tag {id}"}
   ```
   Pin `built_at` to a deterministic upstream commit or snapshot timestamp (never `datetime.now()`), so repeated builds produce identical SHA-256 digests. Escape `&` and `%` inside `bibtex` and omit `@preamble` or `@string` blocks. Supported `url_template` placeholders are `{id}`, `{slug}`, `{slug_url}`, and `{title_url}`.

2. **`scope` (at least `"root"`, plus chapter/section scopes as needed):**
   ```json
   {"record":"scope","scope_id":"root","standing_assumptions":"Unless stated otherwise, $k$ is an algebraically closed field.","defaults":{"natural_numbers":"from_0"},"symbols":[{"stem":"Spec","tex":"\\operatorname{Spec}","typst":"op(\"Spec\")","expanded_tex":"\\operatorname{Spec}","definition":"Prime spectrum of a commutative ring."}]}
   ```
   Attach section-wide standing assumptions to a chapter or section `scope_id` rather than duplicating boilerplate into every item. Keep every `symbols` macro KaTeX-valid, cycle-free, and free of raw TeX primitives (`\def`, `\let`, `\newcommand`, `\expandafter`, `\csname`).

3. **`item` (one per theorem, definition, formula, entry, or table):**
   ```json
   {"record":"item","id":"00A1","slug":"00a1-main-theorem","kind":"theorem","title":"Main Theorem","statement":"Let $X$ be ...","proof":"By [[@self/00A0|Lemma 1]], ...","notes":"Optional context or caveats.","scope_id":"ch01","locator":"Theorem 1.2.3","aliases":["Theorem 1.2.3","Main Theorem"],"state":"adopted","exported":true}
   ```
   Guidelines for clean items:
   - Keep `id` stable and case-insensitively unique.
   - Use standard `kind` labels (`theorem`, `proposition`, `lemma`, `corollary`, `definition`, `formula`, `entry`, `table`, `conjecture`, `example`, `remark`, `situation`, `exercise`). Note that `autocrank` deprioritizes `situation`, `remark`, `example`, and `exercise` below main results during unfiltered browse.
   - Keep `statement` focused and concise whenever the source permits: `autocrank` truncates individual spool entries at 4 KB (and items at 8 KB) when injecting them into blind referee prompts. Put long context or editorial notes in `notes` and proofs in `proof`.
   - Write internal cross-references as mount-independent wikilinks `[[@self/<id>|Display Label]]` so links work under any user mount alias.

4. **`dep`, `link`, `external_ref`, and `retired`:**
   ```json
   {"record":"dep","from_id":"00A1","to_id":"00A0"}
   {"record":"link","from_id":"00A1","to_id":"00A0","relation":"proof_ref","anchor_text":"Lemma 1"}
   {"record":"external_ref","item_id":"00A1","authority":"arxiv","ref_key":"2501.01234"}
   {"record":"retired","old_id":"0099","reason":"merged","targets":["00A1"],"note":"Merged into 00A1."}
   ```
   Keep `deps` acyclic and match every inline `[[@self/<id>]]` reference with a corresponding `link` (or `dep`) edge. Emit all records in deterministic sorted order.

5. **`item_patch` and `scope_patch` (optional editorial overlays):**
   Store small, auditable fixes for genuine upstream source typos or broken diagrams in `converters/<name>/patches.jsonl` instead of editing SQLite directly. `scripts/build.py` concatenates `patches.jsonl` after the generated stream and passes `--allow-overrides` to `autocrank spool import`.

Import manually during development with:

```bash
python3 converters/<name>/convert-<name>-spool.py cache/<name> -o /tmp/<name>.jsonl
autocrank spool import --strict-edges -o dist/<name>.spool /tmp/<name>.jsonl
# Add --allow-overrides if concatenating patches.jsonl
```

### 4. Normalize math, prose, and diagrams cleanly

Use a mode-aware parser (separating prose, inline math `$...$`, display math `$$...$$`, and diagram fences) instead of blind global regexes. Recurring pitfalls caught across the existing 7 corpora:

- **LaTeX/MathJax/LaTeXML leaks in KaTeX:** Lower or strip `\NVar`, `\ifrac`, `\mmlToken`, `\class`, `\style`, `\unicode`, `\array{...}` (itex2MML), `\href`/`\ref`/`\eqref`/`\label`/`\cite`/`\footnote` in prose, and `\begin{itemize}`/`\begin{enumerate}`.
- **Unescaped `%` and `$`:** Strip or escape `%` TeX comments inside single-line math so they do not comment out closing braces or `$$`, and escape literal currency `$` in prose.
- **Unbraced non-ASCII scripts and backslash-UTF-8:** Rewrite `_α` or `_é` to `_{\alpha}` / `_{\text{é}}`, and avoid raw `\` immediately before multi-byte UTF-8 characters.
- **Commutative diagrams (`comm-diagram.js`):** Unwrap `\xymatrix` and `\begin{tikzcd}` out of `$...$` / `$$...$$` into fenced ```` ```xymatrix ```` or ```` ```tikzcd ```` blocks. Brace row-initial bracketed nodes right after `\\` (write `\\ {[X/G]}` instead of `\\ [X/G]`) so row-spacing parsing (`\\[1em]`) does not swallow the cell.
- **Control characters and Markdown collisions:** Strip NUL, U+FFFD, zero-width/bidi control characters (`\u200b`, `\u202e`, `\u2060`, `\ufeff`), and raw HTML entities (`&amp;`, `&lt;`, `&nbsp;`). Prevent adjacent `<math>` tags from colliding into `$$` seams.

### 5. Write unit and regression tests

Add a standalone stdlib `unittest` file in `converters/<name>/` (such as `test_convert_<name>.py`) that imports the converter relative to `Path(__file__).resolve().parent` and tests every parser edge case you encounter during development and audit. Every bug found later in the audit must get a regression test here before rebuilding.

### 6. Wire into `scripts/build.py` and `registry.toml`

1. Add the converter's test file to `CONVERTER_TESTS` and its build invocation to `run_build_once` in `scripts/build.py`.
2. Build twice and prove determinism:
   ```bash
   ./scripts/build.py build <name> --determinism
   ```
3. Add a `[spools.<name>]` block to `registry.toml` with `source_type`, `kind`, `version`, `items`, `size_bytes`, `sha256`, `content_hash`, `cite_key`, `upstream_url`, `license`, `redistributable`, `converter_dir`, `cache_dir`, and `notes`.

### 7. Run the full 7-check audit gate before calling it done

Never trust a quick spot check on a new corpus. Run all seven checks and fix every root cause in the converter until clean:

1. **Built-in linter & inspector:**
   ```bash
   autocrank spool lint --strict --max-examples 25 dist/<name>.spool
   autocrank spool inspect dist/<name>.spool --strategy top --sample 15 --full
   autocrank spool inspect dist/<name>.spool --strategy stratified --sample 15 --full
   autocrank spool inspect dist/<name>.spool --has-diagram --sample 15 --full
   ```
   Target zero defects and zero `scan_flags`.
2. **Shared full-corpus audit + 100% real KaTeX render:**
   ```bash
   ./scripts/build.py audit <name> --strict
   ```
   This checks SQLite integrity, `application_id`, dangling `deps`/`links`/`[[@self/...]]`, case-insensitive ID collisions, statement size percentiles, encoding/control characters, diagram bracket risks, `autocrank spool lint --strict`, and renders 100% of math spans through real KaTeX (`lib/katex_check.mjs`) with zero parse errors.
3. **Coverage reconciliation:** Compare total emitted items and chapter/section counts against the upstream source index. Account for every skipped or filtered item explicitly.
4. **30-item source-vs-spool check:** Verify at least 30 items verbatim against the original source (10 highest `in_degree`, 10 stratified random, 10 stress items with heavy formulas, tables, or diagrams), checking hypotheses, signs, quantifiers, standing assumptions, and expanded `url_template` links.
5. **Live browser rendering check:** Mount `dist/<name>.spool` in a temporary workspace, launch `autocrank serve` (or use `scripts/spool-live-qa.py`), and inspect complex math and diagram items in Chromium confirming zero `.katex-error` nodes and intact diagram SVGs.
6. **End-to-end CLI smoke test:** In that temporary workspace, run `autocrank search --spool <name> "<query>"` (testing exact IDs, theorem names, aliases, and accented author names), `autocrank show @<name>/<id> --proof --deps`, `autocrank neighbors @<name>/<id>`, and `autocrank card adopt`.
7. **Repo check & local staging:**
   ```bash
   ./scripts/check.sh --full
   ./scripts/build.py install <name>
   ```

## Redistribution policy

Converter recipes live here for every pack, but built `.spool` binaries should only be mirrored publicly when `redistributable = true` in `registry.toml`. Packs marked `redistributable = false` stay local-build-only unless upstream redistribution terms are verified.
