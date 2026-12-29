# LMFDB Spool Full-Corpus Audit Report

## 1. Final Pack Summary

- **Final `.spool`:** `dist/lmfdb.spool`
- **Converter:** `converters/lmfdb/convert-lmfdb-spool.py`
- **Regression tests:** `converters/lmfdb/test-convert-lmfdb-spool.py` (11/11 pass)
- **SHA-256 (verified identical across two independent builds):** `d99583eea0cce4ee15724eab968b6a581f4082c4533af4644b2c5e76523c5a42`
- **Content hash:** `504346dda467`
- **File size:** `18,448,384` bytes (`17.6 MiB`)
- **Totals:** `8,597` items (`entry`: `4,869`, `column`: `3,073`, `remark`: `349`, `definition`: `224`, `example`: `82`), `1` scope (`101` 0-arg KaTeX macros), `34` deps, `20,018` links, `8,597` external refs, `0` retired
- **Coverage vs upstream cache:**
  - Layer 1 Knowls (`kwl_knowls`, `status >= 0`, `type IN (0, 1, -1, 2)`): `5,416 / 6,285` emitted (`99.5%` of `type = 0` normal knowls: `1,850 / 1,859`; `100%` of `type = 1/-1` annotations: `349 / 349`; `84.2%` of live non-test `tables.*`: `144 / 171`; `78.7%` of live non-test `columns.*`: `3,073 / 3,906`; `0` unexpected drops).
  - Layer 2 Curated Classification Tables: `3,181 / 3,182` cached rows + `meta:inventory` (`1` exact duplicate upstream row `206.1-[1,206]` in `shimura_curves` deduplicated; `0` unexpected drops).

## 2. Before / After Audit Gate Counts

| Gate / Check | Before Audit | After Fixes | Notes |
| --- | ---: | ---: | --- |
| `spool lint --strict` defects | `0` | `0` | Verified on `8,597` items |
| `spool lint --strict` scan flags | `1` | `0` | Fixed `U+200B` in `group.metabelian` (`CTRL_CHAR_RE` synced to `scan_core.rs`) |
| Bundled KaTeX v0.16.11 parse errors (`throwOnError: true`) | `9` / `35,059` | `0` / `35,262` | Fixed `\mod^*`, `\langel`, `\overline\mathbb{Q}`, nested `\text{$R$-module}` |
| Bundled KaTeX v0.16.11 strict warnings | `6` / `35,059` | `0` / `35,262` | Fixed `U+2212`, `X_{ndép}`, top-level `\\` -> `\begin{gathered}` |
| Diagram issues (`xymatrix`/`tikzcd`) | `0` | `0` | LMFDB corpus contains `0` commutative diagram blocks |
| Case-insensitive ID collisions | `9` pairs | `0` | Disambiguated `columns.lfunc_lfunctions.A2..A10` -> `arith_A2..arith_A10` |
| Dangling `deps` / `links` / `external_refs` / `@self` | `0` | `0` | `--strict-edges` enforced |
| Inline `@self` links missing from `links` table | `396` | `0` | Added `frattini_quotient`, `composition_factors`, `quotient`, `subfield_group` links |
| `links` rows missing from inline text | `10` | `0` | Fixed unclosed `<td>`/`<th>`/`<tr>` table drops + bracketed wikilink labels |
| Wikilink labels containing `[` / `]` (rejected by `markdown.rs`) | `7` | `0` | Rewrote `[`/`]` inside `$...$` labels to `{\lbrack}`/`{\rbrack}` |
| Encoding / hidden control chars (`U+200B`, `\r`, etc.) | `2` | `0` | Cleaned across `title`, `statement`, `notes`, `defines` |
| HTML entity leaks in prose/notes | `2` | `0` | Decoded entities in `notes` + `defines` |
| URL query-param entity corruption (`&task;=`) | `2` URLs | `0` | Masked Markdown URLs before `HTMLParser` + fixed `handle_entityref` |
| Unbalanced braces / math structural defects | `4` | `0` | Fixed nested `\text{$R$-module}` in `gl2.cartan` |
| Silent HTML table / conditional text loss | `6` knowls | `0` | Fixed `rcs.cande.{nf,artin,modcurve,mf.bianchi,lattice}`, `lattice.gram` |
| `manifest.bibtex` present & valid | No | Yes | Clean `@misc{lmfdb, ...}` entry, zero unescaped `&`/`%` |
| Live `url_template` HTTP 200 (10 sampled L1+L2 items) | `6 / 10` | `10 / 10` | Switched `url_template` to `https://www.lmfdb.org/{slug}` |
| SQLite `integrity_check` / `foreign_key_check` / `application_id` | `ok` / `0` / `0x41435350` | `ok` / `0` / `0x41435350` | Byte-for-byte deterministic SHA-256 across rebuilds |

