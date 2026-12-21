"""Deterministic generators for q_numsys, q_simplify, q_algebra, q_geom, q_trig (ids 500+)."""
import json
import random
from fractions import Fraction
from math import gcd, isqrt
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
OUT = ROOT / "content" / "questions"
SEED = 20261221


def lcm(a, b):
    return a * b // gcd(a, b)


def fmt(x):
    if isinstance(x, Fraction):
        return str(x.numerator) if x.denominator == 1 else f"{x.numerator}/{x.denominator}"
    return str(x)


def S(q, ok, bad, ex, d, tags, hy=False, pat=None):
    return {"q": q, "ok": ok, "bad": bad, "ex": ex, "d": d, "tags": tags, "hy": hy, "pat": pat}


def build_options(ok, bad, pos):
    c = fmt(ok)
    seen = {c}
    wrong = []
    for x in bad:
        s = fmt(x)
        if s not in seen:
            seen.add(s)
            wrong.append(s)
    k = 1
    while len(wrong) < 3 and isinstance(ok, (int, Fraction)) and k < 50:
        for cand in (ok + k, ok - k):
            s = fmt(cand)
            if (ok < 0 or cand >= 0) and s not in seen and len(wrong) < 3:
                seen.add(s)
                wrong.append(s)
        k += 1
    assert len(wrong) >= 3, (ok, bad)
    wrong = wrong[:3]
    return wrong[:pos] + [c] + wrong[pos:]


def make_question(topic, num, pos, spec, section="A"):
    q = {
        "id": f"{section}-{topic}-{num:03d}",
        "section": section,
        "topic": topic,
        "difficulty": spec["d"],
        "question": spec["q"],
        "options": build_options(spec["ok"], spec["bad"], pos),
        "answer": pos,
        "explanation": spec["ex"],
        "high_yield": spec["hy"],
        "tags": spec["tags"],
    }
    if spec["pat"]:
        q["source_pattern"] = spec["pat"]
    return q


def euclid(a, b):
    steps = []
    while b:
        steps.append(f"{a} = {a // b} × {b} + {a % b}")
        a, b = b, a % b
    return "; ".join(steps), a


def signed(n):
    return f"+ {n}" if n >= 0 else f"- {-n}"


def poly(a, b, c):
    lead = "x²" if a == 1 else f"{a}x²"
    mid = "x" if abs(b) == 1 else f"{abs(b)}x"
    return f"{lead} {'+' if b >= 0 else '-'} {mid} {signed(c)}"


# ---------------- q_numsys ----------------
def n_hcf(rng):
    g = rng.choice([6, 7, 9, 12, 13, 15])
    m, n = rng.choice([(3, 5), (4, 7), (5, 8), (7, 9), (5, 11), (8, 9)])
    a, b = g * m, g * n
    steps, h = euclid(b, a) if b > a else euclid(a, b)
    assert h == g
    return S(f"Find the HCF of {a} and {b}.", g, [lcm(a, b), abs(b - a), g * 2],
             f"Euclid's algorithm: {steps}. The last non-zero remainder is the divisor of the final step, {g}. LCM ({lcm(a, b)}) is a common trap.",
             "easy", ["hcf", "euclid"], True, "HCF by division method")


