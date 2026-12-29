# `@qseries-modern` Coverage Gap & `autocrank-qseries` Packing-Readiness Report

Read-only audit of `../q-series` (HEAD `9ef2d68`, concurrent ingest/pruning active) paired with the newly built, machine-verified `@qseries-modern` corpus spool.

## 1. Snapshot of `autocrank-qseries` (read-only)

During this run the concurrent `q-series autocrank ingest` agent committed two new threads (`3c11719` `classical-analysis-and-harmonic`, `b253f0d` `multivariable-q-series`) and then ran a pruning pass (`9ef2d68`: "Prune cursory summary cards to prepare atomic decompilation").

At `HEAD = 9ef2d68`:
- **Threads:** 18 total (17 with omitted `status`, defaulting to `active`; `main` is `parked`).
- **Cards:** 70 total (`59 claim`, `7 example`, `4 definition`) across 8 populated threads; 10 threads currently have 0 cards and are staged for atomic decompilation.
- **Library sources:** 26 registered in `library/index.toml` (classical books/memoirs including Andrews 1976, Andrews-Askey-Roy 1999, Berndt 2006, Fine 1988, Flajolet-Sedgewick 2009, Gasper-Rahman 2004, Hirschhorn 2017, Luoto-Mykytiuk-van Willigenburg 2013, Macdonald 1995, MacMahon Memoirs I-VII & Vols. I-II, Pak 2006, Petkovsek-Wilf-Zeilberger 1996, Stanley EC1/EC2/Ch. 7 supp, Wilf 1994, plus Alladi-Garvan 2012).
- **Excerpts:** 71 total, all `status = "verified"`, `0` suspect: `andrews-1976` (54) and `pak-2006` (17). The remaining 22 excerpt directories currently hold 0 `.md` files after `9ef2d68`.
- **Card prose/math hygiene:** `0` unbalanced `$`/`$$` delimiters and `0` raw TeX prose leaks across all 70 cards.

| Thread | Status | Cards | Breakdown |
| :--- | :--- | ---: | :--- |
| `partitions-core` | active | 32 | 26 claim, 3 definition, 3 example |
| `q-pochhammer` | active | 13 | 11 claim, 1 definition, 1 example |
| `theta-and-eta` | active | 7 | 7 claim |
| `plane-and-vector-partitions` | active | 6 | 5 claim, 1 example |
| `partition-asymptotics` | active | 5 | 4 claim, 1 example |
| `partition-congruences` | active | 5 | 4 claim, 1 example |
| `symmetric-functions` | active | 1 | 1 claim |
| `tableaux-and-hooks` | active | 1 | 1 claim |
| `classical-analysis-and-harmonic` | active | 0 | staged |
| `generating-functions` | active | 0 | staged |
| `hall-littlewood-macdonald` | active | 0 | staged |
| `mock-and-false-theta` | active | 0 | staged |
| `modular-forms-and-elliptic` | active | 0 | staged |
| `multivariable-q-series` | active | 0 | staged |
| `representation-theory-and-hecke` | active | 0 | staged |
| `singularity-analysis` | active | 0 | staged |
| `special-functions` | active | 0 | staged |
| `main` | parked | 0 | placeholder |

Note: At the earlier pre-prune snapshot (`72e5eab`), `q-series` held 188 cards and 210 excerpts, including `alladi-garvan-2012` (9 draft excerpts touching Bringmann-Ono and Gordon-McIntosh mock theta surveys), `fine-1988` (9 `ocr_unverified` excerpts), `hirschhorn-2017` (11 draft excerpts including crank), `berndt-2006` (8 `ocr_unverified` excerpts), `macdonald-1995` (14 `ocr_unverified`), `andrews-askey-roy-1999` (17 `ocr_unverified`), and `stanley-ec2` (11 `ocr_unverified`). Expect the concurrent ingest agent to re-populate those 10 staged threads atomically.

## 2. How `@qseries-modern` Complements `autocrank-qseries`

