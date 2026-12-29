# LMFDB Spool Build and Coverage Report

- **Pack name:** `lmfdb` (`kind = "corpus"`, version `2026-12-26-devmirror`)
- **License / citation:** CC-BY-SA 4.0, The LMFDB Collaboration, *The L-functions and Modular Forms Database*
- **File size:** `17,965,056` bytes (`17.1 MiB`, `18M` on disk)
- **SHA-256 (deterministic across rebuilds):** `dc5a650ae12af6b4c9b9c2888243df2b8e854a11791b6bec4be29ea4fec53c00`
- **Content hash:** `11c5c1c83fda`
- **Totals:** `8,597` items, `1` scope (`101` KaTeX-safe 0-arg macros), `34` deps, `16,157` links, `8,597` external refs, `0` retired
- **Overlay patches (`patches.jsonl`):** none needed (all fixes landed in `convert-lmfdb-spool.py`)
- **Strict lint:** `autocrank spool lint lmfdb.spool --strict` -> `scanned 8597 item(s), 0 defect(s), 0 scan flag(s)`
- **Edge integrity:** `autocrank spool import --strict-edges` -> `0` dropped edges

## Upstream Access Method

- `https://www.lmfdb.org/robots.txt` declares `Crawl-delay: 30` and `Disallow: /api/` for `User-agent: *`.
- Instead of scraping `/api/`, all upstream records were exported once over a single read-only, `statement_timeout = '45s'` connection to LMFDB's official public PostgreSQL mirror (`devmirror.lmfdb.xyz:5432`, `dbname = lmfdb`, `user = lmfdb`, `password = lmfdb`, documented at `https://www.lmfdb.org/api/options` and `Postgres_FAQ.md`) via a stdlib-only PostgreSQL v3 + SSL + SCRAM-SHA-256 helper (`/tmp/spool-build-lmfdb/pg_client.py`).
- `https://github.com/LMFDB/lmfdb` was shallow-cloned to `/tmp/spool-build-lmfdb/lmfdb` to verify knowl markup semantics (`KNOWL`, `KNOWL_INC`, `DEFINES`, `LINK_EXT`, `external_definition_link`), `gps_groups` sentinel codes, and all 0-arg KaTeX macros in `lmfdb/templates/base.html`.
- `convert-lmfdb-spool.py` reads strictly from `/tmp/spool-build-lmfdb/cache/` (100% offline and deterministic).

## Layer 1: LMFDB Knowl Encyclopedia (`5,416` items)

Source: `kwl_knowls` (latest version per `id`, `status >= 0`, `type IN (0, 1, -1, 2)`): `6,285` raw rows.

- **Included (`5,416`):**
  - `type = 0` normal knowls: `1,850` (99.5% of `1,859`)
  - `type = 1` top object annotations: `199` (100%)
  - `type = -1` bottom object annotations: `150` (100%)
  - `type = 2` live non-test `tables.*` descriptions: `144` (of `171`)
  - `type = 2` live non-test `columns.*` descriptions: `3,073` (of `3,906`)
- **Excluded (`869` knowls + `144` editorial comments + deleted rows):**
  - `type = -2` editorial comments (`144`) and `status = -2` deleted rows (`1,124`) excluded upstream.
  - `9` non-mathematical scratch/template `type = 0` knowls: `content.edit_board`, `lmfdb.external_definitions`, `lmfdb.object_information`, `sage.test`, `test.knowlparam`, `test.suggestions`, `test.text`, `users.edgarcosta.note`, `users.jhs.note`.
  - `27` defunct or test/staging `tables.*` knowls and `833` defunct or test/staging `columns.*` knowls (absent from `meta_tables` or matching `test_*`, `*_test`, `*_old`, `*_new`, `*_temp`, `*_save`, `*_consts`, `*_rand`, `*_poc_test`, `*_test_*`).

### Layer 1 Knowls by Chapter

