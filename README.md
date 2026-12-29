# autocrank-spools

`autocrank-spools` holds the corpus converters, regression tests, and shared audit checks for building `.spool` reference packs for `autocrank`.

Compiled `.spool` files and downloaded upstream sources stay out of git (`dist/`, `cache/`, and `work/` are gitignored). What is tracked here are the deterministic converter scripts, small editorial patch overlays (`patches.jsonl`), unit and regression tests, the shared audit gate (`lib/audit_spool.py`), and the pack catalog in `registry.toml`.

## Prerequisites

Building any `.spool` requires the `autocrank` binary, either on `PATH`, pointed to via `AUTOCRANK_BIN`, or built in a sibling checkout at `../autocrank/target/release/autocrank` (or `target/debug/autocrank`).

For Python, Node.js (used by the full-corpus KaTeX check), SQLite, and DuckDB, enter the flake shell with `nix develop` or `direnv allow`. On non-Nix systems, standard Python 3 is sufficient for most converters, while `qseries-modern`'s verification suite requires `sympy`, `mpmath`, `numpy`, and `scipy`, and `theorem-search` requires `duckdb`. On Linux, `nix develop .#qa` adds Chromium for live browser checks (`scripts/spool-live-qa.py`).

## Available spools and what each needs to build

Every converter reads offline from `cache/` rather than hitting the network during a build. How much setup a pack needs before `./scripts/build.py build <name>` depends on the upstream source:

| Spool | Status | Items | Upstream setup before `build` | Notes |
| --- | --- | ---: | --- | --- |
| `qseries-modern` | Registered | 77 | None (builds directly) | Self-contained generator backed by `verify_identities.py`. |
| `dlmf` | Registered | 12,023 | Run `fetch_dlmf.py` | Polite HTML fetcher into `cache/dlmf/`; applies `patches.jsonl`. |
| `kerodon` | Registered | 7,100 | Run `fetch_kerodon.py` | Polite HTML fetcher into `cache/kerodon/`; applies `patches.jsonl`. |
| `theorem-search` | Unaudited | 1,341,079 | Run `fetch_theorem_search.py` | Downloads ~631 MiB of Parquet from Hugging Face into `cache/theorem-search/`; requires `duckdb`. |
| `stacks` | Registered | 16,513 | `git clone` into `cache/stacks-project` | Full TeX checkout from `github.com/stacks/stacks-project`. |
| `nlab` | Registered | 13,713 | `git clone` into `cache/nlab-content` | Maruku/itex2MML checkout from `github.com/ncatlab/nlab-content`. |
| `symmetricfunctions` | Registered | 2,126 | `git clone` into `cache/symmetricfunctions/repo` | Jekyll/TeX repo from `github.com/PerAlexandersson/symmetricfunctions.com`. |
| `lmfdb` | Registered | 8,597 | Manual PostgreSQL export into `cache/lmfdb/cache` | No one-command fetcher yet; see `pg_client.py` and `coverage-report.md`. |
| `q-series` | Registered | 569 | Sibling checkout at `../q-series` | Personal workspace repo (not included or published here); packed via its own export script. |

### Building a specific spool

1. **Direct build (no upstream download):**
   ```bash
   ./scripts/build.py build qseries-modern
   ```

2. **Packs with an included fetcher script (`dlmf`, `kerodon`, `theorem-search`):**
   ```bash
   python3 converters/dlmf/fetch_dlmf.py
   ./scripts/build.py build dlmf

   python3 converters/kerodon/fetch_kerodon.py
   ./scripts/build.py build kerodon

   python3 converters/theorem-search/fetch_theorem_search.py
   ./scripts/build.py build theorem-search
   ```
   `convert-theorem-search-spool.py` also accepts `--category math.NT` if you want a single arXiv category instead of the full 3.6 GiB pack. Because `theorem-search` has not yet gone through the full 7-check audit gate, it is not indexed in `registry.toml`.

3. **Packs built from a git clone (`stacks`, `nlab`, `symmetricfunctions`):**
   ```bash
   git clone https://github.com/stacks/stacks-project cache/stacks-project
   ./scripts/build.py build stacks

   git clone https://github.com/ncatlab/nlab-content cache/nlab-content
   ./scripts/build.py build nlab

   git clone https://github.com/PerAlexandersson/symmetricfunctions.com cache/symmetricfunctions/repo
   ./scripts/build.py build symmetricfunctions
   ```
   To reproduce the exact hashes pinned in `registry.toml`, check out the commit prefix recorded in each pack's `version` field.

