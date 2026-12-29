#!/usr/bin/env python3
"""
Machine verification suite for the @qseries-modern .spool reference pack.
Verifies exact q-series identities to O(q^40)-O(q^60), cyclotomic knot expansions,
q-holonomic recurrences, Zwegers Appell-Lerch / Mordell / completion laws,
mock theta functions, Hurwitz class number modularity, Lawrence-Zagier radial limits,
Rogers false theta identities, Andrews-Dyson-Hickerson sigma(q), Folsom-Ono-Rhoades
radial cancellations, Rogers dilogarithm & Nahm sums, spt(n), overpartition rank,
Capparelli, Kanade-Russell mod 9, Andrews-Warnaar partial theta, DeSalvo-Pak,
Bessenrodt-Ono, and Jensen polynomials.
"""

from __future__ import annotations

import cmath
import json
import math
from fractions import Fraction
from pathlib import Path
import mpmath as mp
import sympy as sp

mp.mp.dps = 40

# ---------------------------------------------------------------------------
# Exact truncated power series & Laurent polynomial helpers
# ---------------------------------------------------------------------------

def poly_mul(a: list, b: list, N: int) -> list:
    zero = type(a[0])(0) if a else 0
    out = [zero] * N
    la, lb = min(len(a), N), min(len(b), N)
    for i in range(la):
        ai = a[i]
        if not ai:
            continue
        lim = min(lb, N - i)
        for j in range(lim):
            bj = b[j]
            if bj:
                out[i + j] += ai * bj
    return out


def poly_inv(a: list, N: int) -> list:
    if isinstance(a[0], Fraction):
        inv0 = Fraction(1, 1) / a[0]
        out = [Fraction(0)] * N
        out[0] = inv0
        for n in range(1, N):
            s = Fraction(0)
            for k in range(1, min(n + 1, len(a))):
                if a[k]:
                    s += a[k] * out[n - k]
            out[n] = -s * inv0
        return out
    assert a[0] in (1, -1)
    inv0 = a[0]
    out = [0] * N
    out[0] = inv0
    for n in range(1, N):
        s = 0
        for k in range(1, min(n + 1, len(a))):
            if a[k]:
                s += a[k] * out[n - k]
        out[n] = -s * inv0
    return out


def poly_div(a: list, b: list, N: int) -> list:
    return poly_mul(a, poly_inv(b, N), N)


def qpoch_poly(sign_a: int, a_exp: int, step: int, count: int, N: int) -> list:
    p = [0] * N
    p[0] = 1
    for k in range(count):
        e = a_exp + k * step
        if e >= N:
            break
        for i in range(N - 1, e - 1, -1):
            p[i] -= sign_a * p[i - e]
    return p


def qpoch_inf(sign_a: int, a_exp: int, step: int, N: int) -> list:
    p = [0] * N
    p[0] = 1
    e = a_exp
    while e < N:
        for i in range(N - 1, e - 1, -1):
            p[i] -= sign_a * p[i - e]
        e += step
    return p


def poly_shift(p: list, shift: int, N: int) -> list:
    out = [0] * N
    for i, c in enumerate(p):
        j = i + shift
        if 0 <= j < N:
            out[j] = c
    return out


def poly_add(a: list, b: list, N: int, sb: int = 1) -> list:
    return [(a[i] if i < len(a) else 0) + sb * (b[i] if i < len(b) else 0) for i in range(N)]


def laurent_mul(a: dict[int, int], b: dict[int, int]) -> dict[int, int]:
    out: dict[int, int] = {}
    for ea, ca in a.items():
        if ca:
            for eb, cb in b.items():
                if cb:
                    out[ea + eb] = out.get(ea + eb, 0) + ca * cb
    return {e: c for e, c in out.items() if c != 0}


def laurent_add(a: dict[int, int], b: dict[int, int], sb: int = 1) -> dict[int, int]:
    out = dict(a)
    for e, c in b.items():
        nv = out.get(e, 0) + sb * c
        if nv:
            out[e] = nv
        elif e in out:
            del out[e]
    return out


def partitions_list(n: int) -> list[tuple[int, ...]]:
    res: list[tuple[int, ...]] = []
    def rec(rem: int, maxp: int, cur: list[int]):
        if rem == 0:
            res.append(tuple(cur))
            return
        for p in range(min(rem, maxp), 0, -1):
            cur.append(p)
            rec(rem - p, p, cur)
            cur.pop()
    rec(n, n, [])
    return res


def partition_counts(N: int) -> list[int]:
    return poly_inv(qpoch_inf(1, 1, 1, N), N)


RESULTS: list[dict] = []


def check(item_id: str, name: str, fn):
    try:
        detail = fn()
        RESULTS.append({"item_id": item_id, "name": name, "status": "PASS", "detail": detail})
        print(f"[PASS] {item_id:13s} | {name}: {detail}")
    except Exception as exc:
        RESULTS.append({"item_id": item_id, "name": name, "status": "FAIL", "detail": str(exc)})
        print(f"[FAIL] {item_id:13s} | {name}: {type(exc).__name__}: {exc}")