def n_lcm(rng):
    g = rng.choice([4, 6, 8, 9])
    m, n = rng.choice([(3, 4), (5, 7), (5, 6), (7, 8)])
    a, b = g * m, g * n
    ans = a * b // g
    return S(f"What is the LCM of {a} and {b}?", ans, [a * b, ans // m, ans * 2],
             f"HCF({a}, {b}) = {g}, so LCM = {a} × {b} ÷ {g} = {ans}. Using the raw product {a * b} forgets to divide by the HCF.",
             "easy", ["lcm"], True, "LCM of two numbers")


def n_other_number(rng):
    h = rng.choice([6, 8, 12, 14])
    m, n = rng.choice([(3, 5), (2, 7), (5, 7), (3, 8)])
    L = h * m * n
    a, b = h * m, h * n
    return S(f"The HCF of two numbers is {h} and their LCM is {L}. If one number is {a}, the other number is:",
             b, [L // a * 2, L - a, h * n + h],
             f"Product of the numbers = HCF × LCM = {h} × {L} = {h * L}. Other number = {h * L} ÷ {a} = {b}.",
             "medium", ["hcf-lcm-product"], True, "HCF x LCM = product of numbers")


def n_unit_digit(rng):
    base = rng.choice([2, 3, 4, 7, 8, 9])
    e = rng.randint(31, 197)
    cyc = []
    v = 1
    for _ in range(4):
        v = v * base % 10
        cyc.append(v)
    ans = pow(base, e, 10)
    r = e % 4 or 4
    assert cyc[r - 1] == ans
    return S(f"What is the unit digit of {base}^{e}?", ans, [d for d in range(10) if d != ans][:3],
             f"Unit digits of powers of {base} repeat in a cycle of 4: {', '.join(map(str, cyc))}. {e} mod 4 = {e % 4}, so take position {r} of the cycle: {ans}. A remainder of 0 means the 4th position, not the first.",
             "medium", ["unit-digit", "cyclicity"], True, "unit digit of a large power")


def n_rem_pow(rng):
    m = rng.choice([5, 7, 9, 11, 13])
    while True:
        a = rng.choice([x for x in range(2, 13) if x % m and gcd(x, m) == 1])
        e = rng.randint(40, 150)
        seq, v = [], 1
        while True:
            v = v * a % m
            seq.append(v)
            if v == 1:
                break
        p = len(seq)
        if p >= 3 and e % p:
            break
    ans = pow(a, e, m)
    return S(f"Find the remainder when {a}^{e} is divided by {m}.", ans, [x for x in range(m) if x != ans][:3],
             f"Powers of {a} mod {m} cycle as {', '.join(map(str, seq))} (period {p}). {e} mod {p} = {e % p}, so the remainder equals {a}^{e % p} mod {m} = {ans}.",
             "hard", ["remainder", "cyclicity"], True, "remainder of a large power")


def n_add_to_divisible(rng):
    d = rng.choice([12, 15, 16, 18, 21, 25])
    while True:
        N = rng.randint(2000, 9999)
        if N % d:
            break
    add = (-N) % d
    return S(f"What is the least number that must be added to {N} so that the result is exactly divisible by {d}?",
             add, [N % d, d - add + 1 if d - add + 1 != add else d - 1, add + d],
             f"{N} ÷ {d} leaves remainder {N % d}. Adding {d} - {N % d} = {add} makes it a multiple of {d}. The remainder {N % d} itself is the number to subtract, not add.",
             "easy", ["divisibility", "remainder"], False, None)


def n_divisor_count(rng):
    p, q, r = rng.choice([(2, 3, 5), (2, 3, 7), (2, 5, 7)])
    a, b, c = rng.randint(2, 4), rng.randint(1, 3), rng.randint(1, 2)
    N = p ** a * q ** b * r ** c
    ans = (a + 1) * (b + 1) * (c + 1)
    assert ans == sum(1 for i in range(1, N + 1) if N % i == 0)
    return S(f"How many positive factors does {N} have?", ans, [a * b * c + a + b + c, ans - (a + 1), ans + (b + 1)],
             f"{N} = {p}^{a} × {q}^{b} × {r}^{c}. Number of factors = ({a}+1)({b}+1)({c}+1) = {ans}. Adding the exponents instead of adding 1 to each first is the usual slip.",
             "medium", ["factors", "prime-factorisation"], False, None)


def n_lcm_remainder(rng):
    a, b, c = rng.choice([(6, 8, 12), (4, 6, 10), (9, 12, 18), (8, 12, 20), (6, 10, 15), (10, 12, 15)])
    r = rng.randint(1, 3)
    L = lcm(lcm(a, b), c)
    return S(f"What is the smallest number greater than {max(a, b, c)} which leaves remainder {r} when divided by each of {a}, {b} and {c}?",
             L + r, [L, L - r, 2 * L + r],
             f"The number is a common multiple plus {r}. LCM({a}, {b}, {c}) = {L}, so the least such number is {L} + {r} = {L + r}.",
             "medium", ["lcm", "remainder"], False, None)


def n_dec_to_bin(rng):
    n = rng.randint(37, 120)
    s = bin(n)[2:]

    def flip(i):
        return s[:i] + ("0" if s[i] == "1" else "1") + s[i + 1:]
    return S(f"Convert the decimal number {n} to binary.", s, [flip(len(s) - 1), flip(len(s) - 2), flip(1)],
             f"Repeated division by 2 and reading remainders bottom-up gives {s}. Check: the place values add up to {n}. Reading the remainders top-down reverses the number.",
             "easy", ["base-conversion", "binary"], True, "decimal to binary")


def n_bin_to_dec(rng):
    n = rng.randint(41, 126)
    s = bin(n)[2:]
    terms = " + ".join(str(2 ** (len(s) - 1 - i)) for i, ch in enumerate(s) if ch == "1")
    return S(f"The binary number {s} equals which decimal number?", n, [n + 1, n - 2, int(s[::-1], 2) if int(s[::-1], 2) != n else n + 3],
             f"Add the place values where a 1 occurs: {terms} = {n}. Reversing the bit order is the common mistake.",
             "easy", ["base-conversion", "binary"], False, None)


def n_multiples(rng):
    d = rng.choice([7, 9, 11, 13])
    lo = rng.randint(100, 300)
    hi = lo + rng.randint(300, 700)
    ans = hi // d - (lo - 1) // d
    assert ans == sum(1 for x in range(lo, hi + 1) if x % d == 0)
    return S(f"How many multiples of {d} lie between {lo} and {hi}, both inclusive?", ans, [ans + 1, ans - 1, (hi - lo) // d],
             f"Count = ⌊{hi}/{d}⌋ − ⌊({lo}−1)/{d}⌋ = {hi // d} − {(lo - 1) // d} = {ans}. Dividing the gap {hi - lo} by {d} misses an endpoint.",
             "medium", ["multiples", "counting"], False, None)


def n_hcf_remainders(rng):
    while True:
        h = rng.choice([8, 9, 12, 14, 15])
        ks = rng.sample(range(5, 30), 3)
        rs = [rng.randint(1, 5) for _ in range(3)]
        nums = [h * k + r for k, r in zip(ks, rs)]
        g = gcd(gcd(nums[0] - rs[0], nums[1] - rs[1]), nums[2] - rs[2])
        if g > max(rs) and len(set(nums)) == 3:
            break
    a, b, c = nums
    return S(f"What is the greatest number that divides {a}, {b} and {c} leaving remainders {rs[0]}, {rs[1]} and {rs[2]} respectively?",
             g, [gcd(gcd(a, b), c) if gcd(gcd(a, b), c) != g else g + 1, g * 2, g - 1],
             f"The divisor must divide {a}-{rs[0]} = {a - rs[0]}, {b}-{rs[1]} = {b - rs[1]} and {c}-{rs[2]} = {c - rs[2]}. Their HCF is {g}, which exceeds every remainder, so it is valid.",
             "hard", ["hcf", "remainder"], True, "greatest divisor leaving given remainders")


def n_digit9(rng):
    while True:
        digs = [rng.randint(1, 9) for _ in range(5)]
        pos = rng.randint(1, 3)
        s = sum(digs[:pos] + digs[pos + 1:])
        if s % 9 and digs[pos]:
            break
    x = (-s) % 9
    txt = "".join("_" if i == pos else str(dg) for i, dg in enumerate(digs))
    return S(f"Which digit in the blank makes the number {txt} divisible by 9?",
             x, [9 - x if 9 - x != x else x + 1, (-s) % 3, x + 1],
             f"A number is divisible by 9 when its digit sum is. The other digits sum to {s}, and {s} + {x} = {s + x} is a multiple of 9. Check that no other digit 0-9 works.",
             "easy", ["divisibility-9"], True, "missing digit for divisibility")


def n_digit11(rng):
    while True:
        digs = [rng.randint(1, 9) for _ in range(5)]
        pos = rng.choice([1, 3])
        odd = sum(digs[i] for i in (0, 2, 4))
        even = sum(digs[i] for i in (1, 3) if i != pos)
        # the blank is in an even place; solve odd - (even + x) ≡ 0 mod 11
        x = (odd - even) % 11
        if 0 < x <= 9:
            break
    txt = "".join("_" if i == pos else str(dg) for i, dg in enumerate(digs))
    return S(f"What digit should replace the blank in {txt} so that it is divisible by 11?",
             x, [x + 1, 11 - x if 11 - x != x else x + 2, (x + 2) % 10],
             f"Divisibility by 11 needs (sum of digits in odd places) − (sum in even places) to be 0 or a multiple of 11. Odd places sum to {odd}; even places sum to {even} + blank. {odd} − ({even} + {x}) = {odd - even - x}, a multiple of 11.",
             "medium", ["divisibility-11"], False, None)


def n_prod_rem(rng):
    m = rng.choice([6, 7, 8, 9, 11])
    a, b, c = (rng.randint(100, 999) for _ in range(3))
    ra, rb, rc = a % m, b % m, c % m
    ans = a * b * c % m
    if ans == 0:
        return n_prod_rem(rng)
    return S(f"Find the remainder when {a} × {b} × {c} is divided by {m}.", ans,
             [(ra + rb + rc) % m, ra * rb * rc if ra * rb * rc != ans else ans + 1, (ra + rb + rc + 1) % m],
             f"Reduce each factor: {a} ≡ {ra}, {b} ≡ {rb}, {c} ≡ {rc} (mod {m}). Product ≡ {ra}×{rb}×{rc} = {ra * rb * rc} ≡ {ans} (mod {m}).",
             "medium", ["remainder", "modular"], False, None)


def n_trailing_zeros(rng):
    n = rng.choice([60, 75, 100, 125, 150, 180, 200])
    ans, p = 0, 5
    while p <= n:
        ans += n // p
        p *= 5
    return S(f"How many zeros are there at the end of {n}! ?", ans, [n // 5, ans + 1, n // 10],
             f"Zeros come from pairs of 2 and 5; 5s are scarcer. Count them as ⌊{n}/5⌋ + ⌊{n}/25⌋ + ⌊{n}/125⌋ … = {ans}. Stopping at n/5 forgets the extra 5 in 25, 50, 125.",
             "medium", ["factorial", "trailing-zeros"], True, "trailing zeros of factorial")


NUMSYS = [n_hcf, n_lcm, n_other_number, n_unit_digit, n_rem_pow, n_add_to_divisible, n_divisor_count, n_lcm_remainder,
          n_dec_to_bin, n_bin_to_dec, n_multiples, n_hcf_remainders, n_digit9, n_digit11, n_prod_rem, n_trailing_zeros]


# ---------------- q_simplify ----------------
def s_bodmas(rng):
    e = rng.choice([3, 4, 6, 7])
    d = e * rng.randint(3, 9)
    a, b, c = rng.randint(10, 40), rng.randint(3, 9), rng.randint(3, 9)
    ans = a + b * c - d // e
    return S(f"Simplify: {a} + {b} × {c} − {d} ÷ {e}", ans, [(a + b) * c - d // e, ans + e, ans - e],
             f"BODMAS: do × and ÷ first: {b}×{c} = {b * c} and {d}÷{e} = {d // e}. Then {a} + {b * c} − {d // e} = {ans}. Working left to right gives a wrong value.",
             "easy", ["bodmas"], True, "BODMAS order of operations")


def s_diff_squares(rng):
    b = rng.randint(41, 95)
    k = rng.randint(2, 8)
    a = b + k
    ans = a * a - b * b
    return S(f"Evaluate: {a}² − {b}²", ans, [ans + 2 * b, a * a - b, (a - b) * a],
             f"a² − b² = (a + b)(a − b) = {a + b} × {k} = {ans}. Squaring both numbers separately works but is slower.",
             "easy", ["identities", "squares"], True, "difference of squares shortcut")


def s_frac_sum(rng):
    while True:
        p, q = rng.randint(1, 7), rng.choice([4, 6, 8, 9, 12])
        r, s = rng.randint(1, 7), rng.choice([3, 5, 6, 10, 15])
        total = Fraction(p, q) + Fraction(r, s)
        if gcd(p, q) == 1 and gcd(r, s) == 1 and q != s and total.denominator > 1 and total < 3:
            break
    return S(f"Find the value of {p}/{q} + {r}/{s}.", total,
             [Fraction(p + r, q + s), Fraction(p + r, lcm(q, s)), Fraction(p * r, q * s)],
             f"LCM of {q} and {s} is {lcm(q, s)}. {p}/{q} = {p * lcm(q, s) // q}/{lcm(q, s)}, {r}/{s} = {r * lcm(q, s) // s}/{lcm(q, s)}, so the sum is {total}. Adding numerators and denominators separately is wrong.",
             "medium", ["fractions"], False, None)


def s_surd(rng):
    n = rng.choice([2, 3, 5, 6, 7])
    u, v = rng.sample(range(2, 7), 2)
    x, y = n * u * u, n * v * v
    ans = n * u * v
    return S(f"Evaluate √{x} × √{y}.", ans, [u * v, n * (u + v), ans + n],
             f"√{x} × √{y} = √({x} × {y}) = √{x * y}. {x} = {n}×{u}² and {y} = {n}×{v}², so the product is ({n}·{u}·{v})² and the root is {ans}.",
             "medium", ["surds"], False, None)


def s_indices(rng):
    base = rng.choice([2, 3, 5])
    while True:
        a, b = rng.randint(3, 6), rng.randint(3, 6)
        c = rng.randint(2, a + b - 3)
        if len({a, b, c}) == 3:
            break
    e = a + b - c
    return S(f"Find the value of ({base}^{a} × {base}^{b}) ÷ {base}^{c}.", base ** e,
             [base ** (e + 1), base ** (e - 1), base ** (e + 2)],
             f"Add exponents when multiplying, subtract when dividing: {base}^({a}+{b}−{c}) = {base}^{e} = {base ** e}.",
             "easy", ["indices"], False, None)


def s_approx(rng):
    while True:
        a = round(rng.uniform(15, 60), 1)
        b = round(rng.uniform(3, 9), 1)
        c = round(rng.uniform(2, 8), 1)
        val = Fraction(str(a)) * Fraction(str(b)) / Fraction(str(c))
        f = val - int(val)
        if f < Fraction(3, 10) or f > Fraction(7, 10):
            break
    ans = round(val)
    return S(f"Which integer is closest to {a} × {b} ÷ {c}?", ans, [ans + 1, ans - 1, ans + 3],
             f"{a} × {b} = {float(Fraction(str(a)) * Fraction(str(b))):.2f}; dividing by {c} gives about {float(val):.2f}, which rounds to {ans}.",
             "medium", ["approximation"], True, "approximation by rounding")


def s_percent_sum(rng):
    while True:
        x, y = rng.choice([10, 20, 25, 40, 50]), rng.choice([15, 30, 35, 60])
        A, B = rng.choice([120, 160, 240, 360, 400, 480]), rng.choice([200, 240, 300, 360, 440])
        v1, v2 = Fraction(x * A, 100), Fraction(y * B, 100)
        if v1.denominator == 1 and v2.denominator == 1:
            break
    ans = int(v1 + v2)
    return S(f"Find the value of {x}% of {A} + {y}% of {B}.", ans, [int(v2 - v1), ans + 10, x + y],
             f"{x}% of {A} = {int(v1)} and {y}% of {B} = {int(v2)}. Their sum is {ans}.",
             "easy", ["percentage"], False, None)


def s_square_identity(rng):
    a, b = rng.randint(12, 45), rng.randint(3, 11)
    ans = 4 * a * b
    return S(f"Evaluate ({a} + {b})² − ({a} − {b})².", ans, [2 * a * b, a * a + b * b, ans + 2 * b * b],
             f"(a+b)² − (a−b)² = 4ab = 4 × {a} × {b} = {ans}. The cross terms double rather than cancel.",
             "medium", ["identities"], False, None)


def s_decimal_root(rng):
    k = rng.choice([x for x in range(11, 60) if x % 10])
    sq = Fraction(k * k, 100)
    return S(f"Find the square root of {float(sq):.4f}".rstrip("0").rstrip(".") + ".", f"{k / 10:g}", [f"{k / 100:g}", f"{k:g}", f"{k / 10 + 0.1:.1f}"],
             f"{float(sq):g} = {k * k}/100, so its root is {k}/10 = {k / 10:g}. Count decimal places: a root has half as many as the square.",
             "medium", ["square-root", "decimals"], False, None)


def s_largest_fraction(rng):
    while True:
        fr = [(rng.randint(2, 9), rng.randint(3, 11)) for _ in range(4)]
        vals = [Fraction(a, b) for a, b in fr]
        if len(set(vals)) == 4 and len({a * 100 // b for a, b in fr}) == 4 and all(v < 1 for v in vals):
            break
    best = max(range(4), key=lambda i: vals[i])
    names = [f"{a}/{b}" for a, b in fr]
    cmp_txt = ", ".join(f"{n} ≈ {float(v):.3f}" for n, v in zip(names, vals))
    return S("Which of the following fractions is the greatest?", names[best], [n for i, n in enumerate(names) if i != best],
             f"Convert to decimals: {cmp_txt}. The largest is {names[best]}. Comparing numerators or denominators alone misleads.",
             "easy", ["fractions", "comparison"], False, None)


def s_cube(rng):
    a, b = rng.randint(11, 60), rng.randint(2, 9)
    ans = (a - b) ** 3
    assert a ** 3 - 3 * a * a * b + 3 * a * b * b - b ** 3 == ans
    return S(f"Evaluate {a}³ − 3 × {a}² × {b} + 3 × {a} × {b}² − {b}³.", ans, [a ** 3 - b ** 3, (a + b) ** 3, ans + 3 * a * b],
             f"The expression is (a−b)³ with a = {a}, b = {b}: ({a}−{b})³ = {a - b}³ = {ans}. Spotting the pattern avoids heavy arithmetic.",
             "hard", ["identities", "cubes"], True, "cube identity")


SIMPLIFY = [s_bodmas, s_diff_squares, s_frac_sum, s_surd, s_indices, s_approx, s_percent_sum, s_square_identity,
            s_decimal_root, s_largest_fraction, s_cube]


def s_frac_chain(rng):
    while True:
        p, q = rng.randint(2, 9), rng.randint(2, 9)
        r, s = rng.randint(2, 9), rng.randint(2, 9)
        t, u = rng.randint(2, 9), rng.randint(2, 9)
        v = Fraction(p, q) / Fraction(r, s) * Fraction(t, u)
        if q != p and gcd(p, q) == 1 and gcd(r, s) == 1 and gcd(t, u) == 1 and v.denominator > 1 and v != 1:
            break
    return S(f"Simplify: {p}/{q} ÷ {r}/{s} × {t}/{u}", v,
             [Fraction(p, q) / (Fraction(r, s) * Fraction(t, u)), Fraction(p, q) * Fraction(r, s) * Fraction(t, u), Fraction(p, q) * Fraction(s, r) + Fraction(t, u)],
             f"Division flips the second fraction: {p}/{q} × {s}/{r} × {t}/{u} = {p * s * t}/{q * r * u} = {v}. Grouping the last two fractions first changes the answer.",
             "medium", ["fractions"], False, None)


SIMPLIFY.append(s_frac_chain)


# ---------------- q_algebra ----------------
def a_linear(rng):
    x = rng.randint(-9, 12)
    a, c = rng.randint(4, 9), rng.randint(1, 3)
    b = rng.randint(-15, 15)
    d = (a - c) * x + b
    return S(f"Solve for x: {a}x {signed(b)} = {c}x {signed(d)}", x, [-x if x else 1, x + 1, x - 2],
             f"Collect x terms: ({a} − {c})x = {d} {signed(-b)} ⇒ {a - c}x = {d - b} ⇒ x = {x}. A sign slip when moving {b} across is the usual error.",
             "easy", ["linear-equation"], False, None)


def a_quad_root(rng):
    while True:
        p, q = rng.randint(-9, 9), rng.randint(-9, 9)
        if p != q and p * q != 0 and abs(p + q) > 0:
            break
    big = max(p, q)
    return S(f"The larger root of the equation {poly(1, -(p + q), p * q)} = 0 is:", big, [min(p, q), -big, p + q],
             f"Factorise: (x {signed(-p)})(x {signed(-q)}) = 0, roots {p} and {q}. Sum = {p + q} and product = {p * q} match the coefficients. Larger root = {big}.",
             "medium", ["quadratic", "factorisation"], True, "roots of a quadratic")


def a_sum_prod(rng):
    a = rng.randint(2, 5)
    b = rng.randint(2, 12) * rng.choice([-1, 1])
    c = rng.randint(-9, 9) or 3
    which = rng.choice(["sum", "product"])
    val = Fraction(-b, a) if which == "sum" else Fraction(c, a)
    wrong = [Fraction(b, a), Fraction(-c, a) if which == "product" else Fraction(c, a), Fraction(b, 1) * 1 + 1]
    return S(f"What is the {which} of the roots of {poly(a, b, c)} = 0?", val, wrong,
             f"For ax² + bx + c = 0 the sum of roots is −b/a and the product is c/a. Here a = {a}, b = {b}, c = {c}, so the {which} is {fmt(val)}. Forgetting the minus sign in −b/a is common.",
             "easy", ["quadratic", "roots"], True, "sum and product of roots")


def a_equal_roots(rng):
    m = rng.randint(2, 9)
    c = m * m
    return S(f"For what positive value of k does x² + kx + {c} = 0 have two equal roots?", 2 * m, [m, 4 * m, c],
             f"Equal roots need discriminant k² − 4·{c} = 0, so k² = {4 * c} and k = {2 * m} (positive). Setting k = {m} halves the required value.",
             "medium", ["discriminant"], True, "condition for equal roots")


def a_ap_nth(rng):
    a, d, n = rng.randint(2, 15), rng.randint(2, 9), rng.randint(15, 40)
    return S(f"The first term of an AP is {a} and the common difference is {d}. What is its {n}th term?", a + (n - 1) * d,
             [a + n * d, a + (n - 2) * d, (a + (n - 1)) * d],
             f"nth term = a + (n − 1)d = {a} + {n - 1} × {d} = {a + (n - 1) * d}. Using n instead of n − 1 overshoots by {d}.",
             "easy", ["ap"], True, "nth term of an AP")


def a_ap_sum(rng):
    a, d = rng.randint(2, 10), rng.randint(2, 8)
    n = rng.choice([10, 12, 15, 20, 25])
    ans = n * (2 * a + (n - 1) * d) // 2
    return S(f"Find the sum of the first {n} terms of the AP {a}, {a + d}, {a + 2 * d}, …", ans,
             [n * (2 * a + n * d) // 2, n * (a + (n - 1) * d), ans + n],
             f"S_n = n/2 × [2a + (n − 1)d] = {n}/2 × [{2 * a} + {(n - 1) * d}] = {ans}. n × last term double-counts the pairing.",
             "medium", ["ap", "sum"], False, None)


def a_gp_sum(rng):
    a, r, n = rng.randint(1, 5), rng.choice([2, 3]), rng.randint(5, 8)
    ans = a * (r ** n - 1) // (r - 1)
    return S(f"Find the sum of the first {n} terms of the GP {a}, {a * r}, {a * r * r}, …", ans,
             [a * r ** n, a * r ** (n - 1), ans + a],
             f"S_n = a(r^n − 1)/(r − 1) = {a}({r}^{n} − 1)/{r - 1} = {ans}. {a * r ** (n - 1)} is only the last term.",
             "medium", ["gp", "sum"], False, None)


def a_ap_terms(rng):
    a, d, n = rng.randint(3, 20), rng.randint(2, 9), rng.randint(12, 40)
    last = a + (n - 1) * d
    return S(f"How many terms are there in the AP {a}, {a + d}, {a + 2 * d}, …, {last}?", n, [n - 1, n + 1, (last - a) // d * 2],
             f"n = (last − first)/d + 1 = ({last} − {a})/{d} + 1 = {n}. Omitting the +1 undercounts the first term.",
             "easy", ["ap"], False, None)


def a_simul(rng):
    x, y = rng.randint(5, 20), rng.randint(1, 12)
    s_, d_ = x + y, x - y
    return S(f"If x + y = {s_} and x − y = {d_}, find xy.", x * y, [x * x - y * y, (x + y) * 2, x * y + x],
             f"Add the equations: 2x = {s_ + d_} so x = {x}; then y = {s_} − {x} = {y}. xy = {x * y}. Giving x² − y² = {s_ * d_} just multiplies the two equations.",
             "easy", ["simultaneous"], False, None)


def a_inequality(rng):
    a, b = rng.randint(2, 5), rng.randint(-6, 6)
    lo, hi = rng.randint(-12, -2), rng.randint(10, 30)
    ans = sum(1 for x in range(-200, 200) if lo < a * x + b <= hi)
    return S(f"How many integers x satisfy {lo} < {a}x {signed(b)} ≤ {hi}?", ans, [ans + 1, ans - 1, ans + 2],
             f"{'Subtract' if b >= 0 else 'Add'} {abs(b)} throughout: {lo - b} < {a}x ≤ {hi - b}. Divide by {a}: {Fraction(lo - b, a)} < x ≤ {Fraction(hi - b, a)}. Counting integers in that interval (open on the left, closed on the right) gives {ans}.",
             "hard", ["inequality"], False, None)


def a_function(rng):
    a, b = rng.randint(2, 6), rng.randint(-5, 5)
    c, k = rng.randint(1, 4), rng.randint(2, 4)
    g = k * k + c
    ans = a * g + b
    return S(f"If f(x) = {a}x {signed(b)} and g(x) = x² + {c}, then f(g({k})) equals:", ans, [g * a * a + b, a * k + b + c, g + a * k],
             f"First g({k}) = {k}² + {c} = {g}. Then f({g}) = {a} × {g} {signed(b)} = {ans}. Applying f first would give g(f({k})) instead.",
             "medium", ["functions"], False, None)


def a_inverse_sum(rng):
    k = rng.randint(3, 9)
    if rng.random() < 0.5:
        return S(f"If x + 1/x = {k}, find x² + 1/x².", k * k - 2, [k * k, k * k + 2, 2 * k],
                 f"Square both sides: x² + 2 + 1/x² = {k * k}, so x² + 1/x² = {k * k - 2}. The 2 from the cross term must be subtracted.",
                 "medium", ["identities"], True, "x + 1/x identity")
    return S(f"If x + 1/x = {k}, find x³ + 1/x³.", k ** 3 - 3 * k, [k ** 3, k ** 3 - k, k ** 3 + 3 * k],
             f"Cube both sides: x³ + 1/x³ + 3(x + 1/x) = {k ** 3}, so x³ + 1/x³ = {k ** 3} − 3×{k} = {k ** 3 - 3 * k}.",
             "hard", ["identities"], True, "x + 1/x identity")


def a_consecutive(rng):
    n = rng.randint(10, 60)
    tot = 3 * n
    return S(f"The sum of three consecutive integers is {tot}. What is the largest of them?", n + 1, [n, n + 2, n - 1],
             f"The middle number is {tot}/3 = {n}; the integers are {n - 1}, {n}, {n + 1}. The largest is {n + 1}; the middle value {n} is the average.",
             "easy", ["linear-equation"], False, None)


ALGEBRA = [a_linear, a_quad_root, a_sum_prod, a_equal_roots, a_ap_nth, a_ap_sum, a_gp_sum, a_ap_terms, a_simul,
           a_inequality, a_function, a_inverse_sum, a_consecutive]


# ---------------- q_geom ----------------
def g_circle_area(rng):
    r = 7 * rng.randint(1, 6)
    ans = 22 * r * r // 7
    return S(f"Find the area of a circle of radius {r} cm (use π = 22/7).", f"{ans} cm²", [f"{2 * 22 * r // 7} cm²", f"{ans * 2} cm²", f"{22 * r * r // 14} cm²"],
             f"Area = πr² = (22/7) × {r} × {r} = {ans} cm². {2 * 22 * r // 7} is the circumference, not the area.",
             "easy", ["circle", "area"], True, "area of a circle")


def g_circle_circ(rng):
    r = 7 * rng.randint(1, 5)
    c = 2 * 22 * r // 7
    ans = 22 * r * r // 7
    return S(f"The circumference of a circular park is {c} m. What is its area? (π = 22/7)", f"{ans} m²", [f"{ans * 4} m²", f"{ans * 2} m²", f"{ans // 2} m²"],
             f"2πr = {c} gives r = {c} × 7 / 44 = {r} m. Area = (22/7) × {r}² = {ans} m². Using the diameter as the radius quadruples the answer.",
             "medium", ["circle", "circumference"], False, None)


def g_rect_diag(rng):
    (x, y, z) = rng.choice([(3, 4, 5), (5, 12, 13), (8, 15, 17), (7, 24, 25), (20, 21, 29)])
    k = rng.randint(1, 3)
    return S(f"A rectangle has a diagonal of {z * k} cm and one side {x * k} cm. What is its area?", f"{x * y * k * k} cm²",
             [f"{x * z * k * k} cm²", f"{y * z * k * k} cm²", f"{2 * (x + y) * k} cm²"],
             f"Other side = √({z * k}² − {x * k}²) = {y * k} cm. Area = {x * k} × {y * k} = {x * y * k * k} cm². The perimeter is a different quantity.",
             "medium", ["rectangle", "pythagoras"], False, None)


def g_heron(rng):
    (a, b, c) = rng.choice([(13, 14, 15), (9, 10, 17), (10, 17, 21), (8, 15, 17), (7, 15, 20), (13, 13, 10)])
    k = rng.choice([1, 2])
    a, b, c = a * k, b * k, c * k
    s = Fraction(a + b + c, 2)
    area2 = s * (s - a) * (s - b) * (s - c)
    area = Fraction(isqrt(int(area2 * 4)), 2)
    assert area * area == area2, (a, b, c)
    ans = fmt(area)
    return S(f"Find the area of a triangle with sides {a} cm, {b} cm and {c} cm.", f"{ans} cm²", [f"{fmt(area + 6)} cm²", f"{fmt(area * 2)} cm²", f"{fmt(Fraction(a * b, 2))} cm²"],
             f"Semi-perimeter s = {fmt(s)}. Heron: √[s(s−a)(s−b)(s−c)] = √{fmt(area2)} = {ans} cm². ½ab is only valid for a right angle between those sides.",
             "hard", ["triangle", "heron"], True, "Heron's formula")


def g_cylinder(rng):
    r = 7 * rng.randint(1, 3)
    h = rng.randint(4, 15)
    v = 22 * r * r * h // 7
    return S(f"Find the volume of a cylinder with base radius {r} cm and height {h} cm (π = 22/7).", f"{v} cm³", [f"{v // h * (h + 1)} cm³", f"{v // 3} cm³", f"{2 * 22 * r * h // 7} cm³"],
             f"V = πr²h = (22/7) × {r}² × {h} = {v} cm³. Dividing by 3 would be a cone; {2 * 22 * r * h // 7} is the curved surface area.",
             "medium", ["cylinder", "volume"], False, None)


def g_cone_csa(rng):
    r, h, l = rng.choice([(7, 24, 25), (14, 48, 50), (21, 28, 35), (21, 72, 75)])
    csa = 22 * r * l // 7
    assert l == isqrt(r * r + h * h)
    return S(f"A cone has base radius {r} cm and height {h} cm. Find its curved surface area (π = 22/7).", f"{csa} cm²",
             [f"{22 * r * h // 7} cm²", f"{22 * r * (r + l) // 7} cm²", f"{22 * r * r * h // 21} cm²"],
             f"Slant height l = √({r}² + {h}²) = {l} cm. CSA = πrl = (22/7) × {r} × {l} = {csa} cm². Using the height instead of slant height, or adding the base, gives a different value.",
             "hard", ["cone", "surface-area"], False, None)


def g_cube(rng):
    a = rng.randint(3, 12)
    return S(f"The volume of a cube is {a ** 3} cm³. What is its total surface area?", f"{6 * a * a} cm²", [f"{4 * a * a} cm²", f"{a * a} cm²", f"{6 * a ** 3} cm²"],
             f"Edge = ∛{a ** 3} = {a} cm. Total surface area = 6a² = 6 × {a * a} = {6 * a * a} cm². 4a² counts only the four lateral faces.",
             "easy", ["cube", "surface-area"], False, None)


def g_cuboid_diag(rng):
    (x, y, z, d) = rng.choice([(1, 2, 2, 3), (2, 3, 6, 7), (4, 4, 7, 9), (2, 10, 11, 15), (6, 6, 7, 11)])
    k = rng.randint(1, 3)
    assert x * x + y * y + z * z == d * d
    return S(f"Find the length of the longest rod that fits in a cuboid room measuring {x * k} m × {y * k} m × {z * k} m.", f"{d * k} m",
             [f"{(x + y + z) * k} m", f"{d * k + k} m", f"{d * k - k} m"],
             f"The longest rod is the space diagonal √(l² + b² + h²) = √({(x * k) ** 2} + {(y * k) ** 2} + {(z * k) ** 2}) = {d * k} m. Adding the dimensions overestimates.",
             "medium", ["cuboid", "diagonal"], False, None)


def g_interior_angle(rng):
    n = rng.choice([5, 6, 8, 9, 10, 12])
    ans = 180 * (n - 2) // n
    return S(f"What is each interior angle of a regular polygon with {n} sides?", f"{ans}°", [f"{360 // n}°" if 360 // n != ans else "100°", f"{180 * (n - 2) // n + 12}°", f"{180 - 360 // n - 10}°"],
             f"Sum of interior angles = (n−2) × 180 = {(n - 2) * 180}°. Each angle = {(n - 2) * 180}/{n} = {ans}°. {360 // n}° is the exterior angle.",
             "easy", ["polygon", "angles"], True, "interior angle of regular polygon")


def g_diagonals(rng):
    n = rng.randint(8, 20)
    ans = n * (n - 3) // 2
    return S(f"How many diagonals does a polygon with {n} sides have?", ans, [n * (n - 1) // 2, n * (n - 3), ans - n],
             f"Diagonals = n(n−3)/2 = {n} × {n - 3} / 2 = {ans}. n(n−1)/2 also counts the sides ({n}).",
             "easy", ["polygon", "diagonals"], True, "number of diagonals")


def g_distance(rng):
    dx, dy = rng.choice([(3, 4), (5, 12), (8, 15), (6, 8), (9, 12), (7, 24)])
    x1, y1 = rng.randint(-5, 6), rng.randint(-5, 6)
    sx, sy = rng.choice([1, -1]), rng.choice([1, -1])
    x2, y2 = x1 + sx * dx, y1 + sy * dy
    d = isqrt(dx * dx + dy * dy)
    return S(f"Find the distance between the points ({x1}, {y1}) and ({x2}, {y2}).", d, [dx + dy, d + 1, abs(dx - dy)],
             f"Distance = √[(Δx)² + (Δy)²] = √({dx}² + {dy}²) = √{dx * dx + dy * dy} = {d}. Adding the differences gives {dx + dy}, which ignores the square root.",
             "medium", ["coordinate", "distance"], False, None)


def g_section(rng):
    m, n = rng.choice([(1, 2), (2, 3), (3, 1), (1, 3), (2, 1)])
    x1, y1 = rng.randint(-6, 5), rng.randint(-6, 5)
    u, v = rng.randint(1, 4), rng.randint(-3, 4)
    x2, y2 = x1 + (m + n) * u, y1 + (m + n) * v
    px, py = x1 + m * u, y1 + m * v
    assert (m * x2 + n * x1) % (m + n) == 0
    return S(f"Find the point that divides the line joining ({x1}, {y1}) and ({x2}, {y2}) internally in the ratio {m}:{n}.", f"({px}, {py})",
             [f"({x1 + n * u}, {y1 + n * v})", f"({(x1 + x2) // 2 if (x1 + x2) % 2 == 0 else x1 + 1}, {(y1 + y2) // 2 if (y1 + y2) % 2 == 0 else y1 + 1})", f"({px + 1}, {py - 1})"],
             f"Section formula: x = ({m}×{x2} + {n}×{x1})/{m + n} = {px}, y = ({m}×{y2} + {n}×{y1})/{m + n} = {py}. Swapping m and n gives the point on the other side of the midpoint.",
             "hard", ["coordinate", "section-formula"], False, None)


GEOM = [g_circle_area, g_circle_circ, g_rect_diag, g_heron, g_cylinder, g_cone_csa, g_cube, g_cuboid_diag,
        g_interior_angle, g_diagonals, g_distance, g_section]


# ---------------- q_trig ----------------
TRIG_VALUES = {
    "sin 30°": Fraction(1, 2), "cos 60°": Fraction(1, 2), "tan 45°": Fraction(1), "sin 90°": Fraction(1),
    "cos 0°": Fraction(1), "cosec 30°": Fraction(2), "sec 60°": Fraction(2), "cot 45°": Fraction(1), "cos 90°": Fraction(0),
}


def t_values(rng):
    names = list(TRIG_VALUES)
    while True:
        a, b, c = rng.sample(names, 3)
        val = TRIG_VALUES[a] * TRIG_VALUES[b] + TRIG_VALUES[c]
        if val not in (0, 1):
            break
    return S(f"Evaluate: {a} × {b} + {c}", val, [TRIG_VALUES[a] + TRIG_VALUES[b] + TRIG_VALUES[c], TRIG_VALUES[a] * TRIG_VALUES[b], val + 1],
             f"Use standard values: {a} = {fmt(TRIG_VALUES[a])}, {b} = {fmt(TRIG_VALUES[b])}, {c} = {fmt(TRIG_VALUES[c])}. Product {fmt(TRIG_VALUES[a] * TRIG_VALUES[b])} plus {fmt(TRIG_VALUES[c])} gives {fmt(val)}.",
             "medium", ["standard-values"], True, "standard-angle values")


def t_ratio(rng):
    p, b, h = rng.choice([(3, 4, 5), (5, 12, 13), (8, 15, 17), (7, 24, 25), (20, 21, 29)])
    which = rng.choice(["tan", "cos"])
    if which == "tan":
        ok, bad = Fraction(p, b), [Fraction(b, p), Fraction(p, h), Fraction(h, b)]
    else:
        ok, bad = Fraction(b, h), [Fraction(p, h), Fraction(h, b), Fraction(b, p)]
    return S(f"If sin θ = {p}/{h} and θ is acute, what is the value of {which} θ?", ok, bad,
             f"With opposite = {p} and hypotenuse = {h}, the adjacent side is √({h}² − {p}²) = {b}. So {which} θ = {fmt(ok)}. Swapping the numerator and denominator gives the reciprocal ratio.",
             "medium", ["ratios", "pythagorean-triple"], False, None)


def t_shadow(rng):
    k = rng.randint(5, 40)
    if rng.random() < 0.5:
        return S(f"The sun's elevation is 30° and a vertical pole casts a shadow {k}√3 m long. What is the height of the pole?", f"{k} m",
                 [f"{3 * k} m", f"{k}√3 m", f"{2 * k} m"],
                 f"tan 30° = height / shadow = 1/√3, so height = {k}√3 / √3 = {k} m. Multiplying by √3 instead of dividing gives {3 * k} m.",
                 "medium", ["heights-distances"], True, "height from shadow length")
    return S(f"From a point {k} m from the foot of a tower, the angle of elevation of the top is 60°. What is the height of the tower?", f"{k}√3 m",
             [f"{k} m", f"{k}/√3 m", f"{2 * k} m"],
             f"tan 60° = height / {k}, so height = {k}√3 m. {k}/√3 comes from using tan 30° by mistake.",
             "medium", ["heights-distances"], True, "height from angle of elevation")


def t_ladder(rng):
    k = rng.randint(3, 15)
    if rng.random() < 0.5:
        return S(f"A {2 * k} m ladder rests against a wall and makes an angle of 60° with the ground. How far is its foot from the wall?", f"{k} m",
                 [f"{k}√3 m", f"{2 * k} m", f"{k // 2 + 1} m"],
                 f"Distance = ladder × cos 60° = {2 * k} × 1/2 = {k} m. The wall height would be {2 * k} × sin 60° = {k}√3 m.",
                 "easy", ["heights-distances", "ladder"], False, None)
    return S(f"A {2 * k} m ladder leans against a wall at 30° to the ground. How high up the wall does it reach?", f"{k} m",
             [f"{k}√3 m", f"{2 * k} m", f"{k + 2} m"],
             f"Height = ladder × sin 30° = {2 * k} × 1/2 = {k} m. {k}√3 m would be the horizontal distance at 30°.",
             "easy", ["heights-distances", "ladder"], False, None)


TRIG = [t_values, t_ratio, t_shadow, t_ladder]

TOPICS = {
    "q_numsys": NUMSYS,
    "q_simplify": SIMPLIFY,
    "q_algebra": ALGEBRA,
    "q_geom": GEOM,
    "q_trig": TRIG,
}


def generate(topic, gens, seed):
    rng = random.Random(seed)
    out = []
    for i, fn in enumerate(gens):
        out.append(make_question(topic, 500 + i, i % 4, fn(rng)))
    return out


def main():
    OUT.mkdir(parents=True, exist_ok=True)
    for ti, (topic, gens) in enumerate(TOPICS.items()):
        data = generate(topic, gens, SEED + ti)
        text = json.dumps(data, indent=2, ensure_ascii=False) + "\n"
        (OUT / f"{topic}.gen.json").write_text(text, encoding="utf-8")
        print(f"{topic}: {len(data)} generated")


if __name__ == "__main__":
    main()