4. **Packs needing additional setup (`lmfdb`, `q-series`):**
   - `lmfdb`: `lmfdb.org/robots.txt` disallows `/api/` scraping, so the converter expects a local export from LMFDB's public read-only PostgreSQL mirror (`devmirror.lmfdb.xyz:5432`) under `cache/lmfdb/cache/` (`kwl_knowls.jsonl`, `table_schemas.json`, and exported classification tables under `tables/`). `converters/lmfdb/pg_client.py` provides a stdlib-only PostgreSQL client for querying the mirror, and `converters/lmfdb/coverage-report.md` lists the exact tables and filters used. Once `cache/lmfdb/cache/` is populated, `./scripts/build.py build lmfdb` runs offline.
   - `q-series`: personal `autocrank` workspace repository (`../q-series`), not included in this repository or published publicly. `./scripts/build.py build q-series` delegates to `../q-series/scripts/export_corpus_spool.py`, so it only works when that local sibling checkout is present.

## Common commands

```bash
# Compare registry.toml against local dist/ and cache/
./scripts/build.py list

# Test, build, audit, or stage a single spool
./scripts/build.py test stacks
./scripts/build.py build stacks --determinism
./scripts/build.py audit stacks --strict
./scripts/build.py install stacks

# Run all converter tests, verify registry.toml hashes, and audit every registered dist/*.spool
./scripts/check.sh            # tests + SQLite/graph invariants + autocrank spool lint --strict
./scripts/check.sh --fast     # skip slow numeric checks in qseries-modern
./scripts/check.sh --full     # add 100% Node KaTeX parsing across every registered dist/*.spool

# Stage all audited dist/*.spool blobs into ~/.local/share/autocrank/spools/blobs/
./scripts/build.py install all
```

## Repository layout

- `registry.toml`: pinned metadata for audited packs (upstream ref, license, `redistributable` flag, SHA-256, `content_hash`, and item count).
- `converters/<name>/`: fetcher (where applicable), converter script, optional `patches.jsonl`, and standalone regression tests.
- `lib/audit_spool.py` and `lib/katex_check.mjs`: shared full-corpus audit gate (`autocrank spool lint --strict`, SQLite/graph/encoding checks, and full-corpus KaTeX parsing via vendored `lib/vendor/katex.min.js`).
- `scripts/build.py`, `scripts/check.sh`, and `scripts/spool-live-qa.py`: build, test, audit, registry verification, local store installation, and headless Chromium QA helpers.
- `cache/`, `dist/`, and `work/`: gitignored local storage for raw upstream dumps, built `.spool` files, and scratch artifacts so nothing accumulates in `/tmp/`.

---

## Creating a new spool from a source

### 1. Pick a converter template and check licensing

External corpora (git repositories, HTML sites, LaTeXML builds, database exports, or curated literature generators) belong in `converters/<name>/` with `kind = "corpus"`. Original `autocrank` workspaces with authored cards and `.evidence/` receipts belong in their own repository (like `../q-series`) and are packed with `autocrank spool pack` or an export script.

Check upstream licensing before investing time in a scrape. Converter scripts can be committed regardless of upstream license, while `redistributable = true` in `registry.toml` should only be set when upstream terms explicitly permit redistributing compiled `.spool` binaries (CC BY, CC BY-SA, GFDL, or US Public Domain). Leave uncertain or paper-derived packs at `redistributable = false`.

The closest existing converter usually makes a good starting point:

| Source format | Closest template |
| --- | --- |
| LaTeX git repository with tags or labels | `converters/stacks/` |
| Wiki Markdown + itex2MML with redirects | `converters/nlab/` |
| LaTeXML HTML5 + editorial patches | `converters/dlmf/` |
| Tag-indexed HTML + `xymatrix` diagrams | `converters/kerodon/` |
| Structured SQL / knowls / classification tables | `converters/lmfdb/` |
| Static HTML / Jekyll catalog with BibTeX | `converters/symmetricfunctions/` |
| Curated literature generator + numeric checks | `converters/qseries-modern/` |
| Parquet dataset + DuckDB join | `converters/theorem-search/` |

### 2. Fetch and cache upstream data into `cache/<name>/`

Keep downloading separate from converting so parser iterations run offline and reproduce the same bytes every time.