| Chapter | Knowls |
| --- | ---: |
| Database Schema (`tables.*` + `columns.*`) | 3,217 |
| Modular Forms & Curves | 500 |
| Abstract Groups | 225 |
| Elliptic Curves | 218 |
| Completeness & Sources | 185 |
| Algebraic Geometry & Curves | 140 |
| Number Fields | 137 |
| Genus 2 Curves | 106 |
| L-Functions | 92 |
| Lattices | 83 |
| Abelian Varieties | 82 |
| Local Fields | 79 |
| Characters | 47 |
| LMFDB Guides | 43 |
| Sato-Tate Groups | 40 |
| Galois Groups | 39 |
| Algebra & Foundations | 35 |
| Mod-l Galois Representations | 35 |
| Hypergeometric Motives | 32 |
| Artin Representations | 26 |
| Drinfeld Modules | 23 |
| Belyi Maps | 20 |
| Motives & Representations | 12 |

## Layer 2: Compact Classification Tables (`3,181` items)

| Table / Slice | Items | Scope / Rationale |
| --- | ---: | --- |
| `gps_st0` | 25 | Complete connected Sato-Tate identity components ($\mathrm{ST}^0$) |
| `gps_st` (`weight = 1`) | 465 | 100% of genus 1 (3), genus 2 (52), and genus 3 (410) Sato-Tate groups; excludes 10,000 trivial weight-0 cyclic $\mu_n$ rows |
| `gps_families` | 66 | All named infinite families of finite groups with TeX patterns and Magma constructors |
| `gps_groups` (curated) | 512 | `order <= 63` (319) + non-abelian simple groups (`<= 2e8`) + quasisimple (`<= 200`) + almost simple (`<= 500`); excludes 544k raw groups |
| `gps_transitive` (`n <= 12`) | 475 | 100% of transitive Galois groups of degree 1..12; excludes 512k higher-degree rows |
| `gps_gmodules` | 73 | Complete small Galois modules table |
| `hgcwa_complete` | 14 | Higher-genus curves with automorphisms completeness (genera 2..15) |
| `hgcwa_families` | 42 | Higher-genus curves with automorphisms families |
| `smf_families` | 14 | Siegel modular form spaces |
| `smf_dims` | 72 | Siegel modular form Hilbert-Poincaré dimension formulas |
| `shimura_curves` | 235 | Complete Shimura curves catalog (1 exact upstream duplicate row `206.1-[1,206]` deduplicated) |
| `hgm_motives` | 285 | All hypergeometric motives in LMFDB |
| `cluster_pictures` | 279 | Genus 2 cluster picture classification (base64 PNG blobs omitted) |
| `belyi_passports` (`deg <= 6`) | 107 | Low-degree Belyi passports (degrees 1..6) |
| `hmf_fields` | 400 | Totally real base fields in the Hilbert modular forms database |
| `noncong_modular_form` | 6 | Noncongruence modular form examples |
| `halfmf_forms` | 3 | Half-integral weight modular form spaces |
| `lfunc_rs_knowls` | 6 | L-function provenance and rigor links |
| `inv_dbs` | 28 | LMFDB database groups |
| `inv_tables` | 73 | LMFDB inventory table entries |
| `meta_tables` overview | 1 | Single summary item (`meta:inventory`) listing all 215 table row counts |

## Excluded Multi-Million-Row Raw Object Tables

`90` of `215` `meta_tables` contain `>= 100,000` rows. Largest excluded tables:

| Table | Rows |
| --- | ---: |
| `char_dirichlet` | 562,396,733 |
| `gps_smallhash` | 420,974,694 |
| `gps_subgroup_data` | 275,339,797 |
| `gps_subgroup_search` | 275,339,797 |
| `mf_hecke_traces_eis` | 224,730,242 |
| `mf_hecke_traces` | 184,889,242 |
| `gps_conj_classes` | 177,423,106 |
| `av_fq_pol` | 49,886,088 |
| `mf_twists_cc` | 49,165,089 |
| `gps_char` | 31,371,779 |
| `lfunc_instances` | 24,594,390 |
| `lfunc_lfunctions` | 24,201,424 |
| `lfunc_search` | 24,123,436 |
| `ec_sympow` | 23,338,296 |
| `nf_fields` | 22,761,151 |