Size distribution of `items.statement`: `p50 = 216 B`, `p95 = 1,103 B`, `p99 = 2,449 B`, `max = 13,104 B`. Only 2 items exceed 8 KB: `meta:inventory` (`13,104 B`, generated 215-table inventory) and `doc.news.in_the_news` (`11,401 B`, LMFDB press archive).

## 3. Verbatim Upstream Verification (30 Sampled Items)

| # | Bucket | ID | Initial | Final | Verification Notes |
| --- | --- | --- | --- | --- | --- |
| 1 | top10 | `grp:1.1` | PASS | PASS | Exact match on all emitted fields, links, and URL |
| 2 | top10 | `grp:2.1` | PASS | PASS | Exact match incl. Brauer `elementary ($p \mid 2$)` |
| 3 | top10 | `tables.gps_groups` | PASS | PASS | Exact match (`definition`, `beta` status, URL) |
| 4 | top10 | `st0:1.6.N` | PASS | PASS | Exact match (benign upstream `0,\\` comma typo cleaned) |
| 5 | top10 | `grp:4.2` | PASS | PASS | Exact match incl. Schur `$C_{2}$`, composition factors, Aut/Out |
| 6 | top10 | `nf` | ISSUE | FIXED | Now preserves both Mathlib and Wikipedia links from `DEFINES` |
| 7 | top10 | `ec` | PASS | PASS | Exact match on prose, Mathlib URL, and 4/4 knowl links |
| 8 | top10 | `st0:1.6.L` | PASS | PASS | Exact match on description, symplectic form, Hodge circle |
| 9 | top10 | `tables.av_fq_isog` | PASS | PASS | Exact match (`definition`, `beta` status, URL) |
| 10 | top10 | `grp:4.1` | PASS | PASS | Exact match incl. Frattini quotient link parity added |
| 11 | strat10 | `ec.q.canonical_height` | ISSUE | FIXED | Fixed `<li>\n` -> `- ` (zero empty bullets in CommonMark/DOM) |
| 12 | strat10 | `hmf_f:2.2.365.1` | PASS | PASS | Exact match on degree, discriminant, narrow class number |
| 13 | strat10 | `lfunc_rs:G2Q` | PASS | PASS | Exact match on all 3 provenance knowl links |
| 14 | strat10 | `nf.galois_root_discriminant` | PASS | PASS | Exact match on prose, defines, and 3/3 links |
| 15 | strat10 | `st:1.6.L.4.1d` | PASS | PASS | Faithful to upstream row (notes upstream `real_dimension=6` vs `st0`'s `2`) |
| 16 | strat10 | `gg:12T221` | ISSUE | FIXED | Omitted empty `(GAP ``)`; formatted & linked all 10 quotients + subfields |
| 17 | strat10 | `hgm:A2.2_B1.1_t-3.1` | PASS | PASS | Exact match on all parameters, Hodge vector, `req`, `A2` |
| 18 | strat10 | `hgcwa:g5` | PASS | PASS | Exact match on all completeness counts and flags |
| 19 | strat10 | `columns.ec_curvedata.torsion_primes` | PASS | PASS | Exact match on column definition and parent table back-link |
| 20 | strat10 | `rcs.source.modcurve` | PASS | PASS | Exact match incl. `Müller` and all 5 citations |
| 21 | stress10 | `doc.news.in_the_news` | ISSUE | FIXED | Fixed `&task;=` / `&storyID;=` URL entity corruption |
| 22 | stress10 | `rcs.cande.nf` | ISSUE | FIXED | Recovered full 2 tables (41 rows) and all 3 paragraphs (527B -> 2,721B) |
| 23 | stress10 | `rcs.cande.artin` | ISSUE | FIXED | Unwrapped outer layout table; recovered all 11 live data rows (746B -> 1,531B) |
| 24 | stress10 | `rcs.cande.modcurve` | ISSUE | FIXED | Recovered final `Total` row and stripped stray blank lines |
| 25 | stress10 | `mf.siegel` | PASS | PASS | Exact match on matrix equations, list items, and 8/8 links |
| 26 | stress10 | `ec.q.bsdconjecture` | PASS | PASS | Exact match on `\text{Ш}(E/\Q)`, BSD formula, and 12/12 links |
| 27 | stress10 | `lfunction.history.riemanns_memoir` | PASS | PASS | Exact match on `Über`, `Grösse`, `Göttingen`, and display equations |
| 28 | stress10 | `gl2.cartan` | ISSUE | FIXED | Unwrapped nested `\text{$R$-module}` -> 0 KaTeX errors |
| 29 | stress10 | `character.hecke` | ISSUE | FIXED | Rewrote `\mod^*` -> `\mathbin{\mathrm{mod}}^*` -> 0 KaTeX errors |
| 30 | stress10 | `st:1.6.N.144.182a` | PASS | PASS | Exact match on moments, `zvector`, subgroups, supergroups, live URL |

## 4. Live CLI, URL, and Headless Browser Verification

- **CLI smoke test** (isolated temp workspace `/tmp/spool-build-lmfdb/test-ws` + `XDG_DATA_HOME=/tmp/spool-build-lmfdb/xdg`):
  - `autocrank spool add`: mounted `@lmfdb` cleanly (`8,597` items, SHA-256 `d99583eea0cc`).
  - `autocrank search --spool lmfdb`: top hits verified for exact ID (`ec.q.bsdconjecture`), alias/label (`1.4.A.1.1a`), theorem name (`Birch Swinnerton-Dyer`), diacritic folding (`Fite Kedlaya`, `Muller`), and synonym (`Tate-Shafarevich`).
  - `autocrank show @lmfdb/ec.q.bsdconjecture --proof --deps` + Layer 2 `show` URLs: all verified.
  - `autocrank neighbors @lmfdb/st:1.4.A.1.1a --dir both --edge both`: verified outgoing links (`grp:1.1`, `st0:1.4.A`) and incoming Layer 1 annotation (`st_group.1.4.A.1.1a.top`).
  - `autocrank card adopt main @lmfdb/ec.q.bsdconjecture`: adopted cleanly into `main/birch-and-swinnerton-dyer-conjecture.md`, auto-adopting `conventions = ["Q"]` and rewriting all `@self/` links to `@lmfdb/`.
- **Live upstream URL verification:** 10/10 expanded `url_template` URLs across Layer 1 (`ec.q.conductor`, `ec.q.37.b3.bottom`, `columns.ec_curvedata.conductor`) and Layer 2 (`SatoTateGroup/1.4.A.1.1a`, `Groups/Abstract/60.5`, `GaloisGroup/5T5`, `Motive/Hypergeometric/Q/A8_B2.1.1.1_t9.8`, `Belyi/4T2-2.2_2.2_2.2`, `NumberField/2.2.365.1`, `HigherGenus/C/Aut/2.8-4.0.4-4-4`) returned `HTTP 200`.
- **Headless Chromium live DOM check (`autocrank serve`, 14 complex items):** `470` `.katex` elements rendered, `0` `.katex-error`, `0` raw `[[@self/...]]`/`[[@lmfdb/...]]` wikilinks, `0` `.wikilink-broken`, `0` empty `<li>`, `0` JS/network CDP errors. Screenshots of `ec.q.bsdconjecture`, `rcs.cande.nf`, and `st:1.6.N.144.182a` visually inspected and verified clean.

## 5. Known Limitations & Intentional Exclusions

- Excluded upstream knowls: `144` editorial comments (`type = -2`), `1,124` deleted rows (`status = -2`), `9` scratch/template `type = 0` knowls, `27` defunct/staging `tables.*`, and `833` defunct/staging `columns.*`.
- Excluded raw object tables: `90` `meta_tables` with `>= 100,000` rows (up to `562M` rows in `char_dirichlet`), plus `10,000` trivial weight-0 cyclic $\mu_n$ rows in `gps_st`.
- Upstream `cluster_pictures` and `shimura_curves` lack standalone production web routes on `www.lmfdb.org`, so their `slug` points to their canonical LMFDB knowls (`knowledge/show/ag.cluster_picture` and `knowledge/show/shimcurve`).
- Benign upstream quirks preserved verbatim: `doc.knowl.guidelines` contains literal LaTeX documentation prose `\lim_{\xleftarrow[blah]{}}`; `ag.curve.genus` omits `\dim`; `st:1.6.L.4.1d` upstream `gps_st.real_dimension = 6` differs from `st0:1.6.L.real_dimension = 2`.