For git repositories, clone into `cache/<name>/` and pin the upstream commit SHA and date in `manifest.version` and `manifest.built_at`. For websites, APIs, or dataset mirrors, add a resumable `converters/<name>/fetch_<name>.py` script that defaults to `cache/<name>/`, sets a clear `User-Agent`, rate-limits politely, and rejects truncated or error responses before caching. Default converter runs should read strictly from `cache/<name>/` without touching the network.

### 3. Emit the `autocrank` JSONL interchange stream

`converters/<name>/convert-<name>-spool.py` should read from `cache/<name>/` and emit one JSON object per line matching `autocrank spool import` (defined in `autocrank/src/spool/import.rs`). Every line carries a `"record"` tag:

1. **`manifest` (once):**
   ```json
   {"record":"manifest","name":"mycorpus","kind":"corpus","version":"2026-12-29-abc1234","built_at":"2026-12-29T00:00:00Z","cite_key":"mycorpus2026","citation":"Author, Title (License)","bibtex":"@misc{mycorpus2026, author={...}, title={...}, year={2026}}","url_template":"https://example.org/tag/{id}","locator_template":"Tag {id}"}
   ```
   Pin `built_at` to a deterministic upstream commit or snapshot timestamp rather than wall-clock time so consecutive builds produce the same SHA-256. Escape `&` and `%` inside `bibtex` and omit `@preamble` or `@string` blocks. Supported `url_template` placeholders are `{id}`, `{slug}`, `{slug_url}`, and `{title_url}`.

2. **`scope` (at least `"root"`, plus chapter or section scopes if needed):**
   ```json
   {"record":"scope","scope_id":"root","standing_assumptions":"Unless stated otherwise, $k$ is an algebraically closed field.","defaults":{"natural_numbers":"from_0"},"symbols":[{"stem":"Spec","tex":"\\operatorname{Spec}","typst":"op(\"Spec\")","expanded_tex":"\\operatorname{Spec}","definition":"Prime spectrum of a commutative ring."}]}
   ```
   Put section-wide standing assumptions on the appropriate `scope_id` instead of repeating them inside every item. Keep every `symbols` macro KaTeX-valid, acyclic, and free of raw TeX primitives (`\def`, `\let`, `\newcommand`, `\expandafter`, `\csname`).

3. **`item` (one per theorem, definition, formula, entry, or table):**
   ```json
   {"record":"item","id":"00A1","slug":"00a1-main-theorem","kind":"theorem","title":"Main Theorem","statement":"Let $X$ be ...","proof":"By [[@self/00A0|Lemma 1]], ...","notes":"Optional context or caveats.","scope_id":"ch01","locator":"Theorem 1.2.3","aliases":["Theorem 1.2.3","Main Theorem"],"state":"adopted","exported":true}
   ```
   Keep `id` stable and case-insensitively unique, and use standard `kind` labels (`theorem`, `proposition`, `lemma`, `corollary`, `definition`, `formula`, `entry`, `table`, `conjecture`, `example`, `remark`, `situation`, `exercise`). During unfiltered browse, `autocrank` ranks `situation`, `remark`, `example`, and `exercise` below main results. Keep `statement` concise where the source allows (blind referee prompts truncate individual entries at 4 KB and items at 8 KB), placing proofs in `proof` and commentary in `notes`. Format internal links as `[[@self/<id>|Display Label]]` so they work under any mount alias.

4. **`dep`, `link`, `external_ref`, and `retired`:**
   ```json
   {"record":"dep","from_id":"00A1","to_id":"00A0"}
   {"record":"link","from_id":"00A1","to_id":"00A0","relation":"proof_ref","anchor_text":"Lemma 1"}
   {"record":"external_ref","item_id":"00A1","authority":"arxiv","ref_key":"2501.01234"}
   {"record":"retired","old_id":"0099","reason":"merged","targets":["00A1"],"note":"Merged into 00A1."}
   ```
   Keep `deps` acyclic, pair every inline `[[@self/<id>]]` with a `link` or `dep` edge, and emit records in deterministic sorted order.

5. **`item_patch` and `scope_patch` (optional):**
   Genuine upstream typos or broken diagrams can be overridden in `converters/<name>/patches.jsonl` instead of editing SQLite rows directly. `scripts/build.py` appends `patches.jsonl` to the stream and passes `--allow-overrides` to `autocrank spool import`.