## Spot-Check Fixes Applied Before Final Build

Four read-only domain workers verified stratified and per-chapter samples (`ec`, `mf`, `lfunction`, `nf`, `hgm`, `st`, `gg`, `grp`, `ag`, plus 25 stratified items across all kinds) against raw upstream records. Fixes folded directly into `convert-lmfdb-spool.py`:

1. Quote- and brace-aware `}}` scanner in `expand_jinja_macros` so labels containing `^{\mathrm{...}}` (e.g., `mf.siegel`, `mf.siegel.family`, `hmsurface.standard_hmsurfaces`, `modcurve.standard`) never truncate prematurely or swallow adjacent HTML list tags.
2. HTML-to-Markdown conversion runs with math/code spans masked so `<a href="...">$p$-adic</a>` (`field.about`) and unclosed `<ol><li>` lists (`lfunction.selberg_class.axioms`, `nf.reflex_field`) stay intact; trailing quotes stripped from malformed `href=...` attributes (`lfunction.selberg_class`).
3. Escaped literal `|` inside GFM table cells only outside `[[@self/id|label]]` (`rcs.cande.modcurve`), matching `autocrank`'s `protect_math_and_wikilinks` pass.
4. Expanded `\cite{...}` before math splitting and dropped redundant outer brackets (`ec.q.37.b3.bottom`, `ec.q.37.a1.bottom`, `nf.17.1...bottom`) so prose `href` links and citations never emit `[[text](url)]`.
5. Added `number_fields.by_label` resolution in `url_for` (`nf.elkies`, 20 links).
6. Decoded HTML numeric/named entities in both prose and math (`&#1064;` -> `\text{Ш}`, `&#x2113;` / `&#8467;` -> `ℓ`, `&check;` -> `✓`, `&#8210;` -> `‐`), plus uppercase TeX accents (`\"U` -> `Ü`, `lfunction.history.riemanns_memoir`).
7. Added 13 missing 0-arg macros from `lmfdb/templates/base.html` (`AGammaL`, `ASigmaL`, `ASigmaSp`, `PSigmaL`, `PSigmaSp`, `SigmaSp`, `PGOPlus`, `PGOMinus`, `POPlus`, `POMinus`, `PSOPlus`, `PSOMinus`, `mathstrut`) and stripped `KNOWL(...)` inside `notes` `Defines:` (`group.exponent`, `group.torsion`).
8. Fixed `gps_groups` mathematical semantics per `lmfdb/groups/abstract/web_groups.py`: `elementary` is Brauer $p$-elementary (`> 1`), not elementary abelian; `pgroup == 1` is the trivial-group sentinel; `derived_length == 0` on non-solvable groups renders as `not solvable`; `nilpotency_class == -1` renders as `not nilpotent`; `aut_group: null` with non-null `aut_order` renders as `unlabeled (order ...)`; `composition_factors` linked and `schur_multiplier` formatted as abelian invariants.
9. Fixed `gps_st` / `gps_st0` / `gps_transitive` / `gps_gmodules` / `shimura_curves` / `cluster_pictures` / `hgm_motives` / `smf_families`: mapped `old_label` references (`st:1.2.B.1.1a` <-> `st:1.2.B.2.1a`), fixed `1 component` grammar and `st0:1.6.N` stray comma, removed literal `None` (`—`), replaced raw Python list/dict reprs, removed the 280-char truncation on 2 `shimura_curves` models, preserved `~` in `cluster_pictures` locators, and added `req`/`A2` rows on `hgm_motives`.

## Install and Mount Commands

```bash
# Install the converter into autocrank/scripts/
# Converter lives at converters/lmfdb/convert-lmfdb-spool.py

# Mount the compiled pack in any autocrank workspace
cd /path/to/workspace
autocrank spool add dist/lmfdb.spool

# Optional offline rebuild from cache
python3 converters/lmfdb/convert-lmfdb-spool.py cache/lmfdb/cache \
  | autocrank spool import - -o /tmp/lmfdb.spool --strict-edges
autocrank spool lint /tmp/lmfdb.spool --strict
```
