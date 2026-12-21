"""Deterministic generator for q_di, q_stats, q_series and q_prob (writes content/questions/<topic>.gen.json)."""
from __future__ import annotations

import itertools
import json
import math
import re
import random
from decimal import ROUND_HALF_UP, Decimal
from fractions import Fraction
from pathlib import Path

OUT_DIR = Path(__file__).resolve().parents[2] / "content" / "questions"
SEED = 20261221
FIRST_NUM = 500


class Topic:
    def __init__(self, topic: str, rng: random.Random, first: int = FIRST_NUM):
        self.topic, self.rng, self.items, self.first = topic, rng, [], first
        self.positions: list[int] = []

    def next_pos(self) -> int:
        if not self.positions:
            block = [0, 1, 2, 3]
            self.rng.shuffle(block)
            self.positions = block
        return self.positions.pop()

    def add(self, difficulty, question, correct, cands, explanation, hy, tags, pattern=None):
        correct = str(correct)
        wrong: list[str] = []
        for c in cands:
            c = str(c)
            if c != correct and c not in wrong:
                wrong.append(c)
        m = re.search(r"-?\d+(?:\.\d+)?", correct)
        if len(wrong) < 3 and m:
            num = Decimal(m.group())
            is_dec = "." in m.group()
            for k in (1, -1, 2, -2, 3, -3, 5, -5, 8, 10):
                step = Decimal("0.5") if is_dec else max(abs(num) // 10, Decimal(1))
                alt = num + k * step
                c = correct[:m.start()] + str(alt.quantize(Decimal("0.1") if is_dec else Decimal(1))) + correct[m.end():]
                if c != correct and c not in wrong:
                    wrong.append(c)
        if len(wrong) < 3:
            raise ValueError(f"{self.topic}: not enough distractors for {question[:60]!r}")
        wrong = wrong[:3]
        pos = self.next_pos()
        opts = wrong[:pos] + [correct] + wrong[pos:]
        q = {
            "id": f"A-{self.topic}-{self.first + len(self.items):03d}",
            "section": "A", "topic": self.topic, "difficulty": difficulty,
            "question": question, "options": opts, "answer": pos,
            "explanation": explanation, "high_yield": hy, "tags": tags,
        }
        if pattern:
            q["source_pattern"] = pattern
        self.items.append(q)


def d1(x) -> str:
    return str(Decimal(x.numerator) / Decimal(x.denominator) if isinstance(x, Fraction) else Decimal(str(x)))


def dec(x, places=1) -> str:
    v = Decimal(x.numerator) / Decimal(x.denominator) if isinstance(x, Fraction) else Decimal(x)
    return str(v.quantize(Decimal(1).scaleb(-places), rounding=ROUND_HALF_UP))


def exact(x: Fraction) -> str:
    """Exact decimal text for a Fraction whose denominator has only factors 2 and 5."""
    if x.denominator == 1:
        return str(x.numerator)
    den = x.denominator
    while den % 2 == 0:
        den //= 2
    while den % 5 == 0:
        den //= 5
    if den != 1:
        return dec(x, 2)
    s = str(Decimal(x.numerator) / Decimal(x.denominator))
    return s.rstrip("0").rstrip(".") if "." in s else s


def table(header: list[str], rows: list[list]) -> str:
    lines = ["| " + " | ".join(str(h) for h in header) + " |", "|" + "---|" * len(header)]
    lines += ["| " + " | ".join(str(c) for c in r) + " |" for r in rows]
    return "\n".join(lines)


def terminates(x: Fraction) -> bool:
    den = x.denominator
    for p in (2, 5):
        while den % p == 0:
            den //= p
    return den == 1


# ---------------------------------------------------------------- DI
PRODUCTS = ["Laptops", "Tablets", "Phones", "Monitors", "Printers", "Cameras"]
SECTORS = ["Rent", "Food", "Travel", "Savings", "Education", "Utilities", "Health"]


def sales_table(rng, items, years, lo=200, hi=900, step=20):
    return {it: [rng.randrange(lo, hi, step) for _ in years] for it in items}


def render_sales(data, years, label="Item"):
    return table([label] + [str(y) for y in years], [[it] + v for it, v in data.items()])


def di_pct_increase(t: Topic):
    rng = t.rng
    y0 = rng.randint(2017, 2020)
    years = list(range(y0, y0 + 5))
    items = rng.sample(PRODUCTS, 4)
    data = sales_table(rng, items, years)
    it = rng.choice(items)
    i, j = sorted(rng.sample(range(len(years)), 2))
    p = rng.choice([10, 15, 20, 25, 30, 40, 50, 60])
    base = data[it][i]
    data[it][j] = base * (100 + p) // 100
    new = data[it][j]
    wrong_base = round((new - base) * 100 / new)
    q = (f"The table gives units sold (in hundreds) by a shop.\n\n{render_sales(data, years)}\n\n"
         f"By what percent did the sales of {it} increase from {years[i]} to {years[j]}?")
    t.add("easy", q, f"{p}%", [f"{wrong_base}%", f"{p + 5}%", f"{p - 5}%", f"{p + 10}%"],
          f"Increase = {new} - {base} = {new - base}. Percent increase = {new - base}/{base} x 100 = {p}%. "
          f"Dividing by the later value {new} (giving about {wrong_base}%) is the common slip.",
          True, ["percent-change", "table"], "table percentage increase between two years")


def di_pie_amount(t: Topic):
    rng = t.rng
    names = rng.sample(SECTORS, 5)
    while True:
        cuts = sorted(rng.sample(range(1, 20), 4))
        shares = [5 * (b - a) for a, b in zip([0] + cuts, cuts + [20])]
        if min(shares) >= 5:
            break
    total = rng.randrange(40000, 120001, 4000)
    k = rng.randrange(5)
    amt = total * shares[k] // 100
    others = [total * s // 100 for i, s in enumerate(shares) if i != k]
    q = (f"A family spends its monthly income of ₹{total} as shown by this pie chart (data in table form).\n\n"
         f"{table(['Head', 'Share (%)'], [[n, s] for n, s in zip(names, shares)])}\n\n"
         f"How much is spent on {names[k]}?")
    t.add("easy", q, f"₹{amt}", [f"₹{o}" for o in others],
          f"{names[k]} takes {shares[k]}% of ₹{total}: {shares[k]}/100 x {total} = ₹{amt}.",
          True, ["pie-chart", "percent-of-total"], "pie chart amount from percentage share")


def di_pie_angle(t: Topic):
    rng = t.rng
    names = rng.sample(SECTORS, 5)
    while True:
        cuts = sorted(rng.sample(range(1, 20), 4))
        shares = [5 * (b - a) for a, b in zip([0] + cuts, cuts + [20])]
        if min(shares) >= 5:
            break
    k = rng.randrange(5)
    ang = shares[k] * 36 // 10
    q = (f"The expenditure of a firm is given below.\n\n{table(['Head', 'Share (%)'], [[n, s] for n, s in zip(names, shares)])}"
         f"\n\nWhat central angle represents {names[k]} in the pie chart?")
    t.add("easy", q, f"{ang}°", [f"{shares[k] * 3}°", f"{shares[(k + 1) % 5] * 36 // 10}°", f"{ang + 18}°", f"{ang - 18}°"],
          f"The full circle is 360° for 100%, so 1% = 3.6°. {names[k]}: {shares[k]} x 3.6 = {ang}°.",
          False, ["pie-chart", "central-angle"], "pie chart central angle")


def di_bar_max_diff(t: Topic):
    rng = t.rng
    y0 = rng.randint(2015, 2019)
    years = [str(y0 + i) for i in range(5)]
    while True:
        imp = [rng.randrange(200, 700, 10) for _ in years]
        exp = [rng.randrange(200, 700, 10) for _ in years]
        diffs = [abs(a - b) for a, b in zip(imp, exp)]
        if diffs.count(max(diffs)) == 1 and len(set(diffs)) == 5:
            break
    k = diffs.index(max(diffs))
    q = (f"Imports and exports (₹ crore) of a country are given.\n\n"
         f"{table(['Year'] + years, [['Imports'] + imp, ['Exports'] + exp])}\n\n"
         f"In which year was the absolute difference between imports and exports the largest?")
    t.add("medium", q, years[k], [y for y in years if y != years[k]],
          "Differences: " + ", ".join(f"{y}: |{a}-{b}| = {d}" for y, a, b, d in zip(years, imp, exp, diffs))
          + f". The largest is {max(diffs)} in {years[k]}.",
          False, ["bar-chart", "difference"])


def di_average(t: Topic):
    rng = t.rng
    years = list(range(2018, 2023))
    it = rng.choice(PRODUCTS)
    vals = [rng.randrange(300, 900, 10) for _ in years]
    vals[-1] += (-sum(vals)) % 5
    avg = sum(vals) // 5
    q = (f"Annual production of {it} (in thousand units):\n\n{table(['Year'] + years, [['Units'] + vals])}\n\n"
         f"What is the average annual production over these five years?")
    t.add("easy", q, f"{avg}", [f"{avg + 6}", f"{avg - 8}", f"{avg + 14}", f"{sorted(vals)[2]}" if sorted(vals)[2] != avg else f"{avg + 20}"],
          f"Sum = {' + '.join(map(str, vals))} = {sum(vals)}. Average = {sum(vals)}/5 = {avg} thousand units.",
          False, ["average", "table"], "average from a data table")


def di_ratio_totals(t: Topic):
    rng = t.rng
    years = list(range(2019, 2023))
    a, b = rng.sample(PRODUCTS, 2)
    va = [rng.randrange(100, 500, 10) for _ in years]
    vb = [rng.randrange(100, 500, 10) for _ in years]
    fr = Fraction(sum(va), sum(vb))
    r = f"{fr.numerator}:{fr.denominator}"
    q = (f"Sales (in lakh ₹):\n\n{table(['Item'] + years, [[a] + va, [b] + vb])}\n\n"
         f"What is the ratio of the total sales of {a} to the total sales of {b} over the four years?")
    t.add("medium", q, r, [f"{fr.denominator}:{fr.numerator}", f"{Fraction(va[-1], vb[-1]).numerator}:{Fraction(va[-1], vb[-1]).denominator}",
                           f"{fr.numerator + 1}:{fr.denominator}", f"{fr.numerator}:{fr.denominator + 1}"],
          f"Total {a} = {sum(va)}; total {b} = {sum(vb)}. Ratio = {sum(va)}:{sum(vb)} = {r} in lowest terms.",
          False, ["ratio", "table"])


def di_pass_percent(t: Topic):
    rng = t.rng
    classes = ["Class A", "Class B", "Class C", "Class D"]
    while True:
        app = [rng.randrange(40, 121, 10) for _ in classes]
        ps = [a * rng.randint(55, 95) // 100 for a in app]
        overall = Fraction(sum(ps) * 100, sum(app))
        mean_pct = sum(Fraction(p * 100, a) for p, a in zip(ps, app)) / 4
        if dec(overall) != dec(mean_pct):
            break
    q = (f"Results of four classes in a test:\n\n{table(['Class', 'Appeared', 'Passed'], [[c, a, p] for c, a, p in zip(classes, app, ps)])}"
         f"\n\nWhat is the overall pass percentage, correct to one decimal place?")
    o = overall
    t.add("medium", q, f"{dec(o)}%", [f"{dec(mean_pct)}%", f"{dec(o + 2)}%", f"{dec(o - 2)}%", f"{dec(o + 1)}%"],
          f"Total passed = {sum(ps)}, total appeared = {sum(app)}. Overall = {sum(ps)}/{sum(app)} x 100 = {dec(o)}%. "
          f"Averaging the four class percentages ({dec(mean_pct)}%) is wrong because the classes differ in size.",
          False, ["weighted-percent", "table"])


def di_line_growth(t: Topic):
    rng = t.rng
    years = [str(y) for y in range(2018, 2023)]
    while True:
        v = [rng.randrange(100, 500, 10) for _ in years]
        pct = [Fraction(v[i + 1] - v[i], v[i]) for i in range(4)]
        ab = [v[i + 1] - v[i] for i in range(4)]
        if pct.count(max(pct)) == 1 and ab.index(max(ab)) != pct.index(max(pct)) and ab.count(max(ab)) == 1:
            break
    k = pct.index(max(pct))
    steps = years[1:]
    q = (f"Profit of a company (₹ lakh) over five years:\n\n{table(['Year'] + years, [['Profit'] + v])}\n\n"
         f"In which year was the percentage growth over the previous year the highest?")
    t.add("hard", q, steps[k], [s for s in steps if s != steps[k]],
          "Growth %: " + "; ".join(f"{steps[i]}: {v[i + 1] - v[i]}/{v[i]} = {dec(pct[i] * 100)}%" for i in range(4))
          + f". Highest is {steps[k]}. Note the largest absolute rise ({steps[ab.index(max(ab))]}) is not the largest percentage rise.",
          False, ["growth-rate", "line-graph"], "line graph highest percentage growth")


def di_share_of_total(t: Topic):
    rng = t.rng
    years = list(range(2020, 2024))
    items = rng.sample(PRODUCTS, 4)
    data = sales_table(rng, items, years, 100, 500, 10)
    yi = rng.randrange(4)
    it = rng.choice(items)
    col = [data[x][yi] for x in items]
    share = Fraction(data[it][yi] * 100, sum(col))
    other = Fraction(data[it][(yi + 1) % 4] * 100, sum(data[x][(yi + 1) % 4] for x in items))
    q = (f"Revenue (₹ lakh) by product line:\n\n{render_sales(data, years)}\n\n"
         f"In {years[yi]}, {it} contributed what percent of that year's total revenue (to one decimal place)?")
    t.add("medium", q, f"{dec(share)}%", [f"{dec(other)}%", f"{dec(share + 2)}%", f"{dec(share - 2.5)}%", f"{dec(share + 4.5)}%"],
          f"{years[yi]} total = {' + '.join(map(str, col))} = {sum(col)}. Share = {data[it][yi]}/{sum(col)} x 100 = {dec(share)}%.",
          False, ["percent-of-total", "table"])


def di_profit_percent(t: Topic):
    rng = t.rng
    years = list(range(2019, 2023))
    k = rng.randrange(4)
    cost = [rng.randrange(200, 600, 20) for _ in years]
    pr = rng.choice([10, 15, 20, 25, 30, 40])
    rev = [c + c * rng.choice([5, 10, 15, 20, 25, 30]) // 100 for c in cost]
    rev[k] = cost[k] * (100 + pr) // 100
    q = (f"A firm's revenue and expenditure (₹ lakh):\n\n{table(['Year'] + years, [['Revenue'] + rev, ['Expenditure'] + cost])}\n\n"
         f"What was the percentage profit in {years[k]}, taking profit as a percent of expenditure?")
    wrong = round((rev[k] - cost[k]) * 100 / rev[k])
    t.add("medium", q, f"{pr}%", [f"{wrong}%", f"{pr + 5}%", f"{pr - 5}%", f"{pr + 10}%"],
          f"Profit = {rev[k]} - {cost[k]} = {rev[k] - cost[k]}. Profit % = {rev[k] - cost[k]}/{cost[k]} x 100 = {pr}%. "
          f"Using revenue as the base gives about {wrong}%, which is not asked.",
          True, ["profit-percent", "table"], "profit percent from revenue and expenditure table")


def di_two_pies(t: Topic):
    rng = t.rng
    head = rng.choice(SECTORS)
    while True:
        ta, tb = rng.randrange(40000, 100001, 10000), rng.randrange(40000, 100001, 10000)
        pa, pb = rng.randrange(10, 41, 5), rng.randrange(10, 41, 5)
        diff = ta * pa // 100 - tb * pb // 100
        if diff > 0:
            break
    q = (f"Two companies spend their budgets as follows.\n\n"
         f"{table(['Company', 'Total budget (₹)', f'Share spent on {head}'], [['P', ta, f'{pa}%'], ['Q', tb, f'{pb}%']])}\n\n"
         f"By how much does P's spending on {head} exceed Q's?")
    t.add("hard", q, f"₹{diff}", [f"₹{ta * pa // 100 + tb * pb // 100}", f"₹{diff + 1000}", f"₹{abs(pa - pb) * (ta + tb) // 200}", f"₹{diff - 1500}"],
          f"P: {pa}% of {ta} = {ta * pa // 100}. Q: {pb}% of {tb} = {tb * pb // 100}. Difference = {diff}. "
          f"Comparing only the percentages is wrong because the budgets differ.",
          False, ["two-charts", "percent-of-total"])


def di_missing_value(t: Topic):
    rng = t.rng
    cities = ["Pune", "Nagpur", "Indore", "Surat"]
    months = ["Jan", "Feb", "Mar", "Apr"]
    row = [rng.randrange(120, 400, 10) for _ in months]
    k = rng.randrange(4)
    shown = [("?" if i == k else v) for i, v in enumerate(row)]
    c = rng.choice(cities)
    q = (f"Complaints received at the {c} office:\n\n{table(['Month'] + months + ['Total'], [['Count'] + shown + [sum(row)]])}\n\n"
         f"How many complaints were received in {months[k]}?")
    rest = sum(row) - row[k]
    t.add("easy", q, f"{row[k]}", [f"{row[k] + 10}", f"{row[k] - 20}", f"{row[k] + 30}", f"{rest}"],
          f"Known months add to {rest}. Missing = {sum(row)} - {rest} = {row[k]}.",
          False, ["missing-value", "table"])


def di_a_percent_of_b(t: Topic):
    rng = t.rng
    years = list(range(2019, 2023))
    a, b = rng.sample(PRODUCTS, 2)
    data = {a: [rng.randrange(100, 500, 10) for _ in years], b: [rng.randrange(100, 500, 10) for _ in years]}
    i, j = rng.sample(range(4), 2)
    val = Fraction(data[a][i] * 100, data[b][j])
    q = (f"Output (thousand units):\n\n{render_sales(data, years)}\n\n"
         f"{a} output in {years[i]} is what percent of {b} output in {years[j]} (to one decimal place)?")
    t.add("medium", q, f"{dec(val)}%", [f"{dec(Fraction(data[b][j] * 100, data[a][i]))}%", f"{dec(val + 3)}%", f"{dec(val - 4)}%", f"{dec(Fraction(data[a][j] * 100, data[b][i]))}%"],
          f"{data[a][i]}/{data[b][j]} x 100 = {dec(val)}%. The question compares {a} of {years[i]} with {b} of {years[j]}; swapping the two gives a different value.",
          False, ["percent-of", "table"])


def di_pie_others(t: Topic):
    rng = t.rng
    names = ["Rent", "Food", "Travel", "Savings"]
    while True:
        shares = [rng.choice([10, 15, 20, 25]) for _ in names]
        if 40 <= sum(shares) <= 85:
            break
    total = rng.randrange(40000, 100001, 4000)
    k = rng.randrange(4)
    amt = total * shares[k] // 100
    other = total * (100 - sum(shares)) // 100
    q = (f"A pie chart shows shares of a household budget: " + ", ".join(f"{n} {s}%" for n, s in zip(names, shares))
         + f", and the remaining share is 'Others'. The amount spent on {names[k]} is ₹{amt}. How much is spent on Others?")
    t.add("hard", q, f"₹{other}", [f"₹{total}", f"₹{total - other}", f"₹{other + total // 20}", f"₹{other - total // 20}"],
          f"{shares[k]}% = ₹{amt}, so the total is ₹{total}. Others = 100 - {sum(shares)} = {100 - sum(shares)}% of {total} = ₹{other}.",
          False, ["pie-chart", "reverse-percent"])


DI_PLAN = [di_pct_increase, di_pie_amount, di_pie_angle, di_bar_max_diff, di_average, di_ratio_totals, di_pass_percent,
           di_line_growth, di_share_of_total, di_profit_percent, di_two_pies, di_missing_value, di_a_percent_of_b,
           di_pie_others, di_pct_increase, di_pie_amount, di_line_growth, di_profit_percent]

# ---------------------------------------------------------------- STATS


def st_mean(t):
    rng = t.rng
    n = rng.choice([5, 6, 7])
    v = [rng.randint(8, 60) for _ in range(n)]
    v[-1] += (-sum(v)) % n
    m = sum(v) // n
    t.add("easy", f"Find the arithmetic mean of {', '.join(map(str, v))}.", m, [m + 2, m - 3, m + 5, sorted(v)[n // 2] if sorted(v)[n // 2] != m else m + 7],
          f"Sum = {sum(v)}; mean = {sum(v)}/{n} = {m}.", False, ["mean"], "arithmetic mean of a list")


def st_median(t):
    rng = t.rng
    n = rng.choice([7, 8, 9, 10])
    while True:
        v = rng.sample(range(5, 80), n)
        s = sorted(v)
        med = Fraction(s[n // 2]) if n % 2 else Fraction(s[n // 2 - 1] + s[n // 2], 2)
        mean = Fraction(sum(v), n)
        if mean != med and v[n // 2] != med and s != v:
            break
    c = [exact(med), exact(mean) if terminates(mean) else dec(mean, 1), str(v[n // 2]), str(s[n // 2 - 1] if n % 2 == 0 else s[n // 2 + 1])]
    t.add("easy", f"What is the median of {', '.join(map(str, v))}?", exact(med), c,
          f"Sorted: {', '.join(map(str, s))}. " + (f"Middle term (position {n // 2 + 1}) = {s[n // 2]}." if n % 2 else
                                                    f"Two middle terms {s[n // 2 - 1]} and {s[n // 2]}; median = {exact(med)}."),
          True, ["median"], "median of an unsorted list")


def st_mode(t):
    rng = t.rng
    a, b, c = rng.sample(range(3, 40), 3)
    v = [a] * 4 + [b] * 2 + [c] * 3 + [rng.choice([x for x in range(3, 40) if x not in (a, b, c)])]
    rng.shuffle(v)
    s = sorted(v)
    t.add("easy", f"Find the mode of the data: {', '.join(map(str, v))}.", a, [b, c, s[len(s) // 2] if s[len(s) // 2] != a else b + 1, sum(v) // len(v)],
          f"Frequencies: {a} appears 4 times, {c} appears 3 times, {b} appears 2 times, the rest once. The most frequent value is {a}.",
          False, ["mode"])


def st_add_element(t):
    rng = t.rng
    n = rng.choice([5, 6, 7, 9])
    m = rng.randint(20, 50)
    k = m + rng.choice([-3, -2, 2, 3, 4])
    x = k * (n + 1) - n * m
    if x <= 0:
        return st_add_element(t)
    t.add("medium", f"The mean of {n} numbers is {m}. When one more number {x} is included, what is the new mean?", k,
          [k + 1, k - 1, (m + x) // 2 if (m + x) // 2 != k else k + 2, m + 2],
          f"Original sum = {n} x {m} = {n * m}. New sum = {n * m} + {x} = {n * m + x}. New mean = {n * m + x}/{n + 1} = {k}.",
          True, ["mean", "add-element"], "mean after adding a number")


def st_missing(t):
    rng = t.rng
    n = rng.choice([5, 6])
    m = rng.randint(15, 40)
    v = [rng.randint(m - 10, m + 10) for _ in range(n - 1)]
    x = m * n - sum(v)
    if x <= 0:
        return st_missing(t)
    t.add("medium", f"The mean of {n} observations is {m}. Five... " if False else
          f"The mean of {n} observations is {m}. If {n - 1} of them are {', '.join(map(str, v))}, find the remaining one.", x,
          [x + 4, x - 5, x + 9, m],
          f"Total = {n} x {m} = {m * n}. Known sum = {sum(v)}. Missing = {m * n} - {sum(v)} = {x}.",
          True, ["mean", "missing-value"], "missing observation from the mean")


def st_variance(t):
    rng = t.rng
    while True:
        n = rng.choice([4, 5, 6])
        v = [rng.randint(2, 20) for _ in range(n)]
        v[-1] += (-sum(v)) % n
        m = Fraction(sum(v), n)
        var = sum((x - m) ** 2 for x in v) / n
        if terminates(var) and var.denominator <= 2 and len(set(v)) == n:
            break
    ssd = sum((x - m) ** 2 for x in v)
    samp = ssd / (n - 1)
    t.add("medium", f"Find the variance (population variance, dividing by n) of {', '.join(map(str, v))}.", exact(var),
          [dec(samp, 2).rstrip("0").rstrip(".") if True else "", exact(ssd), exact(var + 1), exact(var * 2) if var * 2 != var else exact(var + 3)],
          f"Mean = {sum(v)}/{n} = {m}. Squared deviations: {', '.join(str((x - m) ** 2) for x in v)}; sum = {exact(ssd)}. "
          f"Variance = {exact(ssd)}/{n} = {exact(var)}. Dividing by n-1 would give the sample variance, not asked here.",
          False, ["variance"], "population variance of a small list")


def st_sd(t):
    rng = t.rng
    while True:
        n = rng.choice([4, 5, 6, 8])
        v = [rng.randint(2, 24) for _ in range(n)]
        v[-1] += (-sum(v)) % n
        m = sum(v) // n
        var = Fraction(sum((x - m) ** 2 for x in v), n)
        if var.denominator == 1 and 0 < var.numerator and math.isqrt(var.numerator) ** 2 == var.numerator and len(set(v)) > 2:
            break
    sd = math.isqrt(var.numerator)
    t.add("medium", f"Find the standard deviation of {', '.join(map(str, v))}.", sd, [var.numerator, sd + 1, sd + 2, max(sd - 1, 1)],
          f"Mean = {m}. Deviations squared: {', '.join(str((x - m) ** 2) for x in v)}; sum = {sum((x - m) ** 2 for x in v)}. "
          f"Variance = {var.numerator}; SD = sqrt({var.numerator}) = {sd}. {var.numerator} is the variance, not the SD.",
          False, ["standard-deviation"])


def st_transform(t):
    rng = t.rng
    m, s = rng.randint(10, 30), rng.randint(2, 6)
    k, c = rng.choice([2, 3, 4, 5]), rng.randint(1, 9)
    new_m, new_s = k * m + c, k * s
    t.add("medium", f"A data set has mean {m} and standard deviation {s}. Every value is multiplied by {k} and then {c} is added. What are the new mean and standard deviation?",
          f"mean {new_m}, SD {new_s}",
          [f"mean {new_m}, SD {new_s + c}", f"mean {new_m}, SD {s}", f"mean {k * m}, SD {new_s}"],
          f"Mean follows the same operations: {k} x {m} + {c} = {new_m}. SD scales by {k} only and ignores the added constant: {k} x {s} = {new_s}.",
          True, ["mean", "standard-deviation", "linear-transform"], "effect of scaling and shifting on mean and SD")


def st_combined(t):
    rng = t.rng
    n1, n2 = rng.choice([10, 20, 30, 40]), rng.choice([10, 20, 30, 60])
    while True:
        m1, m2 = rng.randint(40, 80), rng.randint(40, 80)
        if m1 != m2 and (n1 * m1 + n2 * m2) % (n1 + n2) == 0:
            break
    comb = (n1 * m1 + n2 * m2) // (n1 + n2)
    t.add("medium", f"The average mark of {n1} boys is {m1} and of {n2} girls is {m2}. What is the average mark of all {n1 + n2} students?", comb,
          [Fraction(m1 + m2, 2).__str__() if (m1 + m2) % 2 else (m1 + m2) // 2, comb + 2, comb - 3, comb + 5],
          f"Total = {n1} x {m1} + {n2} x {m2} = {n1 * m1 + n2 * m2}. Average = {n1 * m1 + n2 * m2}/{n1 + n2} = {comb}. "
          f"Averaging the two averages is wrong when the groups differ in size.",
          True, ["weighted-mean"], "combined average of two groups")


def st_freq_median(t):
    rng = t.rng
    vals = sorted(rng.sample(range(1, 12), 5))
    fr = [rng.randint(2, 9) for _ in vals]
    cum = list(itertools.accumulate(fr))
    n = sum(fr)
    full = [v for v, f in zip(vals, fr) for _ in range(f)]
    med = Fraction(full[n // 2]) if n % 2 else Fraction(full[n // 2 - 1] + full[n // 2], 2)
    t.add("hard", f"Find the median of the following distribution.\n\n{table(['Value'] + vals, [['Frequency'] + fr])}", exact(med),
          [str(v) for v in vals if str(v) != exact(med)] + [exact(med + 1)],
          f"N = {n}. Cumulative frequencies: {', '.join(map(str, cum))}. " + (f"Median is item number {(n + 1) // 2} = {exact(med)}." if n % 2 else
                                                                                 f"Median is the average of items number {n // 2} and {n // 2 + 1} = {exact(med)}."),
          False, ["median", "frequency-table"])


def st_quartile(t):
    rng = t.rng
    n = rng.choice([9, 11, 13])
    v = sorted(rng.sample(range(4, 90), n))
    h = n // 2
    lo, hi = v[:h], v[h + 1:]

    def med(a):
        return Fraction(a[len(a) // 2]) if len(a) % 2 else Fraction(a[len(a) // 2 - 1] + a[len(a) // 2], 2)

    q1, q3 = med(lo), med(hi)
    iqr = q3 - q1
    t.add("hard", f"For the ordered data {', '.join(map(str, v))}, find the interquartile range. (Take Q1 and Q3 as the medians of the lower and upper halves, leaving out the overall median.)",
          exact(iqr), [exact(v[-1] - v[0]), exact(iqr + 2), exact(iqr - 3), exact(med(v))],
          f"Overall median = {v[h]}. Lower half {lo}: Q1 = {exact(q1)}. Upper half {hi}: Q3 = {exact(q3)}. IQR = {exact(q3)} - {exact(q1)} = {exact(iqr)}.",
          False, ["quartile", "iqr"])


def st_mean_deviation(t):
    rng = t.rng
    while True:
        n = rng.choice([5, 6])
        v = [rng.randint(3, 25) for _ in range(n)]
        v[-1] += (-sum(v)) % n
        m = sum(v) // n
        md = Fraction(sum(abs(x - m) for x in v), n)
        if terminates(md) and md.denominator <= 2:
            break
    t.add("medium", f"Find the mean deviation about the mean of {', '.join(map(str, v))}.", exact(md),
          [exact(md + 1), exact(md + 2), exact(Fraction(sum(x - m for x in v) + sum((x - m) ** 2 for x in v), n)) if False else exact(md * 2), exact(Fraction(sum((x - m) ** 2 for x in v), n))],
          f"Mean = {m}. Absolute deviations: {', '.join(str(abs(x - m)) for x in v)}; sum = {sum(abs(x - m) for x in v)}. Mean deviation = {exact(md)}.",
          False, ["mean-deviation"])


def st_ap_mean(t):
    rng = t.rng
    k, n = rng.choice([3, 4, 5, 6, 7]), rng.choice([9, 11, 15, 19])
    m = Fraction(sum(k * i for i in range(1, n + 1)), n)
    t.add("easy", f"What is the mean of the first {n} multiples of {k}?", exact(m), [exact(m + k), exact(Fraction(k * n, 2)), exact(m - k), exact(k * n)],
          f"Multiples {k}, {2 * k}, ..., {n * k} form an AP. Mean = (first + last)/2 = ({k} + {n * k})/2 = {exact(m)}.",
          False, ["mean", "ap"])


def st_remove(t):
    rng = t.rng
    n = rng.choice([6, 8, 10])
    m = rng.randint(20, 40)
    new = m + rng.choice([-2, -1, 1, 2])
    x = n * m - (n - 1) * new
    t.add("medium", f"The average of {n} numbers is {m}. If the number {x} is removed, what is the average of the remaining {n - 1}?", new,
          [new + 1, new - 2, m, new + 3],
          f"Sum = {n} x {m} = {n * m}. After removal sum = {n * m} - {x} = {n * m - x}. New average = {n * m - x}/{n - 1} = {new}.",
          False, ["mean", "remove-element"], "average after removing a number")


def st_grouped_mean(t):
    rng = t.rng
    while True:
        w = rng.choice([10, 20])
        start = rng.choice([0, 10, 20])
        fr = [rng.randint(2, 12) for _ in range(5)]
        n = sum(fr)
        mids = [start + w * i + w // 2 for i in range(5)]
        m = Fraction(sum(f * x for f, x in zip(fr, mids)), n)
        if terminates(m) and n in (20, 25, 40, 50):
            break
    cls = [f"{start + w * i}-{start + w * (i + 1)}" for i in range(5)]
    t.add("hard", f"Estimate the mean of the grouped data using class mid-points.\n\n{table(['Class'] + cls, [['Frequency'] + fr])}", exact(m),
          [exact(m + 2), exact(m - 3), exact(Fraction(sum(mids), 5)), exact(m + 5)],
          f"Mid-points: {', '.join(map(str, mids))}. Sum of f x mid = {sum(f * x for f, x in zip(fr, mids))}; N = {n}. Mean = {exact(m)}.",
          False, ["grouped-data", "mean"])


def st_mode_relation(t):
    rng = t.rng
    mean = rng.randint(20, 60)
    med = mean - rng.randint(1, 5)
    mode = 3 * med - 2 * mean
    t.add("medium", f"In a moderately skewed distribution the mean is {mean} and the median is {med}. Using the empirical relation, estimate the mode.", mode,
          [3 * mean - 2 * med, 2 * med - mean, mode + 3, (mean + med) // 2],
          f"Mode = 3 x median - 2 x mean = 3 x {med} - 2 x {mean} = {mode}.",
          False, ["mean-median-mode"], "empirical mean-median-mode relation")


def st_var_naturals(t):
    n = t.rng.choice([5, 7, 11, 13, 17])
    v = Fraction(sum((i - Fraction(n + 1, 2)) ** 2 for i in range(1, n + 1)), n)
    assert v == Fraction(n * n - 1, 12)
    t.add("hard", f"What is the variance of the first {n} natural numbers?", exact(v), [exact(Fraction(n * n, 12)), exact(v + 1), exact(Fraction(n * (n + 1), 12)), exact(v + 2)],
          f"For 1..n the variance is (n^2 - 1)/12 = ({n}^2 - 1)/12 = {n * n - 1}/12 = {exact(v)}.",
          False, ["variance", "formula"])


def st_even_mean(t):
    n = t.rng.choice([10, 12, 15, 20, 25])
    m = n + 1
    t.add("easy", f"What is the average of the first {n} even natural numbers?", m, [m - 1, m + 1, n, 2 * n], f"Sum of first n even numbers = n(n+1) = {n * (n + 1)}; average = {n * (n + 1)}/{n} = {m}.",
          False, ["mean", "even-numbers"], "average of first n even numbers")


ST_PLAN = [st_mean, st_median, st_mode, st_add_element, st_missing, st_variance, st_sd, st_transform, st_combined, st_freq_median,
           st_quartile, st_mean_deviation, st_ap_mean, st_remove, st_grouped_mean, st_mode_relation, st_var_naturals, st_even_mean,
           st_median, st_add_element]

# ---------------------------------------------------------------- SERIES


def primes_from(start, n):
    out, x = [], start
    while len(out) < n:
        if x > 1 and all(x % d for d in range(2, math.isqrt(x) + 1)):
            out.append(x)
        x += 1
    return out


def show(seq, hide=None):
    return ", ".join("?" if i == hide else str(x) for i, x in enumerate(seq))


def sr_arith(t):
    rng = t.rng
    a, d = rng.randint(2, 30), rng.choice([3, 4, 6, 7, 9, 11, 13])
    s = [a + d * i for i in range(6)]
    t.add("easy", f"Find the next term: {show(s[:5])}, ?", s[5], [s[5] + 1, s[5] + d, s[5] - 1, s[5] + 2],
          f"Common difference = {d}. Next = {s[4]} + {d} = {s[5]}.", False, ["arithmetic"], "arithmetic series next term")


def sr_geo(t):
    rng = t.rng
    a, r = rng.randint(2, 6), rng.choice([2, 3, 4, 5])
    s = [a * r ** i for i in range(6)]
    t.add("easy", f"Find the next term: {show(s[:5])}, ?", s[5], [s[4] + s[1], s[4] * (r - 1) if r > 2 else s[4] + 7, s[5] + a, s[4] * r + r],
          f"Each term is multiplied by {r}. Next = {s[4]} x {r} = {s[5]}.", False, ["geometric"], "geometric series next term")


def sr_squares(t):
    rng = t.rng
    k, st = rng.choice([-3, -2, -1, 1, 2, 3, 4]), rng.randint(2, 7)
    s = [(st + i) ** 2 + k for i in range(7)]
    t.add("medium", f"Find the next term: {show(s[:6])}, ?", s[6], [s[6] + 2, s[6] - 2, s[5] + (s[5] - s[4]), (st + 7) ** 2 + k + 1],
          f"The terms are n^2 {'+' if k > 0 else '-'} {abs(k)} for n = {st}, {st + 1}, ... The next n is {st + 6}: {st + 6}^2 {'+' if k > 0 else '-'} {abs(k)} = {s[6]}. "
          f"Adding the previous difference ({s[5] - s[4]}) again gives {s[5] + s[5] - s[4]}, which is wrong because the differences grow.",
          True, ["squares"], "squares plus/minus a constant")


def sr_cubes(t):
    rng = t.rng
    k, st = rng.choice([-1, 1]), rng.randint(1, 4)
    s = [(st + i) ** 3 + k for i in range(6)]
    t.add("medium", f"Find the next term: {show(s[:5])}, ?", s[5], [(st + 5) ** 3 + 2 * k * -1, (st + 5) ** 2 + k, s[5] + 3, s[5] - 6],
          f"The terms are n^3 {'+' if k > 0 else '-'} 1 for n = {st}..{st + 4}. Next n = {st + 5}: {(st + 5) ** 3} {'+' if k > 0 else '-'} 1 = {s[5]}.",
          False, ["cubes"])


def sr_primes(t):
    rng = t.rng
    start = rng.choice([2, 3, 5, 11, 13, 17])
    p = primes_from(start, 7)
    nxt = p[6]
    t.add("easy", f"Find the next term: {show(p[:6])}, ?", nxt, [nxt + 1, nxt + 2 if (nxt + 2) % 2 else nxt + 4, nxt - 2, nxt + 6 - ((nxt + 6) % 2 == 0) * 1],
          f"These are consecutive prime numbers. After {p[5]} the next prime is {nxt}.", True, ["primes"], "consecutive primes")


def sr_interleaved(t):
    rng = t.rng
    a, b = rng.randint(2, 15), rng.randint(40, 80)
    da, db = rng.choice([2, 3, 4, 5]), rng.choice([3, 5, 6, 7])
    s = []
    for i in range(4):
        s += [a + da * i, b + db * i]
    nxt = a + da * 4
    t.add("medium", f"Find the next term: {show(s[:7])}, ?  (the last printed '?' is the 8th term)" if False else f"Find the missing term: {show(s[:7])}, ?", s[7], [s[7] + db, s[7] - 2, nxt, s[6] + db * 2 - 1],
          f"Two interleaved series. Odd positions: {', '.join(map(str, s[0::2]))} (+{da}). Even positions: {', '.join(map(str, s[1::2][:3]))}, ? (+{db}). Missing = {s[5]} + {db} = {s[7]}.",
          True, ["alternating", "interleaved"], "two interleaved series")


def sr_second_diff(t):
    rng = t.rng
    a, d0, dd = rng.randint(1, 12), rng.randint(1, 5), rng.choice([2, 3, 4])
    s = [a]
    d = d0
    for _ in range(6):
        s.append(s[-1] + d)
        d += dd
    t.add("medium", f"Find the next term: {show(s[:6])}, ?", s[6], [s[6] + dd, s[6] - dd, s[5] + (s[5] - s[4]), s[6] + 2],
          f"Differences: {', '.join(str(s[i + 1] - s[i]) for i in range(5))}; they rise by {dd}. Next difference = {s[6] - s[5]}, so next term = {s[5]} + {s[6] - s[5]} = {s[6]}.",
          True, ["second-difference"], "differences forming an arithmetic series")


def sr_mul_add(t):
    rng = t.rng
    a, m, c = rng.randint(1, 4), rng.choice([2, 3]), rng.choice([-2, -1, 1, 2, 3])
    s = [a]
    for _ in range(6):
        s.append(s[-1] * m + c)
    t.add("medium", f"Find the next term: {show(s[:6])}, ?", s[6], [s[5] * m, s[5] * m + c + 1, s[5] * m + c - 2, s[5] + (s[5] - s[4]) * m],
          f"Rule: multiply by {m} then {'add' if c > 0 else 'subtract'} {abs(c)}. Check: {s[0]} x {m} {'+' if c > 0 else '-'} {abs(c)} = {s[1]}. Next = {s[5]} x {m} {'+' if c > 0 else '-'} {abs(c)} = {s[6]}.",
          False, ["multiply-add"], "multiply and add a constant each step")


def sr_wrong_arith(t):
    rng = t.rng
    a, d = rng.randint(3, 20), rng.choice([4, 5, 6, 7, 8])
    s = [a + d * i for i in range(7)]
    k = rng.randint(2, 5)
    bad = s[k] + rng.choice([-3, -2, 2, 3])
    shown = s[:k] + [bad] + s[k + 1:]
    pick = rng.sample([i for i in range(7) if i != k], 3)
    cand = [shown[i] for i in pick]
    t.add("medium", f"One term in the series {show(shown)} is wrong. Which one?", bad, cand,
          f"The series should add {d} each time: {', '.join(map(str, s))}. The term {bad} should be {s[k]}.", True, ["wrong-term", "arithmetic"], "find the wrong term in a series")


def sr_wrong_geo(t):
    rng = t.rng
    a, r = rng.randint(2, 5), rng.choice([2, 3])
    s = [a * r ** i for i in range(7)]
    k = rng.randint(2, 5)
    bad = s[k] + rng.choice([-2, 2, 1, -1]) * r
    shown = s[:k] + [bad] + s[k + 1:]
    pick = rng.sample([i for i in range(7) if i != k], 3)
    t.add("hard", f"Find the wrong term in {show(shown)}.", bad, [shown[i] for i in pick],
          f"Each term should be {r} times the previous: {', '.join(map(str, s))}. The term {bad} should be {s[k]}.", False, ["wrong-term", "geometric"])


def sr_missing_middle(t):
    rng = t.rng
    st = rng.randint(2, 6)
    s = [i * (i + 1) for i in range(st, st + 7)]
    k = rng.randint(2, 4)
    t.add("medium", f"Find the missing term: {show(s, k)}", s[k], [s[k] + 2, s[k] - 2, s[k] + 4, s[k] + (s[k + 1] - s[k]) // 2],
          f"Each term is n(n+1): {', '.join(f'{i}x{i + 1}' for i in range(st, st + 3))}, ... The missing place has n = {st + k}: {st + k} x {st + k + 1} = {s[k]}.",
          False, ["missing-term", "pronic"])


def sr_fibo(t):
    rng = t.rng
    a, b = rng.randint(1, 5), rng.randint(2, 7)
    s = [a, b]
    for _ in range(6):
        s.append(s[-1] + s[-2])
    t.add("easy", f"Find the next term: {show(s[:7])}, ?", s[7], [s[6] + s[4], s[7] + 1, s[7] - 2, s[6] * 2 - 1],
          f"Each term is the sum of the two before it. Next = {s[5]} + {s[6]} = {s[7]}.", False, ["fibonacci-type"])


def sr_alt_ops(t):
    rng = t.rng
    m, c = rng.choice([2, 3]), rng.choice([3, 4, 5, 6])
    a = rng.randint(1, 5)
    s = [a]
    for i in range(6):
        s.append(s[-1] * m if i % 2 == 0 else s[-1] + c)
    t.add("hard", f"Find the next term: {show(s[:6])}, ?", s[6], [s[5] * m + c, s[5] + 2 * c, s[6] + 1, s[5] * (m + 1)],
          f"The operations alternate: x{m}, +{c}, x{m}, +{c}, ... The last step used was {'+' if s[5] - s[4] == c else 'x'}, so the next is "
          f"{'x' + str(m) if (5 % 2 == 0) else ''}{s[5]} x {m} = {s[6]}." if False else
          f"The operations alternate: x{m}, +{c}, x{m}, +{c}, and so on. Sequence: {', '.join(map(str, s[:7]))}. The step from {s[5]} is +{c}, giving {s[6]}.",
          False, ["alternating-operations"])


def sr_prime_diff(t):
    rng = t.rng
    a = rng.randint(1, 20)
    p = primes_from(2, 6)
    s = [a]
    for x in p:
        s.append(s[-1] + x)
    t.add("hard", f"Find the next term: {show(s[:6])}, ?", s[6], [s[5] + p[4], s[5] + p[5] + 2, s[5] + 8, s[5] + p[5] - 1],
          f"The differences are the primes {', '.join(map(str, p[:5]))}. The next prime is {p[5]}, so next = {s[5]} + {p[5]} = {s[6]}.", False, ["prime-differences"])


def sr_factorial_ratio(t):
    rng = t.rng
    a = rng.randint(1, 4)
    s = [a]
    for i in range(1, 6):
        s.append(s[-1] * i)
    t.add("hard", f"Find the next term: {show(s[:5])}, ?", s[5], [s[4] * 2, s[4] * 6, s[4] + s[3], s[4] * 4],
          f"Multipliers grow by one: x1, x2, x3, x4, so the next is x5: {s[4]} x 5 = {s[5]}.", False, ["increasing-multiplier"])


def sr_triangular(t):
    rng = t.rng
    st = rng.randint(1, 4)
    s = [i * (i + 1) // 2 for i in range(st, st + 7)]
    t.add("easy", f"Find the next term: {show(s[:6])}, ?", s[6], [s[6] + 1, s[6] - 1, s[5] + (s[5] - s[4]), s[6] + 2],
          f"These are triangular numbers n(n+1)/2. Differences go up by 1 each time: next difference = {s[6] - s[5]}, so next term = {s[6]}.", False, ["triangular"], "triangular number series")


def sr_neg_geo(t):
    rng = t.rng
    a, r = rng.randint(1, 4), rng.choice([-2, -3])
    s = [a * r ** i for i in range(6)]
    t.add("medium", f"Find the next term: {show(s[:5])}, ?", s[5], [-s[5], s[4] * abs(r), s[4] + s[3], s[5] + r],
          f"Each term is multiplied by {r}, so signs alternate. Next = {s[4]} x ({r}) = {s[5]}.", False, ["geometric", "alternating-sign"])


SR_PLAN = [sr_arith, sr_geo, sr_squares, sr_cubes, sr_primes, sr_interleaved, sr_second_diff, sr_mul_add, sr_wrong_arith, sr_wrong_geo,
           sr_missing_middle, sr_fibo, sr_alt_ops, sr_prime_diff, sr_factorial_ratio, sr_triangular, sr_neg_geo, sr_squares, sr_interleaved,
           sr_wrong_arith]

# ---------------------------------------------------------------- PROB


def frac_s(f: Fraction) -> str:
    return f"{f.numerator}/{f.denominator}" if f.denominator != 1 else str(f.numerator)


def pr_dice_sum(t):
    s = t.rng.choice([5, 6, 7, 8, 9, 10, 11])
    cnt = sum(1 for a, b in itertools.product(range(1, 7), repeat=2) if a + b == s)
    f = Fraction(cnt, 36)
    t.add("easy", f"Two fair dice are thrown together. What is the probability that the sum of the numbers is {s}?", frac_s(f),
          [frac_s(Fraction(cnt + 1, 36)), frac_s(Fraction(cnt, 12)), frac_s(Fraction(max(cnt - 1, 1), 36)), frac_s(Fraction(1, s))],
          f"There are 36 equally likely outcomes. Pairs with sum {s}: {cnt}. Probability = {cnt}/36 = {frac_s(f)}.", True, ["dice"], "sum of two dice")


def pr_coin_exact(t):
    n = t.rng.choice([4, 5, 6])
    k = t.rng.randint(1, n - 1)
    f = Fraction(math.comb(n, k), 2 ** n)
    t.add("medium", f"A fair coin is tossed {n} times. What is the probability of getting exactly {k} heads?", frac_s(f),
          [frac_s(Fraction(1, 2 ** n)), frac_s(Fraction(k, n)), frac_s(Fraction(math.comb(n, k), 2 ** (n - 1))), frac_s(Fraction(math.comb(n, k) + 1, 2 ** n))],
          f"Favourable = C({n},{k}) = {math.comb(n, k)}; total outcomes = 2^{n} = {2 ** n}. Probability = {frac_s(f)}.", False, ["coins", "binomial"], "exactly k heads in n tosses")


def pr_coin_atleast(t):
    n = t.rng.choice([3, 4, 5, 6])
    f = 1 - Fraction(1, 2 ** n)
    t.add("easy", f"A fair coin is tossed {n} times. What is the probability of getting at least one head?", frac_s(f),
          [frac_s(Fraction(1, 2 ** n)), frac_s(Fraction(1, 2)), frac_s(Fraction(n, 2 ** n)), frac_s(Fraction(2 ** n - 2, 2 ** n))],
          f"Complement: no head means all tails, probability 1/{2 ** n}. So the answer is 1 - 1/{2 ** n} = {frac_s(f)}.", True, ["coins", "complement"], "at least one head")


def pr_balls_same(t):
    r, b = t.rng.randint(3, 7), t.rng.randint(3, 6)
    f = Fraction(math.comb(r, 2), math.comb(r + b, 2))
    t.add("medium", f"A bag has {r} red and {b} blue balls. Two balls are drawn at random without replacement. What is the probability that both are red?", frac_s(f),
          [frac_s(Fraction(r * r, (r + b) ** 2)), frac_s(Fraction(r, r + b)), frac_s(Fraction(r * b, math.comb(r + b, 2))), frac_s(Fraction(math.comb(b, 2), math.comb(r + b, 2)))],
          f"Both red = C({r},2)/C({r + b},2) = {math.comb(r, 2)}/{math.comb(r + b, 2)} = {frac_s(f)}. Using {r}/{r + b} twice assumes replacement.", True, ["balls", "without-replacement"], "two balls of the same colour")


def pr_balls_mixed(t):
    r, b = t.rng.randint(3, 7), t.rng.randint(3, 7)
    f = Fraction(r * b, math.comb(r + b, 2))
    t.add("medium", f"A box holds {r} green and {b} yellow marbles. Two are picked at random together. What is the probability that one is green and one is yellow?", frac_s(f),
          [frac_s(Fraction(r * b, (r + b) ** 2)), frac_s(Fraction(math.comb(r, 2) + math.comb(b, 2), math.comb(r + b, 2))), frac_s(Fraction(r * b, math.comb(r + b, 2) * 2)), frac_s(Fraction(r, r + b))],
          f"Favourable = {r} x {b} = {r * b}; total = C({r + b},2) = {math.comb(r + b, 2)}. Probability = {frac_s(f)}.", False, ["balls", "combinations"], "one of each colour")


def pr_card_or(t):
    rank = t.rng.choice(["king", "queen", "ace", "jack"])
    art = "an" if rank == "ace" else "a"
    suit = t.rng.choice(["heart", "spade", "club", "diamond"])
    deck = [(r, s) for r in ["ace", "king", "queen", "jack"] + list(range(2, 11)) for s in ["heart", "spade", "club", "diamond"]]
    cnt = sum(1 for r, s in deck if r == rank or s == suit)
    f = Fraction(cnt, 52)
    t.add("medium", f"One card is drawn from a well-shuffled pack of 52. What is the probability that it is {art} {rank} or a {suit}?", frac_s(f),
          [frac_s(Fraction(17, 52)), frac_s(Fraction(4 + 13 - 2, 52)), frac_s(Fraction(4 * 13, 52)), frac_s(Fraction(4 + 12, 52) + Fraction(1, 52))],
          f"Ranks: 4, suit: 13, the {rank} of {suit}s counted twice. Favourable = 4 + 13 - 1 = {cnt}. Probability = {cnt}/52 = {frac_s(f)}.", False, ["cards", "addition-rule"], "card is a rank or a suit")


def pr_committee(t):
    m, w, k = t.rng.randint(4, 7), t.rng.randint(3, 6), t.rng.randint(3, 4)
    cnt = math.comb(m + w, k) - math.comb(m, k)
    t.add("medium", f"A committee of {k} is chosen from {m} men and {w} women. In how many ways can it include at least one woman?", cnt,
          [math.comb(w, 1) * math.comb(m + w - 1, k - 1), math.comb(m + w, k), math.comb(m, k), math.comb(w, k)],
          f"Total = C({m + w},{k}) = {math.comb(m + w, k)}. All men = C({m},{k}) = {math.comb(m, k)}. At least one woman = {math.comb(m + w, k)} - {math.comb(m, k)} = {cnt}. "
          f"Choosing one woman first then any others counts many committees more than once.", True, ["combinations", "at-least-one"], "committee with at least one woman")


def pr_word_arrange(t):
    word = t.rng.choice(["LEVEL", "BANANA", "SUCCESS", "COMMITTEE", "PAPER", "ALLOY", "ENGINEER", "LETTER"])
    if len(word) > 8:
        word = "SUCCESS"
    cnt = len(set(itertools.permutations(word)))
    from collections import Counter
    c = Counter(word)
    f = math.factorial(len(word))
    for v in c.values():
        f //= math.factorial(v)
    assert f == cnt
    reps = ", ".join(f"{ch} x{v}" for ch, v in c.items() if v > 1)
    t.add("medium", f"In how many distinct ways can the letters of the word {word} be arranged?", cnt,
          [math.factorial(len(word)), cnt * 2 if cnt * 2 != math.factorial(len(word)) else cnt + 60, cnt // 2, math.factorial(len(word) - 1)],
          f"{len(word)} letters with repeats ({reps}). Ways = {len(word)}!/(product of repeat factorials) = {math.factorial(len(word))}/{math.factorial(len(word)) // cnt} = {cnt}.",
          True, ["permutations", "repeated-letters"], "arrangements of letters with repetition")


def pr_handshake(t):
    n = t.rng.choice([8, 10, 12, 15, 20])
    t.add("easy", f"At a meeting each of {n} people shakes hands once with every other person. How many handshakes take place?", math.comb(n, 2),
          [n * (n - 1), n * n, math.comb(n, 2) + n, n * (n - 1) // 2 - 1],
          f"Each handshake is a pair: C({n},2) = {n} x {n - 1}/2 = {math.comb(n, 2)}. n(n-1) counts every handshake twice.", False, ["combinations", "handshake"], "handshakes among n people")


def pr_diagonals(t):
    n = t.rng.choice([8, 9, 10, 12, 15])
    t.add("medium", f"How many diagonals does a convex polygon with {n} sides have?", n * (n - 3) // 2,
          [math.comb(n, 2), n * (n - 3), math.comb(n, 2) - n - 1, n * (n - 3) // 2 + n],
          f"Pairs of vertices = C({n},2) = {math.comb(n, 2)}; subtract the {n} sides: {math.comb(n, 2)} - {n} = {n * (n - 3) // 2}.", False, ["combinations", "polygon"])


def pr_numbers(t):
    digits = t.rng.choice([[1, 2, 3, 4, 5], [0, 1, 2, 3, 4], [0, 2, 4, 5, 7], [1, 3, 5, 6, 8], [0, 1, 3, 5, 6, 8]])
    cnt = sum(1 for p in itertools.permutations(digits, 3) if p[0] != 0)
    n = len(digits)
    t.add("medium", f"How many 3-digit numbers can be formed from the digits {', '.join(map(str, digits))} if no digit may repeat?", cnt,
          [n * (n - 1) * (n - 2), n ** 3, math.comb(n, 3), cnt + (n - 1) * (n - 2) if 0 in digits else cnt + 6],
          ("The hundreds place cannot be 0, so choose it in %d ways, then %d and %d ways for the rest: %d x %d x %d = %d." % (n - 1, n - 1, n - 2, n - 1, n - 1, n - 2, cnt))
          if 0 in digits else f"{n} x {n - 1} x {n - 2} = {cnt} arrangements, since every digit may lead.",
          False, ["permutations", "digits"], "forming numbers from given digits")


def pr_circular(t):
    n = t.rng.randint(5, 8)
    together = 2 * math.factorial(n - 2)
    t.add("hard", f"In how many ways can {n} people sit around a round table if two particular people must sit next to each other?", together,
          [math.factorial(n - 1), 2 * math.factorial(n - 1), math.factorial(n - 2), math.factorial(n)],
          f"Treat the pair as one unit: {n - 1} units in a circle give ({n - 1} - 1)! = {math.factorial(n - 2)} ways; the pair can swap in 2 ways. Total = 2 x {math.factorial(n - 2)} = {together}.",
          False, ["circular-permutation"], "circular arrangement with two together")


def pr_dice_even(t):
    kind = t.rng.choice(["even", "multiple_of_3", "multiple_of_4"])
    rule = {"even": lambda x: x % 2 == 0, "multiple_of_3": lambda x: x % 3 == 0, "multiple_of_4": lambda x: x % 4 == 0}[kind]
    label = {"even": "an even number", "multiple_of_3": "a multiple of 3", "multiple_of_4": "a multiple of 4"}[kind]
    cnt = sum(1 for a, b in itertools.product(range(1, 7), repeat=2) if rule(a + b))
    f = Fraction(cnt, 36)
    t.add("medium", f"Two fair dice are rolled. What is the probability that the sum is {label}?", frac_s(f),
          [frac_s(Fraction(cnt + 2, 36)), frac_s(Fraction(cnt, 18)), frac_s(Fraction(cnt - 1, 36)), frac_s(Fraction(1, 6) if f != Fraction(1, 6) else Fraction(1, 4))],
          f"Counting the 36 outcomes, {cnt} give a sum that is {label}. Probability = {cnt}/36 = {frac_s(f)}.", False, ["dice"], "dice sum with a property")


def pr_two_cards(t):
    rank = t.rng.choice(["aces", "kings", "queens"])
    f = Fraction(math.comb(4, 2), math.comb(52, 2))
    t.add("hard", f"Two cards are drawn together from a pack of 52. What is the probability that both are {rank}?", frac_s(f),
          [frac_s(Fraction(4, 52) ** 2), frac_s(Fraction(4, 52)), frac_s(Fraction(2, 52)), frac_s(Fraction(math.comb(4, 2), 52))],
          f"Favourable = C(4,2) = 6; total = C(52,2) = 1326. Probability = 6/1326 = {frac_s(f)}. Squaring 4/52 would be correct only with replacement.", False, ["cards", "without-replacement"], "two cards of the same rank")


def pr_divisible(t):
    n = t.rng.choice([30, 40, 50, 60, 100])
    a, b = t.rng.choice([(2, 3), (3, 5), (2, 5), (3, 4)])
    cnt = sum(1 for x in range(1, n + 1) if x % a == 0 or x % b == 0)
    f = Fraction(cnt, n)
    t.add("hard", f"A number is chosen at random from 1 to {n}. What is the probability that it is divisible by {a} or {b}?", frac_s(f),
          [frac_s(Fraction(n // a + n // b, n)), frac_s(Fraction(n // (a * b), n)), frac_s(Fraction(cnt + 1, n)), frac_s(Fraction(cnt - 2, n))],
          f"Multiples of {a}: {n // a}; of {b}: {n // b}; of both ({a * b}): {n // (a * b)}. Union = {n // a} + {n // b} - {n // (a * b)} = {cnt}. Probability = {cnt}/{n} = {frac_s(f)}.",
          False, ["addition-rule", "divisibility"])


def pr_seat_rows(t):
    n = t.rng.randint(4, 7)
    k = 3
    cnt = math.perm(n, k)
    t.add("easy", f"In how many ways can a president, a secretary and a treasurer be chosen from {n} members, if no member holds two posts?", cnt,
          [math.comb(n, k), n ** k, math.factorial(n), cnt + n],
          f"Order matters (different posts): nPr = {n} x {n - 1} x {n - 2} = {cnt}. C({n},3) = {math.comb(n, k)} ignores who gets which post.", False, ["permutations", "posts"], "choosing office-bearers")


PR_PLAN = [pr_dice_sum, pr_coin_exact, pr_coin_atleast, pr_balls_same, pr_balls_mixed, pr_card_or, pr_committee, pr_word_arrange, pr_handshake,
           pr_diagonals, pr_numbers, pr_circular, pr_dice_even, pr_two_cards, pr_divisible, pr_seat_rows, pr_word_arrange, pr_committee]

PLANS = {"q_di": DI_PLAN, "q_stats": ST_PLAN, "q_series": SR_PLAN, "q_prob": PR_PLAN}


def main() -> None:
    for i, (topic, plan) in enumerate(PLANS.items()):
        t = Topic(topic, random.Random(SEED + i))
        for fn in plan:
            for _ in range(30):
                fn(t)
                toks = set(t.items[-1]["question"].lower().split())
                if all(len(toks & set(o["question"].lower().split())) / len(toks | set(o["question"].lower().split())) < 0.88 for o in t.items[:-1]):
                    break
                t.items.pop()
            else:
                raise RuntimeError(f"{topic}: could not generate a distinct question")
        (OUT_DIR / f"{topic}.gen.json").write_text(json.dumps(t.items, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
        print(f"{topic}: {len(t.items)} generated")


if __name__ == "__main__":
    main()