`@qseries-modern` is packaged as a `corpus` spool (`60` items, `16` scope symbols, `64` deps, `93` links, `0` lint defects, `0` scan flags) focusing on post-1988 machinery largely absent from the classical textbook base:

| Chapter | Items | What `@qseries-modern` adds | Overlap check vs `autocrank-qseries` |
| :--- | ---: | :--- | :--- |
| Habiro Ring & Cyclotomic Expansions | 11 | Habiro ring, root-of-unity evaluation/Taylor injectivity, uniqueness, Kontsevich-Zagier $F(q)$ & Fishburn asymptotics, trefoil/figure-eight/twist-knot cyclotomic expansions, unified WRT invariant, $q$-holonomicity | Absent from `autocrank-qseries` (complements `q-pochhammer` and PWZ $q$-holonomic basics). |
| Mock Modular & Appell-Lerch Theory | 13 | Zwegers $\vartheta$, $\mu(u,v;\tau)$, Mordell integral $h(z;\tau)$, completion $\widehat{\mu}$, Bruinier-Funke $\xi_k$ & pairing, indefinite thetas of signature $(r-1,1)$, 3rd/5th-order mock theta realizations, Bringmann-Ono (2006, 2010), Zagier Hurwitz $H(\tau)$ | Classical Fine $F(a,b;t)$ and universal $g_2/g_3$ live in `mock-and-false-theta` (currently staged); zero duplication of Fine/Watson classical proofs. |
| Quantum Modular Forms & False Theta Functions | 11 | Zagier (2010) definition, unary weight-$3/2$ Eichler integrals, Lawrence-Zagier $\Sigma(2,3,5)$, quantum modularity of $F(q)$, Hikami torus links, Rogers false thetas, Bringmann-Nazaroglu (2019), Folsom-Ono-Rhoades (2013), ADH $\sigma(q)$, higher-depth QMFs | Absent as a unified theory in `autocrank-qseries`. |
| Nahm Sums, Rogers Dilogarithm & Modularity | 12 | Rogers dilogarithm & 5-term identity, Bloch group $\mathcal{B}(F)$ & $D(z)$, Nahm equation, naive vs refined conjecture, leading asymptotics & $c_{\mathrm{eff}}$, Zagier's 7 rank-1 triples (+ Slater mod-20 components), rank-2 mod-7 Nahm system, Vlasenko-Zwegers (2011) counterexample, Garoufalidis-Zagier (2021), Calegari-Garoufalidis-Zagier (2023) | Absent from `autocrank-qseries` (cross-references Andrews-Gordon in `theta-and-eta` for $k=3$). |
| Modern Partition & q-Series Advances | 13 | Andrews `spt(n)` & Garvan prime-power congruences, Bringmann `spt` Maass form, Ono (2000) & Folsom-Kent-Ono, Mahlburg (2005) crank congruences $\forall \ell \ge 5$, Bringmann-Lovejoy overpartition rank, ASW (1999) $A_2$ Bailey lemma, Warnaar (2023) $A_2$ Bailey tree, Capparelli, Kanade-Russell mod 9 ($I_1,I_2,I_3$), Andrews-Warnaar (2007) partial theta product, DeSalvo-Pak & Bessenrodt-Ono, GORZ (2019) Jensen polynomials | Intentionally omits classical Andrews-Garvan crank mod 5, 7, 11 (covered in `partition-congruences`) and Rademacher's series (covered in `partition-asymptotics`). |

**Symbol collision check:** Exact intersection between `q-series/conventions.toml` symbol keys (`basic_hypergeom`, `bilateral_hypergeom`, `coeff_extract`, `fine_F`, `hypergeom`, `partition`, `q_binomial`, `q_multinomial`, `q_pochhammer`, `symmetric_functions`) and `@qseries-modern` scope stems (`qpoch`, `qbin`, `habiro`, `cyclotomic`, `appell_lerch`, `jacobi_theta`, `dedekind_eta`, `shadow_op`, `eichler_int`, `rogers_dilog`, `dilog`, `bloch_group`, `nahm_sum`, `spt`, `sl2z`, `ord_val`) is empty (`[]`).

## 3. Packing-Readiness Considerations for `autocrank-qseries`