def main():
    # =======================================================================
    # Chapter 1: Habiro Ring & Cyclotomic Expansions
    # =======================================================================

    def v_hab04():
        def F_at(zeta: complex, m: int) -> complex:
            s, prod = 0j, 1 + 0j
            for n in range(m):
                s += prod
                prod *= (1 - zeta ** (n + 1))
            return s
        assert abs(F_at(1, 1) - 1) < 1e-12
        assert abs(F_at(-1, 2) - 3) < 1e-12
        z3 = cmath.exp(2j * math.pi / 3)
        assert abs(F_at(z3, 3) - (5 - z3)) < 1e-12
        assert abs(F_at(1j, 4) - (8 - 3j)) < 1e-12
        z6 = cmath.exp(2j * math.pi / 6)
        assert abs(F_at(z6, 6) - (17 - 13 * z6)) < 1e-12
        return "F(1)=1, F(-1)=3, F(zeta_3)=5-zeta_3, F(i)=8-3i, F(zeta_6)=17-13*zeta_6"

    check("hab-04", "Kontsevich-Zagier F(zeta_m) exact values", v_hab04)

    def v_hab05():
        M = 12
        def fps_mul(a, b):
            out = [Fraction(0)] * M
            for i in range(M):
                if a[i]:
                    for j in range(M - i):
                        out[i + j] += a[i] * b[j]
            return out

        F_t, prod = [Fraction(0)] * M, [Fraction(0)] * M
        prod[0] = Fraction(1)
        for n in range(M):
            for i in range(M):
                F_t[i] += prod[i]
            k = n + 1
            fac = [Fraction(0)] * M
            for j in range(1, M):
                fac[j] = -((-Fraction(k)) ** j) / math.factorial(j)
            prod = fps_mul(prod, fac)

        def chi12(n):
            r = n % 12
            return 1 if r in (1, 11) else (-1 if r in (5, 7) else 0)

        def bern_poly(k: int, x: Fraction) -> Fraction:
            K = k + 2
            den = [Fraction(1, math.factorial(j + 1)) for j in range(K)]
            inv = [Fraction(0)] * K
            inv[0] = Fraction(1)
            for m in range(1, K):
                inv[m] = -sum(den[j] * inv[m - j] for j in range(1, m + 1))
            B = [inv[j] * math.factorial(j) for j in range(k + 1)]
            return sum(math.comb(k, j) * B[j] * (x ** (k - j)) for j in range(k + 1))

        def L_neg(k: int) -> Fraction:
            return -Fraction(12 ** k, k + 1) * sum(chi12(a) * bern_poly(k + 1, Fraction(a, 12)) for a in range(1, 13))

        g_t = [Fraction((-1) ** m, (24 ** m) * math.factorial(m)) * Fraction(-1, 2) * L_neg(2 * m + 1) for m in range(M)]
        exp_t24 = [Fraction(1, (24 ** j) * math.factorial(j)) for j in range(M)]
        assert F_t == fps_mul(exp_t24, g_t)

        # Fishburn coefficients [x^n] F(1-x): [1, 1, 2, 5, 15, 53, 217]
        Fx, px = [Fraction(0)] * 7, [Fraction(0)] * 7
        px[0] = Fraction(1)
        for n in range(7):
            for i in range(7):
                Fx[i] += px[i]
            fac = [Fraction(0)] * 7
            for j in range(1, min(n + 2, 7)):
                fac[j] = -((-1) ** j) * math.comb(n + 1, j)
            nxt = [Fraction(0)] * 7
            for i in range(7):
                for j in range(7 - i):
                    nxt[i + j] += px[i] * fac[j]
            px = nxt
        assert [int(x) for x in Fx] == [1, 1, 2, 5, 15, 53, 217]
        Tn = [int(F_t[n] * math.factorial(n)) for n in range(6)]
        assert Tn == [1, 1, 3, 19, 207, 3451]
        return f"F(e^-t) == L-series asymp to O(t^{M}); n![t^n]={Tn}; Fishburn [x^n]F(1-x)=[1,1,2,5,15,53,217]"

    check("hab-05", "Zagier strange identity asymptotic expansion", v_hab05)

    def v_hab06_11():
        def trefoil_habiro(N: int, sign_exp: int = -1) -> dict[int, int]:
            total, prod = {}, {0: 1}
            for n in range(N):
                e = sign_exp * n * (n + 3) // 2
                s = (-1) ** n
                total = laurent_add(total, {k + e: s * v for k, v in prod.items()})
                prod = laurent_mul(prod, laurent_add({N: 1, -N: 1}, {n + 1: -1, -(n + 1): -1}))
            return total

        def trefoil_rj(N: int) -> dict[int, int]:
            num: dict[int, int] = {}
            for i in range(N):
                r = -(N - 1) + 2 * i
                e1 = 6 * r * r + 10 * r + 2 - 6 * (N * N - 1)
                e2 = 6 * r * r - 2 * r - 2 - 6 * (N * N - 1)
                num[e1] = num.get(e1, 0) + 1
                num[e2] = num.get(e2, 0) - 1
            work = {k: v for k, v in num.items() if v}
            quot: dict[int, int] = {}
            while work:
                hi = max(work)
                c = work.pop(hi)
                quot[hi - 2 * N] = quot.get(hi - 2 * N, 0) + c
                rem_e = hi - 4 * N
                nv = work.get(rem_e, 0) + c
                if nv:
                    work[rem_e] = nv
                elif rem_e in work:
                    del work[rem_e]
            assert all(k % 4 == 0 for k in quot)
            return {k // 4: v for k, v in quot.items()}

        assert trefoil_habiro(1, -1) == {0: 1}
        assert trefoil_habiro(2, -1) == {-1: 1, -3: 1, -4: -1}
        for N in range(1, 6):
            assert trefoil_habiro(N, -1) == trefoil_rj(N)
        # Verify J_N(3_1^l; zeta_N) == zeta_N * F(zeta_N) for N = 1..12!
        for N in range(1, 13):
            z = cmath.exp(2j * math.pi / N)
            jv = sum(c * z ** e for e, c in trefoil_habiro(N, -1).items())
            fv, pr = 0j, 1 + 0j
            for n in range(N):
                fv += pr
                pr *= (1 - z ** (n + 1))
            assert abs(jv - z * fv) < 1e-9
        # Verify right-handed dual q-Pochhammer form:
        for N in range(1, 5):
            total, p1, p2 = {}, {0: 1}, {0: 1}
            for n in range(N):
                total = laurent_add(total, {k + n: v for k, v in laurent_mul(p1, p2).items()})
                p1 = laurent_mul(p1, laurent_add({0: 1}, {n + 1 - N: -1}))
                p2 = laurent_mul(p2, laurent_add({0: 1}, {n + 1 + N: -1}))
            assert total == trefoil_habiro(N, +1)
        return "Habiro-Masbaum J_N(3_1;q)==Rosso-Jones N=1..5; dual q-Poch N=1..4; J_N(3_1^l;zeta_N)==zeta_N*F(zeta_N) N=1..12"

    check("hab-06,11", "Trefoil Habiro-Masbaum, Rosso-Jones, and F(zeta_N)", v_hab06_11)

    def v_hab07():
        def fig8(N: int) -> dict[int, int]:
            total, prod = {}, {0: 1}
            for n in range(N):
                total = laurent_add(total, prod)
                prod = laurent_mul(prod, laurent_add({N: 1, -N: 1}, {n + 1: -1, -(n + 1): -1}))
            return total

        assert fig8(2) == {2: 1, 1: -1, 0: 1, -1: -1, -2: 1}
        for N in range(1, 6):
            h = fig8(N)
            assert h == {-k: v for k, v in h.items()}  # amphichiral
            z = cmath.exp(2j * math.pi / N)
            jv = sum(c * z ** e for e, c in h.items())
            kv, pr = 0.0, 1 + 0j
            for n in range(N):
                kv += abs(pr) ** 2
                pr *= (1 - z ** (n + 1))
            assert abs(jv - kv) < 1e-9
        # Check Kashaev Volume Conjecture with subleading (3/2) log N correction at N=150!
        N0 = 150
        z = cmath.exp(2j * math.pi / N0)
        kv, pr = 0.0, 1 + 0j
        for n in range(N0):
            kv += abs(pr) ** 2
            pr *= (1 - z ** (n + 1))
        vol_corr = 2 * math.pi / N0 * (math.log(kv) - 1.5 * math.log(N0))
        assert abs(vol_corr - 2.02988321) < 0.08
        return f"4_1 amphichiral N=1..5, Kashaev==J_N(zeta_N), N=150 vol_corr={vol_corr:.4f} (true 2.0299)"

    check("hab-07", "Figure-eight colored Jones & Kashaev invariant", v_hab07)

    def v_hab09():
        t = sp.Symbol('t')  # t = q^{1/2}
        def br(m):
            return t**m - t**(-m)
        def brf(m):
            r = sp.Integer(1)
            for j in range(1, m + 1):
                r *= br(j)
            return r
        def masbaum_cpn(p, n):
            s = sp.Integer(0)
            for k in range(n + 1):
                s += (-1)**k * t**(2 * p * k * (k + 1)) * br(2 * k + 1) * brf(2 * n + 1) / (brf(n - k) * brf(n + k + 1))
            return sp.cancel(s * brf(n) / brf(2 * n + 1) * t**(n * (n + 3) // 2))

        for n in range(5):
            assert masbaum_cpn(0, n) == (1 if n == 0 else 0)
            assert masbaum_cpn(-1, n) == 1
            assert sp.cancel(masbaum_cpn(1, n) - ((-1)**n * t**(n * (n + 3)))) == 0
        j2_52 = sp.expand(masbaum_cpn(2, 0) + masbaum_cpn(2, 1) * (t**4 + t**(-4) - t**2 - t**(-2)))
        assert sp.expand(j2_52 - (t**2 - t**4 + 2*t**6 - t**8 + t**10 - t**12)) == 0
        return "Masbaum (2003) C_{p,n}(q) verified n=0..4 for K_0, K_{-1}=4_1, K_1=3_1, and J_2(K_2=5_2)"

    check("hab-09", "Masbaum twist knot cyclotomic coefficients C_{p,n}", v_hab09)

    def v_hab10():
        t = sp.Symbol('t')
        def tref_r(N):
            tot, prod = 0, 1
            for n in range(N):
                tot += (-1)**n * t**(n * (n + 3)) * prod
                prod *= (t**(2 * N) + t**(-2 * N) - t**(2 * (n + 1)) - t**(-2 * (n + 1)))
            return sp.expand(tot)
        for N in range(2, 7):
            uN = sp.expand((t**N - t**(-N)) * tref_r(N))
            uNm1 = sp.expand((t**(N - 1) - t**(-(N - 1))) * tref_r(N - 1))
            lhs = sp.expand(uN + t**(6 * N - 3) * uNm1)
            rhs = sp.expand(t**(3 * (N - 1)) * (t**(2 * N - 1) - t**(-(2 * N - 1))))
            assert lhs == rhs
        return "Trefoil q-holonomic u_N + q^{3N-3/2} u_{N-1} == q^{3(N-1)/2}(q^{N-1/2}-q^{-(N-1/2)}) verified N=2..6"

    check("hab-10", "q-Holonomic recurrence for colored Jones of 3_1", v_hab10)

    # =======================================================================
    # Chapter 2: Mock Modular & Appell-Lerch Theory
    # =======================================================================

    def v_mm01_05():
        def theta(z, tau, K=40):
            s = mp.mpc(0)
            for n in range(-K, K + 1):
                nu = mp.mpf(n) + mp.mpf('0.5')
                s += mp.exp(mp.pi * 1j * nu * nu * tau + 2 * mp.pi * 1j * nu * (z + mp.mpf('0.5')))
            return s
        def eta(tau, K=60):
            q = mp.exp(2 * mp.pi * 1j * tau)
            p = mp.exp(mp.pi * 1j * tau / 12)
            for n in range(1, K + 1):
                p *= (1 - q ** n)
            return p
        def mu(u, v, tau, K=40):
            q = mp.exp(2 * mp.pi * 1j * tau)
            e2u, e2v = mp.exp(2 * mp.pi * 1j * u), mp.exp(2 * mp.pi * 1j * v)
            s = sum(((-1) ** n) * (q ** (mp.mpf(n * (n + 1)) / 2)) * (e2v ** n) / (1 - e2u * (q ** n)) for n in range(-K, K + 1))
            return mp.exp(mp.pi * 1j * u) / theta(v, tau, K) * s
        def R_fn(u, tau, K=40):
            y = mp.im(tau)
            a = mp.im(u) / y
            s = mp.mpc(0)
            for n in range(-K, K + 1):
                nu = mp.mpf(n) + mp.mpf('0.5')
                arg = mp.sqrt(mp.pi) * (nu + a) * mp.sqrt(2 * y)
                # Use erfc to avoid catastrophic cancellation in sgn(nu) - erf(arg)
                if nu > 0:
                    coef = mp.erfc(arg)
                else:
                    coef = -mp.erfc(-arg)
                s += coef * ((-1) ** n) * mp.exp(-mp.pi * 1j * nu * nu * tau - 2 * mp.pi * 1j * nu * u)
            return s
        def mu_hat(u, v, tau, K=40):
            return mu(u, v, tau, K) + mp.mpc(0, '0.5') * R_fn(u - v, tau, K)
        def mordell_h(z, tau):
            return mp.quad(lambda x: mp.exp(mp.pi * 1j * tau * x * x - 2 * mp.pi * z * x) / mp.cosh(mp.pi * x), [-mp.inf, -2, 0, 2, mp.inf])

        tau = mp.mpc('0.23', '0.78')
        u, v, z = mp.mpc('0.17', '0.11'), mp.mpc('-0.31', '0.09'), mp.mpc('0.13', '-0.05')
        q = mp.exp(2 * mp.pi * 1j * tau)
        jtp = -1j * (q ** (mp.mpf(1) / 8)) * mp.exp(-mp.pi * 1j * z)
        for n in range(1, 50):
            jtp *= (1 - q ** n) * (1 - mp.exp(2 * mp.pi * 1j * z) * q ** (n - 1)) * (1 - mp.exp(-2 * mp.pi * 1j * z) * q ** n)
        assert abs(theta(z, tau) - jtp) < mp.mpf('1e-35'), "theta jtp"
        assert abs(mu(u, v, tau) - mu(v, u, tau)) < mp.mpf('1e-35'), "mu sym"
        tau_qp_err = abs(
            mu(u, v, tau)
            + mp.exp(-2 * mp.pi * 1j * (u - v) - mp.pi * 1j * tau) * mu(u + tau, v, tau)
            + 1j * mp.exp(-mp.pi * 1j * (u - v) - mp.pi * 1j * tau / 4)
        )
        assert tau_qp_err < mp.mpf('1e-35'), f"mu tau-quasi-periodicity err={tau_qp_err}"
        lhs_shift = mu(u + z, v + z, tau) - mu(u, v, tau)
        rhs_shift = (1j * (eta(tau) ** 3) * theta(u + v + z, tau) * theta(z, tau)) / (
            theta(u, tau) * theta(v, tau) * theta(u + z, tau) * theta(v + z, tau)
        )
        assert abs(lhs_shift - rhs_shift) < mp.mpf('1e-35'), "mu shift"
        s_err = abs(mu_hat(u / tau, v / tau, -1 / tau, 60) + mp.sqrt(-1j * tau) * mp.exp(-mp.pi * 1j * (u - v) ** 2 / tau) * mu_hat(u, v, tau, 60))
        assert s_err < mp.mpf('1e-30'), f"mu_hat S err={s_err}"
        t_err = abs(mu_hat(u, v, tau + 1) - mp.exp(-mp.pi * 1j / 4) * mu_hat(u, v, tau))
        assert t_err < mp.mpf('1e-25'), f"mu_hat T err={t_err}"
        h_err = abs(mordell_h(z, tau) + mordell_h(z + 1, tau) - (2 / mp.sqrt(-1j * tau)) * mp.exp(mp.pi * 1j * (z + mp.mpf('0.5')) ** 2 / tau))
        assert h_err < mp.mpf('1e-30'), f"h err={h_err}"
        # Regression check (mm-05): Zwegers Theorem 1.16 Eichler integral & g_{1/2, 1/2}(tau) == i * eta(tau)^3
        def g_ab(aa, bb, t, K=40):
            return sum((n + aa) * mp.exp(mp.pi * 1j * (n + aa) ** 2 * t + 2 * mp.pi * 1j * (n + aa) * bb) for n in range(-K, K + 1))
        g_half_err = abs(g_ab(mp.mpf('0.5'), mp.mpf('0.5'), tau) - 1j * (eta(tau) ** 3))
        assert g_half_err < mp.mpf('1e-35'), f"g_{{1/2,1/2}} err={g_half_err}"
        a_t, b_t = mp.mpf('0.19'), mp.mpf('0.37')
        lhs_116 = -mp.exp(-mp.pi * 1j * a_t * a_t * tau + 2 * mp.pi * 1j * a_t * (b_t + mp.mpf('0.5'))) * R_fn(a_t * tau - b_t, tau)
        rhs_116 = mp.quad(
            lambda t: g_ab(a_t + mp.mpf('0.5'), b_t + mp.mpf('0.5'), -mp.conj(tau) + 1j * t) * (t + 2 * mp.im(tau)) ** (-mp.mpf('0.5')) * 1j,
            [0, 1, 5, 20, mp.inf],
        )
        thm116_err = abs(lhs_116 - rhs_116)
        assert thm116_err < mp.mpf('1e-35'), f"Thm 1.16 err={thm116_err}"
        return f"theta JTP, mu sym/shift, g_{{1/2,1/2}}=i*eta^3, Thm 1.16 <1e-35; mu_hat S err={float(s_err):.1e}, T err={float(t_err):.1e}; Mordell h err={float(h_err):.1e}"

    check("mm-01..05", "Zwegers theta, mu, Mordell h, completion mu_hat", v_mm01_05)

    def v_mm08():
        N = 55
        f_q = [0] * N
        for n in range(N):
            if n * n >= N:
                break
            den = qpoch_poly(-1, 1, 1, n, N)
            f_q = poly_add(f_q, poly_shift(poly_inv(poly_mul(den, den, N), N), n * n, N), N)
        lam = [0] * N
        lam[0] = 1
        for n in range(1, N):
            e = n * (3 * n + 1) // 2
            if e >= N:
                break
            s = 4 * ((-1) ** n)
            for k in range((N - 1 - e) // n + 1):
                lam[e + k * n] += s * ((-1) ** k)
        assert f_q == poly_mul(poly_inv(qpoch_inf(1, 1, 1, N), N), lam, N)

        om_q = [0] * N
        for n in range(N):
            e = 2 * n * (n + 1)
            if e >= N:
                break
            den = qpoch_poly(1, 1, 2, n + 1, N)
            om_q = poly_add(om_q, poly_shift(poly_inv(poly_mul(den, den, N), N), e, N), N)
        om_s = [0] * N
        for n in range(-N, N + 1):
            e = 3 * n * n + 3 * n
            if e >= N:
                continue
            sgn, m = (-1) ** n, 2 * n + 1
            if m > 0:
                for k in range((N - 1 - e) // m + 1):
                    om_s[e + k * m] += sgn
            else:
                mm = -m
                e2 = e + mm
                if e2 < N:
                    for k in range((N - 1 - e2) // mm + 1):
                        om_s[e2 + k * mm] -= sgn
        assert om_q == poly_mul(poly_inv(qpoch_inf(1, 2, 2, N), N), om_s, N)

        phi_q, psi_q = [0] * N, [0] * N
        for n in range(N):
            if n * n >= N:
                break
            phi_q = poly_add(phi_q, poly_shift(poly_inv(qpoch_poly(-1, 2, 2, n, N), N), n * n, N), N)
            if n >= 1:
                psi_q = poly_add(psi_q, poly_shift(poly_inv(qpoch_poly(1, 1, 2, n, N), N), n * n, N), N)
        phi_m = [((-1) ** i) * phi_q[i] for i in range(N)]
        psi_m = [((-1) ** i) * psi_q[i] for i in range(N)]
        rhs_3 = poly_div(qpoch_inf(1, 1, 1, N), poly_mul(qpoch_inf(-1, 1, 1, N), qpoch_inf(-1, 1, 1, N), N), N)
        assert poly_add([2 * x for x in phi_m], f_q, N, sb=-1) == rhs_3
        assert poly_add(f_q, [4 * x for x in psi_m], N) == rhs_3
        # Direct 40-digit verification of exact Zwegers mu-realizations for f(q) and omega(q):
        def th_z(z, t, K=40):
            return sum(mp.exp(1j * mp.pi * (n + mp.mpf('0.5'))**2 * t + 2j * mp.pi * (n + mp.mpf('0.5')) * (z + mp.mpf('0.5'))) for n in range(-K, K + 1))
        def mu_z(u, v, t, K=40):
            s = sum(((-1)**n) * mp.exp(1j * mp.pi * n * (n + 1) * t + 2j * mp.pi * n * v) / (1 - mp.exp(2j * mp.pi * (n * t + u))) for n in range(-K, K + 1))
            return mp.exp(1j * mp.pi * u) / th_z(v, t, K) * s
        def eta_z(t, K=160):
            qq = mp.exp(2j * mp.pi * t)
            p = mp.exp(1j * mp.pi * t / 12)
            for k in range(1, K + 1):
                p *= (1 - qq**k)
            return p
        tau0 = mp.mpc('0.17', '0.83')
        q0 = mp.exp(2j * mp.pi * tau0)
        f_num = sum(q0**(n * n) / mp.fprod(1 + q0**k for k in range(1, n + 1))**2 for n in range(45))
        om_num = sum(q0**(2 * n * n + 2 * n) / mp.fprod(1 - q0**(2 * k + 1) for k in range(n + 1))**2 for n in range(35))
        f_mu_err = abs(mp.exp(-1j * mp.pi * tau0 / 12) * f_num - (-4 * mp.exp(-1j * mp.pi * tau0 / 3) * mu_z(mp.mpf('0.5'), tau0, 3 * tau0) - eta_z(3 * tau0)**4 / (eta_z(tau0) * eta_z(6 * tau0)**2)))
        om_mu_err = abs(mp.exp(4j * mp.pi * tau0 / 3) * om_num - (-2j * mp.exp(-1j * mp.pi * tau0 / 6) * mu_z(3 * tau0, 2 * tau0, 6 * tau0) + eta_z(6 * tau0)**4 / (eta_z(2 * tau0) * eta_z(3 * tau0)**2)))
        assert f_mu_err < mp.mpf('1e-35') and om_mu_err < mp.mpf('1e-35'), (f_mu_err, om_mu_err)
        return f"f(q) & omega(q) Lambert, Ramanujan relations to O(q^{N}); exact mu+eta-quotient errs={float(f_mu_err):.1e}, {float(om_mu_err):.1e}"

    check("mm-08", "3rd-order mock theta Appell-Lerch & Ramanujan relations", v_mm08)

    def v_mm09():
        # Zwegers signature-(1,1) indefinite theta completion S-modularity for even unimodular Q(n1,n2)=n1*n2
        def th_indef(a, b, c1, c2, tau, K=18):
            y = mp.im(tau)
            s = mp.mpc(0)
            for m1 in range(-K, K + 1):
                n1 = m1 + a[0]
                for m2 in range(-K, K + 1):
                    n2 = m2 + a[1]
                    w1 = (c1[0] * n2 + c1[1] * n1) / mp.sqrt(-c1[0] * c1[1]) * mp.sqrt(y)
                    w2 = (c2[0] * n2 + c2[1] * n1) / mp.sqrt(-c2[0] * c2[1]) * mp.sqrt(y)
                    if w1 > 0 and w2 > 0:
                        coef = mp.erfc(mp.sqrt(mp.pi) * w2) - mp.erfc(mp.sqrt(mp.pi) * w1)
                    elif w1 < 0 and w2 < 0:
                        coef = mp.erfc(-mp.sqrt(mp.pi) * w1) - mp.erfc(-mp.sqrt(mp.pi) * w2)
                    else:
                        coef = mp.erf(mp.sqrt(mp.pi) * w1) - mp.erf(mp.sqrt(mp.pi) * w2)
                    s += coef * mp.exp(2 * mp.pi * 1j * (n1 * b[1] + n2 * b[0]) + 2 * mp.pi * 1j * tau * (n1 * n2))
            return s
        tau = mp.mpc('0.17', '0.93')
        a = (mp.mpf('0.25'), mp.mpf('0.33'))
        b = (mp.mpf('0.15'), mp.mpf('-0.20'))
        c1, c2 = (mp.mpf(1), mp.mpf(-1)), (mp.mpf(1), mp.mpf(-2))
        lhs = th_indef(a, b, c1, c2, -1 / tau)
        rhs = tau * mp.exp(2 * mp.pi * 1j * (a[0] * b[1] + a[1] * b[0])) * th_indef(b, (-a[0], -a[1]), c1, c2, tau)
        err = abs(lhs - rhs)
        assert err < mp.mpf('1e-28'), f"sig(1,1) S-err={err}"
        return f"Zwegers signature-(1,1) indefinite theta S-law err={float(err):.2e}"

    check("mm-09", "Zwegers signature-(1,1) indefinite theta S-modularity", v_mm09)

    def v_mm10():
        N = 50
        f0, chi0, F0, phi0 = [0] * N, [0] * N, [0] * N, [0] * N
        for n in range(N):
            if n * n < N:
                f0 = poly_add(f0, poly_shift(poly_inv(qpoch_poly(-1, 1, 1, n, N), N), n * n, N), N)
                phi0 = poly_add(phi0, poly_shift(qpoch_poly(-1, 1, 2, n, N), n * n, N), N)
            if 2 * n * n < N:
                F0 = poly_add(F0, poly_shift(poly_inv(qpoch_poly(1, 1, 2, n, N), N), 2 * n * n, N), N)
            chi0 = poly_add(chi0, poly_shift(poly_inv(qpoch_poly(1, n + 1, 1, n, N), N), n, N), N)
        rhs = [0] * N
        for n in range(N):
            base = n * (5 * n + 1) // 2
            if base - n * n >= N:
                break
            for j in range(-n, n + 1):
                e1 = base - j * j
                e2 = e1 + 4 * n + 2
                s = (-1) ** j
                if 0 <= e1 < N:
                    rhs[e1] += s
                if 0 <= e2 < N:
                    rhs[e2] -= s
        assert poly_mul(qpoch_inf(1, 1, 1, N), f0, N) == rhs
        phi0_m = [((-1) ** i) * phi0[i] for i in range(N)]
        assert chi0 == poly_add([2 * x for x in F0], phi0_m, N, sb=-1)
        return f"f_0(q) Hecke sum & chi_0(q)==2F_0(q)-phi_0(-q) verified to O(q^{N})"

    check("mm-10", "5th-order mock theta indefinite theta identity", v_mm10)

    def v_mm11_12():
        N = 50
        f_q, chi_q = [0] * N, [0] * N
        for n in range(N):
            if n * n >= N:
                break
            den = qpoch_poly(-1, 1, 1, n, N)
            f_q = poly_add(f_q, poly_shift(poly_inv(poly_mul(den, den, N), N), n * n, N), N)
            chi_q = poly_add(chi_q, poly_shift(poly_div(qpoch_poly(-1, 1, 1, n, N), qpoch_poly(-1, 3, 3, n, N), N), n * n, N), N)
        for n in range(1, 19):
            ne = no = 0
            cz6 = Fraction(0)
            for lam in partitions_list(n):
                rk = lam[0] - len(lam)
                if rk % 2 == 0:
                    ne += 1
                else:
                    no += 1
                cz6 += [1, Fraction(1, 2), Fraction(-1, 2), -1, Fraction(-1, 2), Fraction(1, 2)][rk % 6]
            assert ne - no == f_q[n]
            assert cz6 == chi_q[n]
        # Direct numerical check of Bringmann-Ono (2006) Rademacher-type series with pi/(24n-1)^{1/4}
        def dedekind_s(h: int, k: int) -> float:
            s = 0.0
            for r in range(1, k):
                x = (h * r) % k
                if x:
                    s += (r / k - 0.5) * (x / k - 0.5)
            return s
        def A_k(k: int, n: int) -> float:
            s = 0.0
            for h in range(k):
                if math.gcd(h, k) == 1:
                    s += math.cos(math.pi * dedekind_s(h, k) - 2 * math.pi * n * h / k)
            return s
        for n in [1, 2, 5, 10, 15, 20]:
            tot = 0.0
            for k in range(1, 121):
                sgn = -1 if ((k + 1) // 2) % 2 else 1
                shift = (k * (1 + (1 if k % 2 == 0 else -1))) // 4
                z = math.pi * math.sqrt(24 * n - 1) / (12 * k)
                I_half = math.sqrt(2.0 / (math.pi * z)) * math.sinh(z)
                tot += sgn * A_k(2 * k, n - shift) / k * I_half
            val = (math.pi / ((24 * n - 1) ** 0.25)) * tot
            assert abs(val - f_q[n]) < 0.12, f"BO series mismatch at n={n}: {val} vs {f_q[n]}"
        # Regression check (mm-12): exact level-3 to level-1 two-mu decomposition of Watson's R(e^{2pi i u}; q)
        def th_r(z, t, K=40):
            return sum(mp.exp(1j * mp.pi * (k + mp.mpf('0.5'))**2 * t + 2j * mp.pi * (k + mp.mpf('0.5')) * (z + mp.mpf('0.5'))) for k in range(-K, K + 1))
        def mu_r(uu, vv, t, K=40):
            qq = mp.exp(2j * mp.pi * t)
            s = sum(((-1)**k) * qq**(mp.mpf(k * (k + 1)) / 2) * mp.exp(2j * mp.pi * k * vv) / (1 - mp.exp(2j * mp.pi * uu) * qq**k) for k in range(-K, K + 1))
            return mp.exp(1j * mp.pi * uu) / th_r(vv, t, K) * s
        def eta_r(t, K=140):
            qq = mp.exp(2j * mp.pi * t)
            p = mp.exp(1j * mp.pi * t / 12)
            for k in range(1, K + 1):
                p *= (1 - qq**k)
            return p
        tau_r = mp.mpc('0.21', '0.87')
        u_r = mp.mpc('0.17', '0.05')
        z_r, q_r = mp.exp(2j * mp.pi * u_r), mp.exp(2j * mp.pi * tau_r)
        qinf_r = mp.fprod(1 - q_r**k for k in range(1, 140))
        R_wat = (1 - z_r) / qinf_r * sum(((-1)**k) * q_r**(k * (3 * k + 1) // 2) / (1 - z_r * q_r**k) for k in range(-40, 41))
        lhs_12 = mp.exp(-1j * mp.pi * tau_r / 12) * R_wat
        rhs_12 = (1 - z_r) * (
            1j * mp.exp(-1j * mp.pi * tau_r / 3 - 3j * mp.pi * u_r) * mu_r(3 * u_r, -tau_r, 3 * tau_r)
            - 1j * mp.exp(-1j * mp.pi * tau_r / 3 + 1j * mp.pi * u_r) * mu_r(3 * u_r, tau_r, 3 * tau_r)
            - 1j * mp.exp(-1j * mp.pi * u_r) * (eta_r(3 * tau_r) ** 3) / (eta_r(tau_r) * th_r(3 * u_r, 3 * tau_r))
        )
        assert abs(lhs_12 - rhs_12) < mp.mpf('1e-35'), abs(lhs_12 - rhs_12)
        return "Dyson rank R(-1;q)==f(q), R(zeta_6;q)==chi(q) n=1..18; level-3->level-1 two-mu <1e-35; BO(2006) K=120 matches alpha(n)"

    check("mm-11..12", "Dyson rank R(-1;q)=f(q), R(zeta_6;q)=chi(q)", v_mm11_12)

    def v_mm13():
        def prim_h(d: int) -> Fraction:
            cnt = 0
            for a in range(1, int(math.isqrt(d // 3)) + 1):
                for b in range(-a, a + 1):
                    num = d + b * b
                    if num % (4 * a) != 0:
                        continue
                    c = num // (4 * a)
                    if c < a or ((abs(b) == a or a == c) and b < 0):
                        continue
                    if math.gcd(a, math.gcd(abs(b), c)) == 1:
                        cnt += 1
            return Fraction(1, 3) if d == 3 else (Fraction(1, 2) if d == 4 else Fraction(cnt, 1))
        def H(n: int) -> Fraction:
            if n == 0:
                return Fraction(-1, 12)
            if n % 4 not in (0, 3):
                return Fraction(0)
            s, f = Fraction(0), 1
            while f * f <= n:
                if n % (f * f) == 0 and (n // (f * f)) % 4 in (0, 3):
                    s += prim_h(n // (f * f))
                f += 1
            return s
        expected = [Fraction(-1, 12), 0, 0, Fraction(1, 3), Fraction(1, 2), 0, 0, 1, 1, 0, 0, 1, Fraction(4, 3)]
        assert [H(n) for n in range(13)] == expected
        def H_hat(tau):
            y = mp.im(tau)
            q = mp.exp(2 * mp.pi * 1j * tau)
            hol = mp.mpf(-1) / 12 + sum(mp.mpf(H(n).numerator) / mp.mpf(H(n).denominator) * q**n for n in range(1, 45) if H(n))
            nonhol = 1 / (8 * mp.pi * mp.sqrt(y)) + sum(
                (mp.mpf(n) / (4 * mp.sqrt(mp.pi))) * mp.gammainc(-mp.mpf('0.5'), 4 * mp.pi * n * n * y) * q**(-n * n)
                for n in range(1, 12)
            )
            return hol + nonhol
        tau = mp.mpc('-0.25', '0.25')
        err = abs(H_hat(tau / (4 * tau + 1)) - ((4 * tau + 1) ** mp.mpf('1.5')) * H_hat(tau))
        assert err < mp.mpf('1e-28')
        return f"H(0..12) exact; Gamma_0(4) modularity err={float(err):.2e}"

    check("mm-13", "Hurwitz class number mock modular form H_hat", v_mm13)

    # =======================================================================
    # Chapter 3: Quantum Modular Forms & False Theta Functions
    # =======================================================================

    def v_qm03():
        # Lawrence-Zagier (1999) odd periodic chi_+ and chi_- mod 60 -> 2-component weight-3/2 vector cusp form
        def chi_pm(n: int, plus: bool = True) -> int:
            r = n % 60
            if plus:
                return 1 if r in (1, 11, 19, 29) else (-1 if r in (59, 49, 41, 31) else 0)
            return 1 if r in (7, 13, 17, 23) else (-1 if r in (53, 47, 43, 37) else 0)
        def vec_th(tau):
            q = mp.exp(2 * mp.pi * 1j * tau)
            return mp.matrix([
                mp.mpf('0.5') * sum(n * chi_pm(n, True) * (q ** (mp.mpf(n * n) / 120)) for n in range(1, 200) if chi_pm(n, True)),
                mp.mpf('0.5') * sum(n * chi_pm(n, False) * (q ** (mp.mpf(n * n) / 120)) for n in range(1, 200) if chi_pm(n, False)),
            ])
        s1, s2 = mp.sin(mp.pi / 5), mp.sin(2 * mp.pi / 5)
        MS = (2 / mp.sqrt(5)) * mp.matrix([[s1, s2], [s2, -s1]])
        t1, t2 = mp.mpc('0.13', '0.91'), mp.mpc('-0.22', '1.15')
        err1 = mp.norm(vec_th(-1 / t1) - ((-1j * t1) ** mp.mpf('1.5')) * (MS * vec_th(t1)))
        err2 = mp.norm(vec_th(-1 / t2) - ((-1j * t2) ** mp.mpf('1.5')) * (MS * vec_th(t2)))
        assert err1 < mp.mpf('1e-35') and err2 < mp.mpf('1e-35'), (err1, err2)
        # Also verify L(0, chi_+) = -sum_{a=1}^{59} chi_+(a) * (a/60 - 1/2) = 2 and radial limit of Theta_tilde_+!
        L0_plus = -Fraction(sum(chi_pm(a, True) * a for a in range(1, 60)), 60)
        assert L0_plus == 2
        t = mp.mpf('1e-4')
        s_num = sum(chi_pm(n, True) * mp.exp(-n * n * t / 120) for n in range(1, 7500) if chi_pm(n, True))
        assert abs(s_num - 2) < mp.mpf('1e-3')
        # Verify exact algebraic-integer WRT values (1/2 * q^{-1/120} Theta_tilde_+(1/N) - 1)/(1 - zeta_N) for N=2..6:
        phi = (1 + mp.sqrt(5)) / 2
        expected_tau = {
            2: mp.mpc(-1),
            3: mp.exp(2j * mp.pi / 3),
            4: mp.mpc(0, -1),
            5: -phi * phi,
            6: mp.exp(2j * mp.pi / 6),
        }
        for N_val, tgt in expected_tau.items():
            M_per = 120 * N_val
            val_lim = -sum(chi_pm(r, True) * mp.exp(2j * mp.pi * r * r / (120 * N_val)) * (mp.mpf(r) / M_per - mp.mpf('0.5')) for r in range(1, M_per + 1) if chi_pm(r, True))
            tauN = (mp.mpf('0.5') * mp.exp(-2j * mp.pi / (120 * N_val)) * val_lim - 1) / (1 - mp.exp(2j * mp.pi / N_val))
            assert abs(tauN - tgt) < mp.mpf('1e-30'), (N_val, tauN, tgt)
        return f"LZ odd chi_+- S-law err={float(err1):.2e}; L(0,chi_+)=2; exact WRT tau_N for N=2..6"

    check("qm-03", "Lawrence-Zagier Poincare homology sphere chi_60", v_qm03)

    def v_qm04():
        N = 60
        rhs = [0] * N
        for n in range(1, N):
            e = (n * n - 1) // 24
            if e >= N:
                break
            r = n % 12
            if r in (1, 11):
                rhs[e] += 1
            elif r in (5, 7):
                rhs[e] -= 1
        assert qpoch_inf(1, 1, 1, N) == rhs
        return f"sum chi_12(n) q^((n^2-1)/24) == (q;q)_inf verified to O(q^{N})"

    check("qm-04", "Dedekind eta chi_12 expansion", v_qm04)

    def v_qm07():
        N = 55
        lhs = [0] * N
        for n in range(N):
            lhs = poly_add(lhs, poly_shift(poly_mul(qpoch_poly(1, 1, 2, n, N), poly_inv(qpoch_poly(-1, 1, 1, 2 * n + 1, N), N), N), n, N), N)
        rhs = [0] * N
        for n in range(N):
            e = 3 * n * (n + 1) // 2
            if e >= N:
                break
            rhs[e] += (-1) ** n
        assert lhs == rhs
        return f"sum q^n(q;q^2)_n/(-q;q)_{{2n+1}} == sum (-1)^n q^(3n(n+1)/2) verified to O(q^{N})"

    check("qm-07", "Rogers (1917) false theta identity", v_qm07)

    def v_qm09():
        # Folsom-Ono-Rhoades (2013) Thm 1.1: lim_{q->zeta_{2k}} (f(q) - (-1)^k b(q)) = -4 sum_{n=0}^{k-1} (-zeta;zeta)_n^2 zeta^{n+1}
        mp.mp.dps = 120
        def f_mock(z, K=1500):
            s, den = mp.mpc(0), mp.mpc(1)
            for n in range(K):
                t = (z ** (n * n)) / (den * den)
                s += t
                if abs(t) < mp.mpf('1e-60') and n > 40:
                    break
                den *= (1 + z ** (n + 1))
            return s
        def b_theta(z, K=3500):
            p = mp.mpc(1)
            for n in range(1, K + 1):
                p *= (1 - z ** n) / ((1 + z ** n) ** 2)
            return p
        def for_rhs(zbase, k):
            s, pr = mp.mpc(0), mp.mpc(1)
            for n in range(k):
                s += -4 * (pr * pr) * (zbase ** (n + 1))
                pr *= (1 + zbase ** (n + 1))
            return s
        # Verify exact values at k=1,2,3,4
        assert abs(for_rhs(mp.mpc(-1), 1) - 4) < mp.mpf('1e-35')
        assert abs(for_rhs(mp.mpc(0, 1), 2) - 4j) < mp.mpf('1e-35')
        assert abs(for_rhs(mp.exp(mp.pi * 1j / 3), 3) - (-2 - 2 * mp.sqrt(3) * 1j)) < mp.mpf('1e-35')
        assert abs(for_rhs(mp.exp(mp.pi * 1j / 4), 4) - ((4 + 2 * mp.sqrt(2)) - (4 - 2 * mp.sqrt(2)) * 1j)) < mp.mpf('1e-35')
        # Verify radial limit convergence at k=1,2,3,4
        checks = [(1, mp.mpc(-1), mp.mpf('0.985')), (2, mp.mpc(0, 1), mp.mpf('0.99')),
                  (3, mp.exp(mp.pi * 1j / 3), mp.mpf('0.995')), (4, mp.exp(mp.pi * 1j / 4), mp.mpf('0.995'))]
        for k, zb, r in checks:
            d = f_mock(r * zb) - ((-1) ** k) * b_theta(r * zb)
            tgt = for_rhs(zb, k)
            assert abs(d - tgt) / abs(tgt) < 0.08, (k, d, tgt)
        mp.mp.dps = 40
        return "FOR(2013) Thm 1.1 -4*sum(-zeta;zeta)_n^2 zeta^(n+1) verified exact & radial for k=1,2,3,4"

    check("qm-09", "Folsom-Ono-Rhoades radial cancellation", v_qm09)

    def v_qm10():
        N = 55
        sig, sig_h, sig_alt = [0] * N, [0] * N, [0] * N
        sig_alt[0] = 1
        for n in range(N):
            e = n * (n + 1) // 2
            if e < N:
                sig = poly_add(sig, poly_shift(poly_inv(qpoch_poly(-1, 1, 1, n, N), N), e, N), N)
            if n + 1 < N:
                sig_alt = poly_add(sig_alt, [((-1) ** n) * x for x in poly_shift(qpoch_poly(1, 1, 1, n, N), n + 1, N)], N)
        for n in range(N):
            base = n * (3 * n + 1) // 2
            if base - n * n >= N:
                break
            for j in range(-n, n + 1):
                e1, e2 = base - j * j, base - j * j + 2 * n + 1
                s = (-1) ** (n + j)
                if 0 <= e1 < N:
                    sig_h[e1] += s
                if 0 <= e2 < N:
                    sig_h[e2] -= s
        assert sig == sig_h == sig_alt
        # Verify weight-1 quantum modularity of phi_sigma(x) = e^{pi i x / 12} sigma(e^{2 pi i x}) under gamma=(1 0; 2 1):
        def phi_sig(num, den):
            q = mp.exp(2j * mp.pi * mp.mpf(num) / mp.mpf(den))
            s, pr = mp.mpc(1), mp.mpc(1)
            for n in range(den):
                s += ((-1)**n) * (q**(n + 1)) * pr
                pr *= (1 - q**(n + 1))
            return mp.exp(1j * mp.pi * mp.mpf(num) / (12 * mp.mpf(den))) * s
        # Evaluate weight-1 cocycle h_gamma(x) = phi(x) - (2x+1)^{-1} chi(gamma)^{-1} phi(x/(2x+1))
        # with chi(gamma) = e^{pi i / 12} for gamma = (1 0; 2 1), comparing weight 1 vs weight 0 on x = 2k/(2k+1):
        chi_inv = mp.exp(-1j * mp.pi / 12)
        vals_w1 = []
        vals_w0 = []
        for k in range(5, 11):
            a, b = 2 * k, 2 * k + 1
            x = mp.mpf(a) / mp.mpf(b)
            p1 = phi_sig(a, b)
            p2 = phi_sig(a, 2 * a + b)
            vals_w1.append(p1 - chi_inv * p2 / (2 * x + 1))
            vals_w0.append(p1 - chi_inv * p2)
        step_w1 = max(float(abs(vals_w1[i + 1] - vals_w1[i])) for i in range(len(vals_w1) - 1))
        step_w0 = max(float(abs(vals_w0[i + 1] - vals_w0[i])) for i in range(len(vals_w0) - 1))
        assert step_w1 < 0.005 and step_w0 > 10.0, (step_w1, step_w0)
        return f"ADH sigma(q) 3 forms exact to O(q^{N}); weight-1 cocycle max step={step_w1:.4f} vs weight-0 {step_w0:.2f}"

    check("qm-10", "Andrews-Dyson-Hickerson sigma(q) identities", v_qm10)

    # =======================================================================
    # Chapter 4: Nahm Sums, Rogers Dilogarithm & Modularity
    # =======================================================================

    def v_nahm01_05_11_12():
        def L(x):
            x = mp.mpf(x)
            return mp.mpf(0) if x == 0 else (mp.pi ** 2 / 6 if x == 1 else mp.polylog(2, x) + mp.mpf('0.5') * mp.log(x) * mp.log(1 - x))
        pi2 = mp.pi ** 2
        x, y = mp.mpf('0.37'), mp.mpf('0.58')
        assert abs(L(x) + L(1 - x) - pi2 / 6) < mp.mpf('1e-35')
        assert abs(L(x) + L(y) - (L(x * y) + L(x * (1 - y) / (1 - x * y)) + L(y * (1 - x) / (1 - x * y)))) < mp.mpf('1e-35')
        assert abs(L((3 - mp.sqrt(5)) / 2) - pi2 / 15) < mp.mpf('1e-35')
        assert abs(L((mp.sqrt(5) - 1) / 2) - pi2 / 10) < mp.mpf('1e-35')
        assert abs(L(mp.mpf('0.5')) - pi2 / 12) < mp.mpf('1e-35')
        # Check leading asymptotics of Rogers-Ramanujan f_{2,0,-1/60}(e^{-eps}) as eps -> 0+:
        eps = mp.mpf('0.01')
        rr = mp.mpf(1)
        den = mp.mpf(1)
        for n in range(1, 200):
            den *= (1 - mp.exp(-eps * n))
            rr += mp.exp(-eps * n * n) / den
        c_est = 6 / pi2 * eps * mp.log(rr)
        assert abs(c_est - mp.mpf(2) / 5) < mp.mpf('0.02'), f"c_est={c_est}"
        # Check Nahm equations for A=[[2,1],[1,1]] (c_eff = 3/4, exact x=(1/sqrt(2), 2-sqrt(2)))
        # and A_2-dual A=[[4/3,2/3],[2/3,4/3]] (c_eff = 4/5)
        xt = [1 / mp.sqrt(2), 2 - mp.sqrt(2)]
        assert abs(1 - xt[0] - xt[0]**2 * xt[1]) < mp.mpf('1e-35')
        assert abs(1 - xt[1] - xt[0] * xt[1]) < mp.mpf('1e-35')
        assert abs(6 / pi2 * (L(1 - xt[0]) + L(1 - xt[1])) - mp.mpf(3) / 4) < mp.mpf('1e-33')
        xa2d = list(mp.findroot(lambda u, v: (1 - u - u**(mp.mpf(4)/3) * v**(mp.mpf(2)/3), 1 - v - u**(mp.mpf(2)/3) * v**(mp.mpf(4)/3)), (mp.mpf('0.5'), mp.mpf('0.5'))))
        assert abs(6 / pi2 * (L(1 - xa2d[0]) + L(1 - xa2d[1])) - mp.mpf(4) / 5) < mp.mpf('1e-33'), f"xa2d={xa2d}"
        return f"Reflection, 5-term, special values <1e-35; RR eps=0.01 c_eff_est={float(c_est):.5f} (2/5); [[2,1],[1,1]]=3/4; A_2d=4/5"

    check("nahm-01..05,11", "Rogers dilogarithm, pentagon, Nahm asymptotics", v_nahm01_05_11_12)

    def v_nahm06():
        def nahm_r1(A: Fraction, B: Fraction, t_scale: int, Tlen: int) -> list:
            out = [0] * Tlen
            for n in range(Tlen):
                e = (A * n * n / 2 + B * n) * t_scale
                assert e.denominator == 1
                ei = int(e)
                if ei >= Tlen:
                    break
                out = poly_add(out, poly_shift(poly_inv(qpoch_poly(1, t_scale, t_scale, n, Tlen), Tlen), ei, Tlen), Tlen)
            return out
        # Triples 3..7 exact
        assert nahm_r1(Fraction(1), Fraction(0), 2, 100) == qpoch_inf(-1, 1, 2, 100)
        assert nahm_r1(Fraction(1), Fraction(1, 2), 1, 55) == qpoch_inf(-1, 1, 1, 55)
        assert nahm_r1(Fraction(1), Fraction(-1, 2), 1, 55) == [2 * x for x in qpoch_inf(-1, 1, 1, 55)]
        assert nahm_r1(Fraction(2), Fraction(0), 1, 55) == poly_inv(poly_mul(qpoch_inf(1, 1, 5, 55), qpoch_inf(1, 4, 5, 55), 55), 55)
        assert nahm_r1(Fraction(2), Fraction(1), 1, 55) == poly_inv(poly_mul(qpoch_inf(1, 2, 5, 55), qpoch_inf(1, 3, 5, 55), 55), 55)
        # Triples 1 & 2: full A=1/2 closed modular forms in t = q^{1/4} to O(t^60) = O(q^15), plus Slater (96) & (95)/(97)
        T60 = 60
        num_t = qpoch_inf(1, 2, 4, T60)
        assert nahm_r1(Fraction(1, 2), Fraction(0), 4, T60) == poly_div(num_t, poly_mul(qpoch_inf(1, 1, 5, T60), qpoch_inf(1, 4, 5, T60), T60), T60)
        assert nahm_r1(Fraction(1, 2), Fraction(1, 2), 4, T60) == poly_div(num_t, poly_mul(qpoch_inf(1, 2, 5, T60), qpoch_inf(1, 3, 5, T60), T60), T60)
        N50 = 50
        pref = poly_div(qpoch_inf(-1, 1, 2, N50), qpoch_inf(1, 2, 2, N50), N50)
        ev1, od2 = [0] * N50, [0] * N50
        for m in range(N50):
            if m * m < N50:
                ev1 = poly_add(ev1, poly_shift(poly_inv(qpoch_poly(1, 1, 1, 2 * m, N50), N50), m * m, N50), N50)
            if m * m + 2 * m < N50:
                od2 = poly_add(od2, poly_shift(poly_inv(qpoch_poly(1, 1, 1, 2 * m + 1, N50), N50), m * m + 2 * m, N50), N50)
        assert ev1 == poly_mul(pref, poly_mul(qpoch_inf(1, 8, 20, N50), poly_mul(qpoch_inf(1, 12, 20, N50), qpoch_inf(1, 20, 20, N50), N50), N50), N50)
        assert od2 == poly_mul(pref, poly_mul(qpoch_inf(1, 4, 20, N50), poly_mul(qpoch_inf(1, 16, 20, N50), qpoch_inf(1, 20, 20, N50), N50), N50), N50)
        return "All 7 rank-1 Nahm triples verified exact (1..2 full sums to q^15 + Slater (96),(95)/(97); 3..7 to q^55)"

    check("nahm-06", "Zagier 7 rank-1 modular Nahm triples", v_nahm06)

    def v_nahm07():
        N = 45
        def ag7(b1: int, b2: int) -> list:
            out = [0] * N
            for n1 in range(N):
                if n1 * n1 + b1 * n1 >= N:
                    break
                d1 = poly_inv(qpoch_poly(1, 1, 1, n1, N), N)
                for n2 in range(N):
                    e = n1 * n1 + 2 * n1 * n2 + 2 * n2 * n2 + b1 * n1 + b2 * n2
                    if e >= N:
                        break
                    d2 = poly_inv(qpoch_poly(1, 1, 1, n2, N), N)
                    out = poly_add(out, poly_shift(poly_mul(d1, d2, N), e, N), N)
            return out
        def m7(res):
            p = [0] * N
            p[0] = 1
            for r in res:
                p = poly_mul(p, qpoch_inf(1, r, 7, N), N)
            return poly_inv(p, N)
        assert ag7(0, 0) == m7([1, 2, 5, 6])
        assert ag7(0, 1) == m7([1, 3, 4, 6])
        assert ag7(1, 2) == m7([2, 3, 4, 5])
        # Verify c_eff = 4/7 via sum L(1 - x_i)
        L = lambda x: mp.polylog(2, x) + mp.mpf('0.5') * mp.log(x) * mp.log(1 - x)
        x = list(mp.findroot(lambda u, v: (1 - u - u**2 * v**2, 1 - v - u**2 * v**4), (mp.mpf('0.5'), mp.mpf('0.5'))))
        assert abs(6 / (mp.pi ** 2) * (L(1 - x[0]) + L(1 - x[1])) - mp.mpf(4) / 7) < mp.mpf('1e-32')
        return f"Rank-2 A=[[2,2],[2,4]] all 3 mod-7 triples verified to O(q^{N}), c_eff=4/7"

    check("nahm-07", "Rank-2 modular Nahm sums (A=[[2,2],[2,4]] mod 7)", v_nahm07)

    def v_nahm08():
        # Vlasenko-Zwegers (2011) counterexample A = [[3/2, 1/2], [1/2, 3/2]]:
        # Two explicit modular triples in u = q^{1/2} to O(u^44) + non-torsion complex solution D(r1)+D(r2) != 0!
        N = 45
        def vz_u(b1_4: int, b2_4: int) -> list:
            out = [0] * N
            for n1 in range(14):
                d1 = poly_inv(qpoch_poly(1, 2, 2, n1, N), N)
                for n2 in range(14):
                    e4 = 3 * (n1 * n1 + n2 * n2) + 2 * n1 * n2 + b1_4 * n1 + b2_4 * n2
                    assert e4 % 2 == 0
                    e2 = e4 // 2
                    if e2 >= N or e2 < 0:
                        continue
                    d2 = poly_inv(qpoch_poly(1, 2, 2, n2, N), N)
                    out = poly_add(out, poly_shift(poly_mul(d1, d2, N), e2, N), N)
            return out
        p1 = poly_inv(poly_mul(qpoch_inf(1, 1, 5, N), qpoch_inf(1, 4, 5, N), N), N)
        p2 = poly_inv(poly_mul(qpoch_inf(1, 2, 5, N), qpoch_inf(1, 3, 5, N), N), N)
        assert vz_u(1, -1) == p1, "VZ B=(1/4,-1/4) != 1/(q^{1/2},q^2;q^{5/2})"
        assert vz_u(3, 1) == p2, "VZ B=(3/4,1/4) != 1/(q,q^{3/2};q^{5/2})"
        # Consistent-root system X_i = Y_i^D, 1 - Y_i^D = prod_j Y_j^{D A_{ij}}:
        # For A=[[3/2,1/2],[1/2,3/2]] (D=2): Y1 = -Y2 = e^{i*pi/6} -> X1 = X2 = e^{i*pi/3}, D(X1)+D(X2) = Vol(4_1)!
        y1 = mp.exp(mp.pi * 1j / 6)
        y2 = -y1
        assert abs((1 - y1**2) - y1**3 * y2) < mp.mpf('1e-35')
        assert abs((1 - y2**2) - y1 * y2**3) < mp.mpf('1e-35')
        x1, x2 = y1**2, y2**2
        D_bw = lambda z: mp.im(mp.polylog(2, z)) + mp.arg(1 - z) * mp.log(abs(z))
        reg = D_bw(x1) + D_bw(x2)
        vol41 = 2 * D_bw(mp.exp(mp.pi * 1j / 3))
        assert abs(reg - vol41) < mp.mpf('1e-35') and abs(reg - mp.mpf('2.02988321')) < mp.mpf('1e-6')
        # Contrast: A=[[4/3,2/3],[2/3,4/3]] (D=3) consistent-root GB is [Y1 - Y2, Y2^6 + Y2^3 - 1] (all X=Y^3 real, torsion)
        Y1, Y2 = sp.symbols("Y1 Y2")
        gb43 = sp.groebner([1 - Y1**3 - Y1**4 * Y2**2, 1 - Y2**3 - Y1**2 * Y2**4], Y1, Y2)
        assert list(gb43) == [Y1 - Y2, Y2**6 + Y2**3 - 1]
        return f"VZ consistent-root: 2 RR(q^1/2) triples to O(q^22), D(e^ipi/3)+D(e^ipi/3)={float(reg):.6f}=Vol(4_1); A=(4/3,2/3) GB all-torsion"

    check("nahm-08", "Vlasenko-Zwegers modular triples & non-torsion regulator", v_nahm08)

    def v_nahm09():
        # Garoufalidis-Zagier (2021): f_{2,0,-1/60}(zeta_m e^{-h/m}) ~ kappa / sqrt(2-x) * exp(alpha/(mh))
        L = lambda x: mp.polylog(2, x) + mp.mpf('0.5') * mp.log(x) * mp.log(1 - x)
        x_rr = (mp.sqrt(5) - 1) / 2
        alpha_rr = L(1 - x_rr)
        h = mp.mpf('0.005')
        ratios = []
        for m in range(1, 6):
            z = mp.exp(2 * mp.pi * 1j / m) * mp.exp(-h / m)
            s, den = mp.mpc(1), mp.mpc(1)
            for n in range(1, 500):
                den *= (1 - z ** n)
                t = (z ** (n * n)) / den
                s += t
                if n > 80 and abs(t) < mp.mpf('1e-25') * abs(s):
                    break
            r = float(m * h * mp.log(abs(s)) / alpha_rr)
            assert abs(r - 1.0) < 0.02, (m, r)
            ratios.append(round(r, 4))
            if m == 1:
                # Check leading prefactor 1/sqrt(1 - (1-x) + 2(1-x)) = 1/sqrt(2 - x) = 0.8506508...
                pref_est = float(abs(s) * mp.exp(-alpha_rr / h))
                pref_true = float(1 / mp.sqrt(2 - x_rr))
                assert abs(pref_est - pref_true) < 0.002, (pref_est, pref_true)
        return f"GZ(2021) m*h*log|f|/alpha={ratios} (m=1..5); D=diag(1-x) pref={pref_est:.5f} vs {pref_true:.5f}"

    check("nahm-09", "Garoufalidis-Zagier root-of-unity asymptotics & Hessian", v_nahm09)

    # =======================================================================
    # Chapter 5: Modern Partition & q-Series Advances
    # =======================================================================

    def v_mp01_02():
        N = 72
        spt_gf = [0] * N
        for n in range(1, N):
            den = poly_mul(qpoch_inf(1, n + 1, 1, N), poly_mul(qpoch_poly(1, n, 1, 1, N), qpoch_poly(1, n, 1, 1, N), N), N)
            spt_gf = poly_add(spt_gf, poly_shift(poly_inv(den, N), n, N), N)
        p = partition_counts(N)
        for n in range(1, 21):
            pts = partitions_list(n)
            spt_dir = sum(lam.count(lam[-1]) for lam in pts)
            n2_dir = sum((lam[0] - len(lam)) ** 2 for lam in pts)
            assert spt_dir == spt_gf[n] == n * p[n] - n2_dir // 2 and n2_dir % 2 == 0
        for n in range(N):
            if 5 * n + 4 < N:
                assert spt_gf[5 * n + 4] % 5 == 0
            if 7 * n + 5 < N:
                assert spt_gf[7 * n + 5] % 7 == 0
            if 13 * n + 6 < N:
                assert spt_gf[13 * n + 6] % 13 == 0
        return f"spt GF & spt=np-N2/2 n=1..20; mod 5,7,13 <{N}; spt(4)={spt_gf[4]}, spt(5)={spt_gf[5]}, spt(6)={spt_gf[6]}"

    check("mp-01..02", "Andrews spt(n) GF, rank moment, congruences 5,7,13", v_mp01_02)

    def v_mp03():
        # Bringmann (2008) Duke Math. J. 144, Thm 1.1:
        # M^+(tau) = q^{-1/24} (spt(q) - E_2(tau)/(12(q;q)_inf)) = 1/(24 eta) - E_2/(8 eta) - (1/2) q^{-1/24} N_2(q)
        # Completed by -(i sqrt(3)/(2 pi)) int_{-conj(tau)}^{i inf} eta(z) (-i(z+tau))^{-3/2} dz -> weight 3/2 on SL_2(Z)!
        N = 90
        inv_e = poly_inv(qpoch_inf(1, 1, 1, N), N)
        E2 = [1] + [-24 * sum(d for d in range(1, n + 1) if n % d == 0) for n in range(1, N)]
        E2_over_e = poly_mul(E2, inv_e, N)
        spt = [0] * N
        for n in range(1, N):
            den = poly_mul(qpoch_inf(1, n + 1, 1, N), poly_mul(qpoch_poly(1, n, 1, 1, N), qpoch_poly(1, n, 1, 1, N), N), N)
            t = poly_shift(poly_inv(den, N), n, N)
            for i in range(N):
                spt[i] += t[i]
        # Algebraic identity check n=0..18: spt - E_2/(12(q;q)) == 1/(24(q;q)) - E_2/(8(q;q)) - (1/2) N_2
        for n in range(1, 19):
            n2_n = sum((lam[0] - len(lam)) ** 2 for lam in partitions_list(n))
            lhs = Fraction(spt[n]) - Fraction(E2_over_e[n], 12)
            rhs = Fraction(inv_e[n], 24) - Fraction(E2_over_e[n], 8) - Fraction(n2_n, 2)
            assert lhs == rhs
        # Direct S-modularity check of completed M(tau): M(-1/tau) = -(-i*tau)^{3/2} M(tau)
        def M_spt(tau):
            y = mp.im(tau)
            q = mp.exp(2 * mp.pi * 1j * tau)
            hol = mp.exp(-mp.pi * 1j * tau / 12) * sum(
                (mp.mpf(spt[n]) - mp.mpf(E2_over_e[n]) / 12) * (q ** n) for n in range(N)
            )
            nh = mp.mpc(0)
            for n in range(1, 30):
                r = n % 12
                chi = 1 if r in (1, 11) else (-1 if r in (5, 7) else 0)
                if chi:
                    nh += chi * mp.sqrt(mp.pi * n * n / 12) * mp.gammainc(-mp.mpf('0.5'), mp.pi * n * n * y / 6) * (q ** (-mp.mpf(n * n) / 24))
            return hol + (mp.sqrt(3) / (2 * mp.pi)) * nh
        tau = mp.mpc('0.21', '0.83')
        err = abs(M_spt(-1 / tau) + ((-1j * tau) ** mp.mpf('1.5')) * M_spt(tau))
        assert err < mp.mpf('1e-35'), f"M_spt S-err={err}"
        return f"Bringmann spt-E_2/12 identity n=1..18; completed M(tau) S-modularity err={float(err):.2e}"

    check("mp-03", "Bringmann spt-E_2-N_2 identity", v_mp03)

    def v_mp05():
        # Verify q^{-1/24} C(zeta_5; q) has modular weight +1/2 (not -1/2) under gamma=(1 0; 10 1)
        def C_crank(zeta, tau, K=450):
            q = mp.exp(2j * mp.pi * tau)
            p = mp.exp(-1j * mp.pi * tau / 12)
            for n in range(1, K + 1):
                p *= (1 - q**n) / ((1 - zeta * q**n) * (1 - (1 / zeta) * q**n))
            return p
        tau = mp.mpc('0.17', '0.61')
        z5 = mp.exp(2j * mp.pi / 5)
        gt = tau / (10 * tau + 1)
        rat = abs(C_crank(z5, gt)) / abs(C_crank(z5, tau))
        w_pos_err = abs(rat / (abs(10 * tau + 1) ** mp.mpf('0.5')) - 1)
        assert w_pos_err < mp.mpf('1e-12'), f"weight +1/2 err={w_pos_err}"
        return f"q^(-1/24) C(zeta_5; q) weight +1/2 check under (1 0; 10 1) err={float(w_pos_err):.2e}"

    check("mp-05", "Mahlburg crank q^(-1/24) C(zeta;q) weight +1/2", v_mp05)

    def v_mp06():
        N = 45
        lhs, ov_m1 = [0] * N, [0] * N
        for n in range(N):
            e = n * (n + 1) // 2
            if e >= N:
                break
            num = qpoch_poly(-1, 0, 1, n, N)
            d1 = qpoch_poly(1, 1, 1, n, N)
            dm = qpoch_poly(-1, 1, 1, n, N)
            lhs = poly_add(lhs, poly_shift(poly_div(num, poly_mul(d1, d1, N), N), e, N), N)
            ov_m1 = poly_add(ov_m1, poly_shift(poly_div(num, poly_mul(dm, dm, N), N), e, N), N)
        assert lhs == poly_div(qpoch_inf(-1, 1, 1, N), qpoch_inf(1, 1, 1, N), N)
        for n in range(1, 13):
            alt = sum(((-1) ** (lam[0] - len(lam))) * (2 ** len(set(lam))) for lam in partitions_list(n))
            assert alt == ov_m1[n]
        return f"R_bar(1;q)==(-q;q)/(q;q) to O(q^{N}); R_bar(-1;q) vs direct overpartitions n=1..12"

    check("mp-06", "Bringmann-Lovejoy overpartition rank GF", v_mp06)

    def v_mp09():
        N = 40
        p_dist = poly_mul(poly_mul(qpoch_inf(-1, 2, 6, N), qpoch_inf(-1, 4, 6, N), N), qpoch_inf(-1, 3, 3, N), N)
        p_mod12 = poly_inv(
            poly_mul(
                poly_mul(qpoch_inf(1, 2, 12, N), qpoch_inf(1, 10, 12, N), N),
                poly_mul(qpoch_inf(1, 3, 12, N), qpoch_inf(1, 9, 12, N), N),
                N,
            ),
            N,
        )
        assert p_dist == p_mod12
        dp = [{} for _ in range(36)]
        dp[0][None] = 1
        for s in range(36):
            for last, c in list(dp[s].items()):
                for p in range(2, 36 - s):
                    if last is not None:
                        d = last - p
                        if d < 2 or (d in (2, 3) and (last + p) % 3 != 0):
                            continue
                    dp[s + p][p] = dp[s + p].get(p, 0) + c
        for n in range(36):
            assert sum(dp[n].values()) == p_mod12[n]
        return f"Capparelli comb == (-q^2,-q^3,-q^4,-q^6;q^6)_inf == 1/(q^2,q^3,q^9,q^10;q^12)_inf n=0..35"

    check("mp-09", "Capparelli partition identity", v_mp09)

    def v_mp10():
        N = 40
        def kr_sum(b1, b2):
            out = [0] * N
            for n1 in range(N):
                for n2 in range(N):
                    e = n1 * n1 + 3 * n1 * n2 + 3 * n2 * n2 + b1 * n1 + b2 * n2
                    if e >= N:
                        continue
                    den = poly_mul(qpoch_poly(1, 1, 1, n1, N), qpoch_poly(1, 3, 3, n2, N), N)
                    out = poly_add(out, poly_shift(poly_inv(den, N), e, N), N)
            return out
        def mod9_prod(res):
            p = [0] * N
            p[0] = 1
            for r in res:
                p = poly_mul(p, qpoch_inf(1, r, 9, N), N)
            return poly_inv(p, N)
        p1 = mod9_prod([1, 3, 6, 8])
        assert kr_sum(0, 0) == p1
        assert kr_sum(1, 3) == mod9_prod([2, 3, 6, 7])
        assert kr_sum(2, 3) == mod9_prod([3, 4, 5, 6])
        counts = [0] * 28
        counts[0] = 1
        def rec(s, p2, p1_last):
            for x in range(1, (p1_last if p1_last is not None else 27) + 1):
                if s + x > 27:
                    break
                if p1_last is not None and p1_last - x <= 1 and (p1_last + x) % 3 != 0:
                    continue
                if p2 is not None and p2 - x < 3:
                    continue
                counts[s + x] += 1
                rec(s + x, p1_last, x)
        rec(0, None, None)
        for n in range(28):
            assert counts[n] == p1[n]
        return f"Kanade-Russell I_1, I_2, I_3 sums==mod 9 products to O(q^{N}); I_1 comb n=0..27"

    check("mp-10", "Kanade-Russell mod 9 identities I_1, I_2, I_3", v_mp10)

    def v_mp11():
        N = 30
        def aw_test(aval, a_exp, bval, b_exp):
            def f_mul(x, y):
                o = [Fraction(0)] * N
                for i in range(N):
                    if x[i]:
                        for j in range(N - i):
                            o[i + j] += x[i] * y[j]
                return o
            def f_qp(c, ce, count=None):
                p = [Fraction(0)] * N
                p[0] = Fraction(1)
                k = 0
                while count is None or k < count:
                    e = ce + k
                    if e >= N:
                        break
                    for i in range(N - 1, e - 1, -1):
                        p[i] -= c * p[i - e]
                    k += 1
                return p
            la, lb = [Fraction(0)] * N, [Fraction(0)] * N
            for n in range(N):
                ea, eb = n * (n - 1) // 2 + a_exp * n, n * (n - 1) // 2 + b_exp * n
                if ea < N:
                    la[ea] += ((-1) ** n) * (aval ** n)
                if eb < N:
                    lb[eb] += ((-1) ** n) * (bval ** n)
            pref = f_mul(f_qp(Fraction(1), 1), f_mul(f_qp(aval, a_exp), f_qp(bval, b_exp)))
            sm = [Fraction(0)] * N
            for n in range(N):
                num = f_qp(aval * bval, a_exp + b_exp + n - 1, n)
                den = f_mul(f_qp(Fraction(1), 1, n), f_mul(f_qp(aval, a_exp, n), f_qp(bval, b_exp, n)))
                term = f_mul(num, poly_inv(den, N))
                for i in range(N - n):
                    sm[i + n] += term[i]
            assert f_mul(la, lb) == f_mul(pref, sm)
        aw_test(Fraction(-1), 1, Fraction(-1), 2)
        aw_test(Fraction(2), 1, Fraction(-3), 1)
        aw_test(Fraction(1, 2), 1, Fraction(1, 3), 2)
        return "Andrews-Warnaar (2007) Thm 1.1 verified for 3 (a,b) specializations to O(q^30)"

    check("mp-11", "Andrews-Warnaar partial theta product theorem", v_mp11)

    def v_mp12_13():
        N = 150
        p = partition_counts(N)
        assert p[25] ** 2 <= p[24] * p[26]
        for n in range(26, N - 1):
            assert p[n] ** 2 > p[n - 1] * p[n + 1]
        assert p[2] * p[7] == p[9] == 30
        for a in range(2, 60):
            for b in range(a, 60):
                if a + b > 9:
                    assert p[a] * p[b] > p[a + b]
        last_fail_3 = -1
        for n in range(1, 130):
            a, b, c, d = p[n], 3 * p[n + 1], 3 * p[n + 2], p[n + 3]
            disc = 18 * a * b * c * d - 4 * b**3 * d + b**2 * c**2 - 4 * a * c**3 - 27 * a**2 * d**2
            if disc <= 0:
                last_fail_3 = n
        assert last_fail_3 == 93
        # Verify GORZ (2019) Hermite rescaling J_hat_p^{2,n}(X) = J_p^{2,n}((delta X - 1) e^{-A1}) / (p(n) delta^2) -> He_2(X) = X^2 - 1
        M_p = 1005
        p_big = partition_counts(M_p)
        n_test = 1000
        def log_p_asymp(x):
            u = mp.sqrt(x - mp.mpf(1) / 24)
            return mp.pi * mp.sqrt(mp.mpf(2) / 3) * u - mp.log(4 * mp.sqrt(3) * (x - mp.mpf(1) / 24))
        A1 = mp.diff(log_p_asymp, n_test, 1)
        A2 = mp.diff(log_p_asymp, n_test, 2) / 2
        delta = mp.sqrt(-2 * A2)
        for X_val in [mp.mpf('0.0'), mp.mpf('1.5')]:
            Y_val = (delta * X_val - 1) * mp.exp(-A1)
            J2 = p_big[n_test] + 2 * p_big[n_test + 1] * Y_val + p_big[n_test + 2] * Y_val * Y_val
            Jhat2 = J2 / (p_big[n_test] * delta * delta)
            assert abs(Jhat2 - (X_val * X_val - 1)) < mp.mpf('0.025'), (X_val, Jhat2)
        return f"DeSalvo-Pak n=26..{N-2} (fails 25), BO a+b>9 (eq 2+7=9), Jensen N(2)=25, N(3)=94, GORZ He_2 limit at n=1000"

    check("mp-12..13", "DeSalvo-Pak, Bessenrodt-Ono, Jensen N(2), N(3)", v_mp12_13)

    # =======================================================================
    # Chapter 6: Quasimodular Forms, Partition q-Brackets & q-MZVs
    # =======================================================================

    def _sigma_k(k: int, n: int) -> int:
        return sum(d ** k for d in range(1, n + 1) if n % d == 0)

    def _mul_f(a: list[Fraction], b: list[Fraction], N: int) -> list[Fraction]:
        c = [Fraction(0)] * N
        for i in range(min(len(a), N)):
            if a[i]:
                for j in range(min(len(b), N - i)):
                    if b[j]:
                        c[i + j] += a[i] * b[j]
        return c

    def _qpoch_inf_f(N: int) -> list[Fraction]:
        p = [Fraction(0)] * N
        p[0] = Fraction(1)
        for k in range(1, N):
            for i in range(N - 1, k - 1, -1):
                p[i] -= p[i - k]
        return p

    def _hooks(lam: tuple[int, ...]) -> list[int]:
        if not lam:
            return []
        conj = [sum(1 for p in lam if p >= j) for j in range(1, lam[0] + 1)]
        return [row - j + conj[j - 1] - i + 1 for i, row in enumerate(lam, 1) for j in range(1, row + 1)]

    def _parts_dict(N_max: int) -> dict[int, list[tuple[int, ...]]]:
        return {n: ([()] if n == 0 else partitions_list(n)) for n in range(N_max + 1)}

    N_qb = 22
    parts_qb = _parts_dict(N_qb - 1)
    qp_qb = _qpoch_inf_f(N_qb)
    E2_qb = [Fraction(1)] + [Fraction(-24 * _sigma_k(1, n)) for n in range(1, N_qb)]
    E4_qb = [Fraction(1)] + [Fraction(240 * _sigma_k(3, n)) for n in range(1, N_qb)]
    E6_qb = [Fraction(1)] + [Fraction(-504 * _sigma_k(5, n)) for n in range(1, N_qb)]

    def _q_bracket_qb(fn) -> list[Fraction]:
        num = [sum((fn(lam) for lam in parts_qb[n]), Fraction(0)) for n in range(N_qb)]
        return _mul_f(qp_qb, num, N_qb)

    def _Q_k(k: int, lam: tuple[int, ...]) -> Fraction:
        if k == 0:
            return Fraction(1)
        bk_sp = sp.bernoulli(k)
        bk = Fraction(int(bk_sp.p), int(bk_sp.q))
        beta = Fraction(0) if k % 2 == 1 else (Fraction(1, 2 ** (k - 1)) - 1) * bk / math.factorial(k)
        s = beta
        for idx, part in enumerate(lam, 1):
            a = Fraction(part - idx) + Fraction(1, 2)
            b = Fraction(-idx) + Fraction(1, 2)
            s += (a ** (k - 1) - b ** (k - 1)) / math.factorial(k - 1)
        return s

    def v_qb01():
        D = lambda f: [i * f[i] for i in range(N_qb)]
        E2_2 = _mul_f(E2_qb, E2_qb, N_qb)
        E2E4 = _mul_f(E2_qb, E4_qb, N_qb)
        E2E6 = _mul_f(E2_qb, E6_qb, N_qb)
        E4_2 = _mul_f(E4_qb, E4_qb, N_qb)
        assert D(E2_qb) == [(E2_2[i] - E4_qb[i]) / 12 for i in range(N_qb)]
        assert D(E4_qb) == [(E2E4[i] - E6_qb[i]) / 3 for i in range(N_qb)]
        assert D(E6_qb) == [(E2E6[i] - E4_2[i]) / 2 for i in range(N_qb)]
        # Verify sl_2 triple [e, f] = h on polynomial ring Q[E2, E4, E6] with e=D, h=W, f=-12 d/dE2:
        e2, e4, e6 = sp.symbols("e2 e4 e6")
        D_sym = lambda expr: sp.expand(sp.diff(expr, e2) * (e2**2 - e4) / 12 + sp.diff(expr, e4) * (e2 * e4 - e6) / 3 + sp.diff(expr, e6) * (e2 * e6 - e4**2) / 2)
        f_sym = lambda expr: sp.expand(-12 * sp.diff(expr, e2))
        W_sym = lambda expr: sp.expand(2 * e2 * sp.diff(expr, e2) + 4 * e4 * sp.diff(expr, e4) + 6 * e6 * sp.diff(expr, e6))
        for mon in [e2, e4, e6, e2**2 * e4, e2 * e6]:
            assert sp.expand(D_sym(f_sym(mon)) - f_sym(D_sym(mon)) - W_sym(mon)) == 0
        return f"Ramanujan ODEs verified to O(q^{N_qb}) and sl_2 triple [D, -12 d/dE2] = W verified symbolically"

    check("qb-01", "Kaneko-Zagier quasimodular ring & sl_2 triple", v_qb01)

    def v_qb02_04():
        E2_2 = _mul_f(E2_qb, E2_qb, N_qb)
        brQ2 = _q_bracket_qb(lambda l: _Q_k(2, l))
        brQ3 = _q_bracket_qb(lambda l: _Q_k(3, l))
        brQ4 = _q_bracket_qb(lambda l: _Q_k(4, l))
        brQ2_2 = _q_bracket_qb(lambda l: _Q_k(2, l) ** 2)
        assert brQ2 == [-E2_qb[i] / 24 for i in range(N_qb)]
        assert brQ3 == [Fraction(0)] * N_qb
        assert brQ4 == [E2_2[i] / 1152 + E4_qb[i] / 2880 for i in range(N_qb)]
        assert brQ2_2 == [-E2_2[i] / 576 + E4_qb[i] / 288 for i in range(N_qb)]
        # van Ittersum sl_2 equivariance: <Q_2 f>_q == (D - E_2/24) <f>_q and modular <2 Q_4 + Q_2^2>_q == E_4/240
        D_op = lambda f: [i * f[i] for i in range(N_qb)]
        for fn in [lambda l: Fraction(1), lambda l: _Q_k(2, l), lambda l: _Q_k(4, l)]:
            br_f = _q_bracket_qb(fn)
            br_q2f = _q_bracket_qb(lambda l, fn=fn: _Q_k(2, l) * fn(l))
            e2_brf = _mul_f(E2_qb, br_f, N_qb)
            assert br_q2f == [D_op(br_f)[i] - e2_brf[i] / 24 for i in range(N_qb)]
        br_mod = [2 * brQ4[i] + brQ2_2[i] for i in range(N_qb)]
        assert br_mod == [E4_qb[i] / 240 for i in range(N_qb)]
        return f"<Q_2>, <Q_3>=0, <Q_4>, <Q_2^2>, <Q_2 f>=(D-E2/24)<f>, and <2Q_4+Q_2^2>=E4/240 verified to O(q^{N_qb})"

    check("qb-02..04", "Bloch-Okounkov q-brackets & van Ittersum modularity", v_qb02_04)

    def v_qb05():
        M = 36
        def U_a(a: int) -> list[int]:
            dp = [[0] * M for _ in range(a + 1)]
            dp[0][0] = 1
            for m in range(1, M):
                for k in range(a, 0, -1):
                    for n in range(M):
                        v = dp[k - 1][n]
                        if not v:
                            continue
                        r = 1
                        while n + r * m < M:
                            dp[k][n + r * m] += v * r
                            r += 1
            return dp[a]
        M1, M2, M3 = U_a(1), U_a(2), U_a(3)
        E2_M = [Fraction(1)] + [Fraction(-24 * _sigma_k(1, n)) for n in range(1, M)]
        E4_M = [Fraction(1)] + [Fraction(240 * _sigma_k(3, n)) for n in range(1, M)]
        E2_2M = _mul_f(E2_M, E2_M, M)
        assert [Fraction(M1[n]) for n in range(M)] == [(Fraction(1 if n == 0 else 0) - E2_M[n]) / 24 for n in range(M)]
        assert [Fraction(M2[n]) for n in range(M)] == [
            Fraction(3 if n == 0 else 0, 640) - E2_M[n] / 192 + E2_2M[n] / 1152 - E4_M[n] / 2880 for n in range(M)
        ]
        zeros = []
        for n in range(2, M):
            val = (3 * n**3 - 13 * n**2 + 18 * n - 8) * M1[n] + (12 * n**2 - 120 * n + 212) * M2[n] - 960 * M3[n]
            assert val >= 0
            if val == 0:
                zeros.append(n)
        assert zeros == [n for n in range(2, M) if sp.isprime(n)]
        return f"Andrews-Rose U_1, U_2 exact to O(q^{M}); Craig-van Ittersum-Ono prime detector exact on n=2..{M-1}"

    check("qb-05", "Andrews-Rose U_a(q) & Craig-van Ittersum-Ono primes", v_qb05)

    def v_qb06():
        def f2(lam):
            return Fraction(sum(p * p - (2 * i - 1) * p for i, p in enumerate(lam, 1)), 2)
        br = _q_bracket_qb(lambda l: f2(l) ** 2)
        E2_3 = _mul_f(_mul_f(E2_qb, E2_qb, N_qb), E2_qb, N_qb)
        E2E4 = _mul_f(E2_qb, E4_qb, N_qb)
        assert br == [E2_3[i] / 5184 - E2E4[i] / 8640 - E6_qb[i] / 12960 for i in range(N_qb)]
        return f"Eskin-Okounkov <f_(2)^2>_q = E2^3/5184 - E2*E4/8640 - E6/12960 verified to O(q^{N_qb})"

    check("qb-06", "Eskin-Okounkov torus Hurwitz q-bracket", v_qb06)

    def v_qb07():
        z = sp.Symbol("z")
        N_no = 15
        lhs = [
            sp.expand(sum(sp.prod([1 - z / sp.Integer(h * h) for h in _hooks(lam)], sp.Integer(1)) for lam in parts_qb[n]))
            for n in range(N_no)
        ]
        rhs = [sp.Integer(0)] * N_no
        rhs[0] = sp.Integer(1)
        for k in range(1, N_no):
            nxt = [sp.Integer(0)] * N_no
            for m in range(N_no // k + 1):
                coef = sp.expand(sp.Integer((-1) ** m) * sp.expand_func(sp.binomial(z - 1, m)))
                for i in range(N_no - m * k):
                    if rhs[i] != 0:
                        nxt[i + m * k] += rhs[i] * coef
            rhs = [sp.expand(x) for x in nxt]
        assert lhs == rhs
        return f"Nekrasov-Okounkov hook-length polynomial identity in z verified exact to O(q^{N_no})"

    check("qb-07", "Nekrasov-Okounkov hook-length formula", v_qb07)

    def v_qb08():
        for t in (1, 2, 3):
            for a in (2, 3, 4):
                br = _q_bracket_qb(
                    lambda l, t=t, a=a: Fraction(t ** (a - 1)) * sum((Fraction(1, h ** a) for h in _hooks(l) if h % t == 0), Fraction(0))
                )
                rhs = [Fraction(0)] * N_qb
                for n in range(1, N_qb):
                    if n * t < N_qb:
                        rhs[n * t] = sum((Fraction(1, d ** (a - 1)) for d in range(1, n + 1) if n % d == 0), Fraction(0))
                assert br == rhs, (t, a)
        # Also verify even a <= 0 gives quasimodular/modular Eisenstein series (a=0 -> (1-E2)/24, a=-2 -> (E4-1)/240):
        br0 = _q_bracket_qb(lambda l: Fraction(len(_hooks(l))))  # t=1, a=0: sum 1 = |lam|
        assert br0 == [(Fraction(1 if i == 0 else 0) - E2_qb[i]) / 24 for i in range(N_qb)]
        brm2 = _q_bracket_qb(lambda l: sum((Fraction(h * h) for h in _hooks(l)), Fraction(0)))  # t=1, a=-2
        assert brm2 == [(E4_qb[i] - Fraction(1 if i == 0 else 0)) / 240 for i in range(N_qb)]
        return f"Bringmann-Ono-Wagner <f_{{a,t}}>_q == sum sigma_{{1-a}}(n) q^(tn) verified for a=-2,0,2,3,4 to O(q^{N_qb})"

    check("qb-08", "Bringmann-Ono-Wagner t-hook Eichler q-brackets", v_qb08)

    def v_qb09_10():
        M = 30
        def bk_br(ss: list[int]) -> list[Fraction]:
            l = len(ss)
            fac = Fraction(1)
            for s in ss:
                fac *= math.factorial(s - 1)
            dp = [[Fraction(0)] * M for _ in range(l + 1)]
            dp[0][0] = Fraction(1)
            for u in range(M - 1, 0, -1):
                for k in range(l, 0, -1):
                    s = ss[k - 1]
                    for n in range(M):
                        val = dp[k - 1][n]
                        if not val:
                            continue
                        v = 1
                        while n + u * v < M:
                            dp[k][n + u * v] += val * (v ** (s - 1))
                            v += 1
            return [x / fac for x in dp[l]]
        b2, b4, b22 = bk_br([2]), bk_br([4]), bk_br([2, 2])
        assert _mul_f(b2, b2, M) == [2 * b22[i] + b4[i] - b2[i] / 6 for i in range(M)]
        assert [i * b2[i] for i in range(M)] == [b2[i] / 2 + 3 * b4[i] - 4 * b22[i] for i in range(M)]
        return f"Bachmann-Kuhn [2]^2 = 2[2,2]+[4]-[2]/6 and D([2]) = [2]/2+3[4]-4[2,2] verified to O(q^{M})"

    check("qb-09..10", "Bachmann-Kuhn brackets quasi-shuffle & D-closure", v_qb09_10)

    def v_qb11():
        M = 28
        def bz_term(n: int, s: int) -> list[Fraction]:
            out = [Fraction(0)] * M
            k = 0
            while (s - 1 + k) * n < M:
                out[(s - 1 + k) * n] = Fraction(math.comb(k + s - 1, s - 1))
                k += 1
            return out
        z2, z3, z21, zs21 = [Fraction(0)] * M, [Fraction(0)] * M, [Fraction(0)] * M, [Fraction(0)] * M
        for n1 in range(1, M):
            t2, t3 = bz_term(n1, 2), bz_term(n1, 3)
            for i in range(M):
                z2[i] += t2[i]
                z3[i] += t3[i]
            for n2 in range(1, n1 + 1):
                pr = _mul_f(t2, bz_term(n2, 1), M)
                for i in range(M):
                    zs21[i] += pr[i]
                    if n2 < n1:
                        z21[i] += pr[i]
        assert z3 == z21
        assert zs21 == [2 * z3[i] + z2[i] for i in range(M)]
        # Regression check (qb-11): Ohno-Okuda-Zudilin (2012) single-numerator model z_q^{OOZ,*}(2,1) == 2 z_q^{OOZ,*}(3) - (1-q) z_q^{OOZ,*}(2)
        # In (1-q)^{-wt} scaling: Z_OOZ(2,1) == 2 Z_OOZ(3) - Z_OOZ(2)
        def ooz_inv(n: int, s: int) -> list[Fraction]:
            out = [Fraction(0)] * M
            k = 0
            while k * n < M:
                out[k * n] = Fraction(math.comb(k + s - 1, s - 1))
                k += 1
            return out
        def ooz_shift(arr: list[Fraction], d: int) -> list[Fraction]:
            return ([Fraction(0)] * d + arr)[:M]
        Z2_ooz, Z3_ooz, Z21_ooz = [Fraction(0)] * M, [Fraction(0)] * M, [Fraction(0)] * M
        for n1 in range(1, M):
            t2, t3 = ooz_shift(ooz_inv(n1, 2), n1), ooz_shift(ooz_inv(n1, 3), n1)
            for i in range(M):
                Z2_ooz[i] += t2[i]
                Z3_ooz[i] += t3[i]
            for n2 in range(1, n1 + 1):
                pr = _mul_f(t2, ooz_inv(n2, 1), M)
                for i in range(M):
                    Z21_ooz[i] += pr[i]
        assert Z21_ooz == [2 * Z3_ooz[i] - Z2_ooz[i] for i in range(M)]
        return f"Bradley-Zhao zeta_q(3)=zeta_q(2,1), BZ star +(1-q)zeta_q*(2), & OOZ cyclic -(1-q)z_q^(OOZ,*)(2) verified to O(q^{M})"

    check("qb-11", "Bradley-Zhao q-duality & OOZ cyclic q-MZSV sum", v_qb11)

    def v_qb12():
        # Verify Okounkov Z_q(2) == [2], Z_q(4) == [4] - [2]/6, and stuffle Z_q(2)^2 == 2 Z_q(2,2) + Z_q(4) to O(q^28)
        M = 28
        def zq_term(n: int, s: int) -> list[Fraction]:
            # q^{(s//2)*n} (1 + q^n)^{s%2} / (1 - q^n)^s
            out = [Fraction(0)] * M
            half = s // 2
            k = 0
            while (half + k) * n < M:
                c = Fraction(math.comb(k + s - 1, s - 1))
                out[(half + k) * n] += c
                if s % 2 == 1 and (half + k + 1) * n < M:
                    out[(half + k + 1) * n] += c
                k += 1
            return out
        Z2, Z4, Z22 = [Fraction(0)] * M, [Fraction(0)] * M, [Fraction(0)] * M
        for n1 in range(1, M):
            t2, t4 = zq_term(n1, 2), zq_term(n1, 4)
            for i in range(M):
                Z2[i] += t2[i]
                Z4[i] += t4[i]
            for n2 in range(1, n1):
                pr = _mul_f(t2, zq_term(n2, 2), M)
                for i in range(M):
                    Z22[i] += pr[i]
        E2_M = [Fraction(1)] + [Fraction(-24 * _sigma_k(1, n)) for n in range(1, M)]
        E4_M = [Fraction(1)] + [Fraction(240 * _sigma_k(3, n)) for n in range(1, M)]
        b2 = [(Fraction(1 if i == 0 else 0) - E2_M[i]) / 24 for i in range(M)]
        b4 = [(E4_M[i] - Fraction(1 if i == 0 else 0)) / 1440 for i in range(M)]
        assert Z2 == b2
        assert Z4 == [b4[i] - b2[i] / 6 for i in range(M)]
        assert _mul_f(Z2, Z2, M) == [2 * Z22[i] + Z4[i] for i in range(M)]
        return f"Okounkov Z_q(2)=[2], Z_q(4)=[4]-[2]/6, and stuffle Z_q(2)^2=2 Z_q(2,2)+Z_q(4) verified to O(q^{M})"

    check("qb-12", "Okounkov Z_q algebra & stuffle product", v_qb12)

    def v_qb13():
        M = 25
        def bi_br(ss: list[int], rs: list[int]) -> list[Fraction]:
            l = len(ss)
            fac = Fraction(1)
            for s, r in zip(ss, rs):
                fac *= math.factorial(s - 1) * math.factorial(r)
            dp = [[Fraction(0)] * M for _ in range(l + 1)]
            dp[0][0] = Fraction(1)
            for u in range(M - 1, 0, -1):
                for k in range(l, 0, -1):
                    s, r = ss[k - 1], rs[k - 1]
                    ur = u ** r
                    for n in range(M):
                        val = dp[k - 1][n]
                        if not val:
                            continue
                        v = 1
                        while n + u * v < M:
                            dp[k][n + u * v] += val * ur * (v ** (s - 1))
                            v += 1
            return [x / fac for x in dp[l]]
        assert bi_br([3], [1]) == bi_br([2], [2])
        assert bi_br([2, 1], [0, 0]) == bi_br([1, 1], [0, 1])
        g22, g11_11, g11_02 = bi_br([2, 2], [0, 0]), bi_br([1, 1], [1, 1]), bi_br([1, 1], [0, 2])
        assert g22 == [g11_11[i] - 2 * g11_02[i] for i in range(M)]
        return f"Bachmann bi-bracket partition relations verified for l=1,2 to O(q^{M})"

    check("qb-13", "Bachmann bi-bracket partition involution", v_qb13)

    # =======================================================================
    # Chapter 7: Enumerative Geometry & 3D Partition q-Series
    # =======================================================================

    def v_enum01_04():
        # 1. MacMahon M(q) vs direct 3D plane partition counts n=0..9
        M12 = 12
        mac = [Fraction(0)] * M12
        mac[0] = Fraction(1)
        for k in range(1, M12):
            fac = [Fraction(0)] * M12
            m = 0
            while m * k < M12:
                fac[m * k] = Fraction(math.comb(m + k - 1, k - 1))
                m += 1
            mac = _mul_f(mac, fac, M12)
        def count_pp(n: int) -> int:
            cnt = 0
            def rec(rem, prev_row):
                nonlocal cnt
                if rem == 0:
                    cnt += 1
                    return
                def gen_row(rem_r, max_val, idx, cur):
                    if cur:
                        rec(rem - sum(cur), cur)
                    lim = min(rem_r, max_val)
                    if prev_row is not None:
                        if idx >= len(prev_row):
                            return
                        lim = min(lim, prev_row[idx])
                    for v in range(1, lim + 1):
                        cur.append(v)
                        gen_row(rem_r - v, v, idx + 1, cur)
                        cur.pop()
                gen_row(rem, rem, 0, [])
            rec(n, None)
            return cnt
        assert [count_pp(n) for n in range(10)] == [int(mac[n]) for n in range(10)]

        # 2. Topological vertex C_{lam, mu, nu}(q) cyclic symmetry & base cases to 30+ digits
        def conj_part(lam):
            return () if not lam else tuple(sum(1 for p in lam if p >= j) for j in range(1, lam[0] + 1))
        def kappa_p(lam):
            return sum(p * (p - 2 * i + 1) for i, p in enumerate(lam, 1))
        def h_vals(xs, k_max):
            h = [mp.mpf(0)] * (k_max + 1)
            h[0] = mp.mpf(1)
            for x in xs:
                for k in range(1, k_max + 1):
                    h[k] += x * h[k - 1]
            return h
        def skew_s(lam, eta, xs):
            if not lam:
                return mp.mpf(1) if not eta else mp.mpf(0)
            if len(eta) > len(lam) or any(eta[i] > lam[i] for i in range(len(eta))):
                return mp.mpf(0)
            r = len(lam)
            eta_p = list(eta) + [0] * (r - len(eta))
            k_max = max(lam[i] - eta_p[j] - i + j for i in range(r) for j in range(r))
            if k_max < 0:
                return mp.mpf(0)
            hs = h_vals(xs, k_max)
            mat = mp.matrix(r, r)
            for i in range(r):
                for j in range(r):
                    idx = lam[i] - eta_p[j] - i + j
                    mat[i, j] = hs[idx] if idx >= 0 else mp.mpf(0)
            return mp.det(mat)
        def subparts(lam, mu):
            out = [()]
            mr = min(len(lam), len(mu))
            def rec(row, mv, cur):
                if row == mr:
                    return
                for v in range(1, min(mv, lam[row], mu[row]) + 1):
                    nxt = cur + (v,)
                    out.append(nxt)
                    rec(row + 1, v, nxt)
            rec(0, 100, ())
            return out
        qv = mp.mpf("0.15")
        K = 75
        def vtx(lam, mu, nu):
            nu_t, lam_t = conj_part(nu), conj_part(lam)
            xs_rho = [qv ** (mp.mpf(i) - mp.mpf("0.5")) for i in range(1, K + 1)]
            xs_nu = [qv ** (mp.mpf(i) - mp.mpf("0.5") - (nu[i - 1] if i <= len(nu) else 0)) for i in range(1, K + 1)]
            xs_nut = [qv ** (mp.mpf(i) - mp.mpf("0.5") - (nu_t[i - 1] if i <= len(nu_t) else 0)) for i in range(1, K + 1)]
            pref = (qv ** (mp.mpf(kappa_p(mu)) / 2)) * skew_s(nu_t, (), xs_rho)
            return pref * sum((skew_s(lam_t, eta, xs_nu) * skew_s(mu, eta, xs_nut) for eta in subparts(lam_t, mu)), mp.mpf(0))
        a, b, c = vtx((2, 1), (1,), (2,)), vtx((1,), (2,), (2, 1)), vtx((2,), (2, 1), (1,))
        cyc_err = max(abs(a - b), abs(a - c))
        assert cyc_err < mp.mpf("1e-30")
        assert abs(vtx((1,), (), ()) - mp.sqrt(qv) / (1 - qv)) < mp.mpf("1e-32")
        assert abs(vtx((1,), (1,), ()) - (1 + qv / (1 - qv) ** 2)) < mp.mpf("1e-32")

        # 3. Behrend-Bryan-Szendroi motivic DT of A^3 -> M(-q) at L^{1/2} -> 1
        Lh = sp.Symbol("Lh")
        M_bbs = 6
        ser = [sp.Integer(0)] * M_bbs
        ser[0] = sp.Integer(1)
        for m in range(1, M_bbs):
            for k in range(m):
                fc = ((-1) ** m) * (Lh ** (2 * k + 4 - m))
                nxt = [sp.Integer(0)] * M_bbs
                for r in range(M_bbs // m + 1):
                    cf = fc ** r
                    for i in range(M_bbs - r * m):
                        if ser[i] != 0:
                            nxt[i + r * m] += ser[i] * cf
                ser = [sp.expand(x) for x in nxt]
        assert ser[1] == -Lh**3 and ser[2] == Lh**6 + Lh**4 + Lh**2
        for n in range(M_bbs):
            assert int(ser[n].subs(Lh, 1)) == ((-1) ** n) * int(mac[n])
        return f"MacMahon M(q) n=0..9 exact; C_((2,1),(1),(2)) cyclic err={float(cyc_err):.2e}; BBS motivic DT -> M(-q) n=0..5"

    check("enum-01..04", "MacMahon 3D crystal, topological vertex, & BBS motivic DT", v_enum01_04)

    out_path = Path(__file__).parent / "verify_results.json"
    out_path.write_text(json.dumps(RESULTS, indent=2), encoding="utf-8")
    fails = [r for r in RESULTS if r["status"] != "PASS"]
    if fails:
        print(f"\nFAILED {len(fails)}/{len(RESULTS)} CHECK GROUPS -> {out_path}")
        raise SystemExit(1)
    print(f"\nALL {len(RESULTS)} CHECK GROUPS PASSED -> {out_path}")


if __name__ == "__main__":
    main()