During converter development, you can import directly:
```bash
python3 converters/<name>/convert-<name>-spool.py cache/<name> -o work/<name>.jsonl
autocrank spool import --strict-edges -o dist/<name>.spool work/<name>.jsonl
```

### 4. Normalize math, prose, and diagrams

Use a mode-aware parser that separates prose, inline math (`$...$`), display math (`$$...$$`), and diagram fences rather than global regexes. Recurring issues encountered across the existing corpora:

- LaTeX, MathJax, and LaTeXML macros that KaTeX rejects: lower or strip `\NVar`, `\ifrac`, `\mmlToken`, `\class`, `\style`, `\unicode`, itex2MML `\array{...}`, prose `\href`/`\ref`/`\eqref`/`\label`/`\cite`/`\footnote`, and `\begin{itemize}`/`\begin{enumerate}`.
- Trailing whitespace, `%`, and `$`: strip or escape `%` comments inside single-line math so they cannot comment out closing delimiters, rewrite trailing TeX control spaces (`\ ` right before end of math) to `~` before calling `.strip()` so no dangling trailing backslash remains, and escape literal currency `$` in prose.
- Non-ASCII scripts and backslash escapes: brace scripts like `_α` or `_é` as `_{\alpha}` / `_{\text{é}}`, and avoid raw `\` directly before multi-byte UTF-8 characters.
- Commutative diagrams (`comm-diagram.js`): unwrap `\xymatrix` and `\begin{tikzcd}` out of `$...$` / `$$...$$` into fenced ```` ```xymatrix ```` or ```` ```tikzcd ```` blocks. Brace row-initial bracketed cells right after `\\` (`\\ {[X/G]}` instead of `\\ [X/G]`) so optional row-spacing syntax (`\\[1em]`) does not swallow the cell.
- Control characters and Markdown seams: strip NUL, U+FFFD, zero-width and bidi control characters (`\u200b`, `\u202e`, `\u2060`, `\ufeff`), and raw HTML entities (`&amp;`, `&lt;`, `&nbsp;`), and keep adjacent inline `<math>` spans from fusing into `$$`.

### 5. Add regression tests and wire into `scripts/build.py`

Add a standalone stdlib `unittest` file under `converters/<name>/` that loads the converter relative to `Path(__file__).resolve().parent`. Every bug class caught during auditing should get a regression test there before rebuilding.

Register the test file in `CONVERTER_TESTS` and the build step in `run_build_once` inside `scripts/build.py`, then verify determinism:
```bash
./scripts/build.py build <name> --determinism
```

### 6. Pass all 7 audit checks before adding to `registry.toml`

1. **Built-in linter and inspector:**
   ```bash
   autocrank spool lint --strict --max-examples 25 dist/<name>.spool
   autocrank spool inspect dist/<name>.spool --strategy top --sample 15 --full
   autocrank spool inspect dist/<name>.spool --strategy stratified --sample 15 --full
   autocrank spool inspect dist/<name>.spool --has-diagram --sample 15 --full
   ```
   Target zero defects and zero `scan_flags`.
2. **Full-corpus audit and 100% KaTeX parse:**
   ```bash
   ./scripts/build.py audit <name> --strict
   ```
   Verifies SQLite integrity, `application_id`, dangling edges and wikilinks, case-insensitive ID collisions, statement size percentiles, encoding and diagram bracket hazards, `autocrank spool lint --strict`, and 100% of math spans through Node KaTeX (`lib/katex_check.mjs`).
3. **Coverage reconciliation:** check total items and chapter/section counts against the upstream index and account for every skipped item.
4. **30-item source check:** compare at least 30 items verbatim against upstream source material (10 highest `in_degree`, 10 stratified random, 10 formula or diagram stress cases), verifying hypotheses, signs, quantifiers, standing assumptions, and expanded URLs.
5. **Live browser rendering:** mount `dist/<name>.spool` in a temporary workspace and run `scripts/spool-live-qa.py` (or check manually in `autocrank serve`), confirming zero `.katex-error` nodes and intact diagram SVGs.
6. **CLI smoke test:** in that temporary workspace, run `autocrank search --spool <name> "<query>"` (exact IDs, titles, aliases, accented names), `autocrank show @<name>/<id> --proof --deps`, `autocrank neighbors @<name>/<id>`, and `autocrank card adopt`.
7. **Registry update, full check, and staging:** add the `[spools.<name>]` entry to `registry.toml`, then run:
   ```bash
   ./scripts/check.sh --full
   ./scripts/build.py install <name>
   ```