Before running `autocrank spool pack` on `autocrank-qseries` once the concurrent ingest/decompilation finishes:

1. **Thread status (`settled` vs `active`):** Per `src/workspace_ops/spool_ops.rs:820-836`, calling `autocrank spool pack -o ...` without explicit thread slugs packs only `status = "settled"` threads and bails with `"no threads to pack"` when none are settled. Currently all 17 non-`main` threads omit `status` (defaulting to `active`). Either settle finished threads (via `autocrank thread settle`) or pass explicit slugs to `spool pack`.
2. **Wait for atomic decompilation of the 10 empty threads:** Packing now would produce an incomplete `cards` pack missing `generating-functions`, `mock-and-false-theta`, `modular-forms-and-elliptic`, `multivariable-q-series`, `classical-analysis-and-harmonic`, `hall-littlewood-macdonald`, `representation-theory-and-hecke`, `singularity-analysis`, `special-functions`, and the rest of `symmetric-functions` / `tableaux-and-hooks`.
3. **Excerpt verification status before packing/citing:** Right now all 71 surviving excerpts are `verified`. As new excerpts from scanned PDFs (`berndt-2006`, `fine-1988`, `macdonald-1995`, `andrews-askey-roy-1999`, `stanley-ec2`) are re-ingested, remember `ocr_unverified` / `draft` flags need visual verification and human sign-off (`autocrank source verify-excerpt`) before treating them as settled dependencies.
4. **Canonical pack name & multi-thread IDs:** `spool pack` defaults `name` to the slugified workspace name (`q-series`) and sets `kind = "cards"` (versus `qseries-modern` which has `kind = "corpus"`). When packing more than one thread, item IDs are automatically prefixed `<thread>:<card>` (`spool_ops.rs:870-876`).
5. **Post-pack gate:** Run `autocrank spool lint <out>.spool --strict` and `autocrank spool inspect <out>.spool --sample 15 --strategy stratified --full` after packing; also note `qseries-modern` cites `autocrank-qseries/threads/...` in plain notes prose rather than `[[@self/...]]` links, so both packs stand independently with zero broken links.

## 4. Suggested Follow-up Topics (Next Revision of `@qseries-modern`)

- **Nahm rank 2/3 & Kanade-Russell mod 12:** Add verified explicit sum-product identities for the Kanade-Russell mod 12 family (Bringmann-Jennings-Shaffer-Mahlburg 2020) and `A = [[4/3, 2/3], [2/3, 4/3]]` explicit modular product forms (Zagier 2007 Table 2 / Vlasenko-Zwegers 2011).
- **Explicit $\widehat{Z}(q)$ invariants of plumbed 3-manifolds:** Gukov-Pei-Putrov-Vafa (2017/2020) homological blocks and their quantum/false-theta modularity for Brieskorn spheres.
- **Refined log-concavity & higher Turán inequalities:** Chen-Jia-Wang (2019) proof of the third-order Turán inequality for $p(n)$ (bridging `mp-12` and `mp-13`).

## 5. Commands to Mount `@qseries-modern` Alongside `autocrank-qseries`

Once the concurrent ingest finishes (never run while the other agent is committing):

```bash
# 1. Mount @qseries-modern (corpus spool; cited in card frontmatter `sources`)
autocrank spool add dist/qseries-modern.spool

# 2. Verify mount status & search across the new pack
autocrank spool list
autocrank search "Kanade-Russell" --spool qseries-modern
autocrank show @qseries-modern/hab-06

# 3. Later, once autocrank-qseries threads are settled, pack & lint the classical cards spool:
autocrank spool pack -o qseries-classical.spool --name qseries-classical --version 1.0.0
autocrank spool lint qseries-classical.spool --strict
autocrank spool inspect qseries-classical.spool --sample 15 --strategy stratified --full
```

If you want `qseries-modern` installed from a portable repo path later, copy `qseries-modern.spool` to a shared release folder or host it over HTTPS before running `autocrank spool add` (or keep it in the machine-local blob store via `sha256:6528f2b57a2d...`).
