"""Parametric generator for the arithmetic quant topics (writes content/questions/<topic>.gen.json).

Every answer is computed here with exact fractions; options are built from the correct value
plus distractors that mirror common mistakes. Output is deterministic (fixed per-topic seed).
"""
from __future__ import annotations

import json
import random
import re
from fractions import Fraction as F
from math import gcd
from pathlib import Path

OUT_DIR = Path(__file__).resolve().parents[2] / "content" / "questions"
SEEDS = {"q_percent": 6101, "q_ratio": 6102, "q_profit": 6103, "q_tsd": 6104, "q_work": 6105, "q_avg_age": 6106}
FIRST_NUMBER = 500


def fmt(x) -> str:
    x = F(x)
    if x.denominator == 1:
        return str(x.numerator)
    return f"{float(x):.2f}".rstrip("0").rstrip(".")


def pct(x) -> str:
    return f"{fmt(x)}%"


def inr(x) -> str:
    return f"Rs {fmt(x)}"


def pick_wrongs(correct: str, wrongs: list[str]) -> list[str]:
    seen = {correct}
    out: list[str] = []
    for w in wrongs:
        if w not in seen:
            seen.add(w)
            out.append(w)
    match = re.search(r"\d+(?:\.\d+)?", correct)
    if len(out) < 3 and match:
        base = F(match.group())
        for factor in (F(11, 10), F(9, 10), F(6, 5), F(4, 5), F(3, 2), F(2, 3), F(2), F(1, 2)):
            cand = correct[: match.start()] + fmt(base * factor) + correct[match.end():]
            if cand not in seen:
                seen.add(cand)
                out.append(cand)
            if len(out) >= 3:
                break
    if len(out) < 3:
        raise ValueError(f"not enough distinct distractors for {correct}: {wrongs}")
    return out[:3]


class Topic:
    def __init__(self, topic_id: str) -> None:
        self.id = topic_id
        self.rng = random.Random(SEEDS[topic_id])
        self.items: list[dict] = []

    def add(self, difficulty, question, correct, wrongs, explanation, tags, high_yield, pattern=None) -> None:
        wrong3 = pick_wrongs(correct, wrongs)
        position = len(self.items) % 4
        options = wrong3[:position] + [correct] + wrong3[position:]
        # rotate which wrong sits where so distractor order is not fixed
        item = {
            "id": f"A-{self.id}-{FIRST_NUMBER + len(self.items)}",
            "section": "A",
            "topic": self.id,
            "difficulty": difficulty,
            "question": question,
            "options": options,
            "answer": position,
            "explanation": explanation,
            "high_yield": high_yield,
            "tags": tags,
        }
        if pattern:
            item["source_pattern"] = pattern
        self.items.append(item)


def signed(v) -> str:
    v = F(v)
    return f"{fmt(abs(v))}% {'increase' if v > 0 else 'decrease'}"


# ---------------------------------------------------------------- percentages
def gen_percent(t: Topic) -> None:
    r = t.rng
    for _ in range(3):  # successive change
        a, b = r.choice([10, 15, 20, 25, 30, 40, 50]), r.choice([10, 12, 15, 20, 25, 30, 40])
        net = F((100 + a) * (100 - b), 100) - 100
        item = r.choice(["gadget", "ticket", "share", "laptop"])
        q = f"The price of a {item} is first raised by {a}% and the new price is then cut by {b}%. What is the net change in the original price?"
        t.add("easy", q, signed(net), [signed(a - b), signed(-net), signed(net + 3), signed(net - 3)],
              f"Multiplier = {F(100 + a, 100)} x {F(100 - b, 100)} = {fmt(F((100 + a) * (100 - b), 10000))}, i.e. a net {signed(net)}. "
              f"Subtracting {b} from {a} ignores that the cut applies to the raised price.",
              ["successive-change"], True, "successive percentage change")
    for _ in range(3):  # population-style two-stage
        while True:
            p0, a, b = 1000 * r.randint(2, 40), r.choice([5, 10, 15, 20, 25]), r.choice([5, 10, 20, 25])
            end = F(p0 * (100 + a) * (100 - b), 10000)
            if end.denominator == 1:
                break
        q = (f"A town had {p0} residents. Its population rose by {a}% in one year and fell by {b}% in the next. "
             f"How many residents does it have now?")
        t.add("medium", q, fmt(end), [fmt(p0 * (100 + a - b) // 100), fmt(p0), fmt(end + 100 * r.randint(1, 3)), fmt(end - 100)],
              f"{p0} x {fmt(F(100 + a, 100))} = {fmt(F(p0 * (100 + a), 100))}; then x {fmt(F(100 - b, 100))} = {fmt(end)}.",
              ["population", "successive-change"], True, "population growth then fall")
    for i in range(3):  # pass marks
        while True:
            total, p = 100 * r.randint(4, 12), r.choice([30, 35, 40, 45, 50])
            need = F(total * p, 100)
            got = need - r.randint(8, 30)
            if got > 0 and need.denominator == 1:
                break
        short = need - got
        q = [f"A candidate needs {p}% to pass. He scored {fmt(got)} marks and failed by {fmt(short)} marks. What is the maximum mark of the paper?",
             f"To clear an exam one must secure {p}% of the full marks. Leela got {fmt(got)}, which is {fmt(short)} short of the pass mark. Find the full marks.",
             f"The pass mark of a test is {p}% of the total. A student with {fmt(got)} marks is {fmt(short)} marks below passing. What is the total of the test?"][i]
        t.add("easy", q, fmt(total), [fmt(total + 50), fmt(total - 50), fmt(F((got + short) * 100, p + 10)), fmt(total + 100)],
              f"Pass mark = {fmt(got)} + {fmt(short)} = {fmt(need)}, which is {p}% of the total, so total = {fmt(need)} x 100 / {p} = {total}.",
              ["pass-marks"], True, "pass marks and shortfall")
    for _ in range(3):  # consumption reduction
        rise = r.choice([25, 60, 100, 150, 300, 400, 900])
        cut = F(100 * rise, 100 + rise)
        what = r.choice(["sugar", "cooking oil", "fuel", "rice"])
        q = (f"The price of {what} goes up by {rise}%. By what percent must a family reduce its consumption of {what} "
             f"so that the monthly spending stays the same?")
        t.add("medium", q, pct(cut), [pct(rise), pct(F(rise, 2)), pct(100 - cut), pct(cut + 10)],
              f"Reduction = {rise} x 100 / (100 + {rise}) = {fmt(cut)}%. Answering {rise}% is the trap: the cut applies to the larger new price base.",
              ["price-consumption"], True, "price rise and consumption cut")
    for _ in range(3):  # one more than other
        p = r.choice([20, 25, 40, 60, 100, 150, 300])
        less = F(100 * p, 100 + p)
        q = f"Meera's salary is {p}% more than Tara's. Tara's salary is what percent less than Meera's?"
        t.add("medium", q, pct(less), [pct(p), pct(less + 5), pct(F(p, 2)), pct(100 - p if p < 100 else p - 50)],
              f"If Tara = 100, Meera = {100 + p}. Gap {p} on a base of {100 + p} gives {p} x 100 / {100 + p} = {fmt(less)}%.",
              ["reverse-percent"], True, "A more than B, B less than A")
    for _ in range(3):  # reverse after successive change
        while True:
            orig, a, b = r.randint(2, 30) * 100, r.choice([10, 20, 25, 30, 50]), r.choice([10, 20, 25, 40])
            end = F(orig * (100 + a) * (100 - b), 10000)
            if end.denominator == 1:
                break
        q = (f"A number is increased by {a}% and the result is then decreased by {b}%, giving {fmt(end)}. "
             f"What was the original number?")
        t.add("hard", q, fmt(orig), [fmt(end), fmt(F(end * 100, 100 + a - b)), fmt(orig + 100), fmt(orig - 100)],
              f"Net multiplier = {fmt(F((100 + a) * (100 - b), 10000))}. Original = {fmt(end)} / {fmt(F((100 + a) * (100 - b), 10000))} = {orig}. "
              f"Using net {a - b}% instead of the two stages gives a wrong base.",
              ["reverse-percent", "successive-change"], False)


# ----------------------------------------------------------------- ratio
def red(a: int, b: int) -> tuple[int, int]:
    g = gcd(a, b)
    return a // g, b // g


def gen_ratio(t: Topic) -> None:
    r = t.rng
    names = [("Asha", "Bilal", "Chitra"), ("Dev", "Esha", "Farid"), ("Gita", "Hari", "Indu"), ("Jai", "Kiran", "Lata")]
    for i in range(3):  # divide amount
        a, b, c = r.sample(range(2, 10), 3)
        k = r.randint(10, 90) * 10
        total = k * (a + b + c)
        who = r.choice([1, 2])
        n = names[i]
        q = f"Rs {total} is shared among {n[0]}, {n[1]} and {n[2]} in the ratio {a}:{b}:{c}. How much does {n[who]} receive?"
        share = [a, b, c][who] * k
        t.add("easy", q, inr(share), [inr([a, b, c][who - 1] * k), inr(F(total, 3)), inr([a, b, c][2] * k if who == 1 else b * k), inr(share + 10 * k)],
              f"Sum of parts = {a + b + c}; one part = {total}/{a + b + c} = {k}. {n[who]} gets {[a, b, c][who]} x {k} = {share}.",
              ["sharing"], True, "dividing an amount in a ratio")
    for _ in range(3):  # add to both
        while True:
            a, b, k, x = r.randint(2, 9), r.randint(2, 9), r.randint(2, 12), r.randint(3, 15)
            if a == b:
                continue
            c, d = red(a * k + x, b * k + x)
            if (a * d - b * c) != 0 and F(x * (c - d), a * d - b * c) == k:
                break
        q = (f"Two numbers are in the ratio {a}:{b}. When {x} is added to each, the ratio becomes {c}:{d}. "
             f"Find the sum of the original numbers.")
        t.add("hard", q, fmt(k * (a + b)), [fmt(c * x + d * x), fmt(k * (a + b) + 2 * x), fmt(k * (a + b) - x), fmt((c + d) * k)],
              f"Let the numbers be {a}k and {b}k. ({a}k + {x}) x {d} = ({b}k + {x}) x {c} gives k = {k}. Sum = {a + b} x {k} = {k * (a + b)}.",
              ["ratio-change"], True, "ratio after adding a constant")
    for _ in range(3):  # partnership
        while True:
            x, y = 1000 * r.randint(2, 9), 1000 * r.randint(2, 9)
            m = r.choice([2, 3, 4, 6])
            wa, wb = x * 12, y * (12 - m)
            ra, rb = red(wa, wb)
            if ra + rb <= 25 and (ra, rb) != (1, 1):
                break
        k = r.randint(2, 9) * 100
        profit = k * (ra + rb)
        q = (f"Nikhil starts a venture with Rs {x}. Omar joins {m} months later with Rs {y}. "
             f"At the end of the year the profit is Rs {profit}. What is Nikhil's share?")
        t.add("medium", q, inr(ra * k), [inr(rb * k), inr(F(profit, 2)), inr(F(x * profit, x + y)), inr(ra * k + k)],
              f"Capital-time: Nikhil {x} x 12 = {wa}, Omar {y} x {12 - m} = {wb}; ratio {ra}:{rb}. One part = {profit}/{ra + rb} = {k}; Nikhil = {ra * k}. "
              f"Splitting by capital alone ignores the {m} months.",
              ["partnership"], True, "partnership with unequal time")
    for _ in range(3):  # alligation
        while True:
            p1, p2 = r.randint(20, 40), r.randint(45, 80)
            m = r.randint(p1 + 1, p2 - 1)
            x, y = red(p2 - m, m - p1)
            if x + y <= 9 and (x, y) != (1, 1):
                break
        q = (f"Rice at Rs {p1} per kg is mixed with rice at Rs {p2} per kg so that the mixture is worth Rs {m} per kg. "
             f"In what ratio (cheaper : dearer) are they mixed?")
        t.add("medium", q, f"{x}:{y}", [f"{y}:{x}", f"{m - p1}:{p2 - m + 1}", f"{p2 - m + 1}:{m - p1}", f"{x + 1}:{y}"],
              f"Alligation: cheaper : dearer = ({p2} - {m}) : ({m} - {p1}) = {p2 - m}:{m - p1} = {x}:{y}. The crossed difference is the usual slip.",
              ["alligation"], True, "alligation of two prices")
    for i in range(3):  # replacement twice
        while True:
            v0, rem = r.choice([20, 25, 30, 40, 45, 50, 60, 80, 100, 125]), r.choice([2, 4, 5, 6, 10, 15, 20])
            if rem * 2 >= v0 or (v0 - rem) ** 2 % v0:
                continue
            left = (v0 - rem) ** 2 // v0
            break
        q = [f"A tank holds {v0} litres of pure milk. {rem} litres are drawn off and replaced by water, and the same is done once more. How many litres of milk are in the tank now?",
             f"From a drum of {v0} litres of pure juice, {rem} litres are removed and topped up with water; the step is repeated one more time. How much juice is still in the drum?",
             f"A vessel contains {v0} litres of pure ghee. Twice in a row, {rem} litres are taken out and replaced with oil. What quantity of ghee remains?"][i]
        t.add("hard", q, fmt(left), [fmt(v0 - 2 * rem), fmt(F((v0 - rem) * (v0 - 2 * rem), v0) + 1), fmt(left + rem), fmt(v0 - rem)],
              f"Milk left = {v0} x (1 - {rem}/{v0})^2 = {(v0 - rem)}^2 / {v0} = {left}. Taking away {rem} twice ({v0 - 2 * rem}) forgets that the second draw also removes water.",
              ["replacement", "mixture"], False)
    for _ in range(3):  # compound ratio
        a, b, c, d = r.sample(range(2, 10), 4)
        x, y = red(a * c, b * d)
        q = f"If P:Q = {a}:{b} and Q:R = {c}:{d}, what is P:R?"
        t.add("easy", q, f"{x}:{y}", [f"{a * d}:{b * c}", f"{a + c}:{b + d}", f"{x}:{y + 1}", f"{y}:{x}"],
              f"P:R = ({a} x {c}) : ({b} x {d}) = {a * c}:{b * d} = {x}:{y}. Q is the link, so multiply the first terms and the second terms.",
              ["compound-ratio"], False)


# ------------------------------------------------------------ profit / interest
def gen_profit(t: Topic) -> None:
    r = t.rng
    for _ in range(3):  # markup and discount
        m, d = r.choice([20, 25, 30, 40, 50, 60]), r.choice([10, 15, 20, 25, 30])
        prof = F((100 + m) * (100 - d), 100) - 100
        cp = r.randint(4, 20) * 100
        q = (f"A shopkeeper marks goods {m}% above cost price and then allows a discount of {d}%. "
             f"If the cost price is Rs {cp}, what is the profit or loss percent?")
        t.add("medium", q, pct(abs(prof)) + (" profit" if prof > 0 else " loss"),
              [pct(abs(m - d)) + " profit", pct(abs(prof)) + (" loss" if prof > 0 else " profit"), pct(abs(prof) + 2) + " profit", pct(m + d) + " profit"],
              f"Marked = {fmt(F(cp * (100 + m), 100))}; selling = marked x {fmt(F(100 - d, 100))} = {fmt(F(cp * (100 + m) * (100 - d), 10000))}. "
              f"Against cost {cp} that is {fmt(abs(prof))}% {'profit' if prof > 0 else 'loss'}. Taking {m} - {d} treats the discount as a share of cost.",
              ["markup", "discount"], True, "marked price and discount")
    for _ in range(3):  # cost from selling price
        while True:
            cp, p = r.randint(8, 60) * 50, r.choice([10, 12, 20, 25, 30, 40])
            sp = F(cp * (100 + p), 100)
            if sp.denominator == 1:
                break
        loss = r.random() < 0.4
        if loss:
            sp = F(cp * (100 - p), 100)
            q = f"By selling a bicycle for Rs {fmt(sp)}, a dealer loses {p}%. What is the cost price of the bicycle?"
            wrongs = [inr(F(sp * (100 + p), 100)), inr(sp + F(sp * p, 100)), inr(cp + 50), inr(cp - 50)]
            note = f"CP = SP x 100/(100 - {p}) = {fmt(sp)} x 100/{100 - p} = {cp}."
        else:
            q = f"A trader sells a cooler for Rs {fmt(sp)} and earns a profit of {p}%. What did the cooler cost him?"
            wrongs = [inr(F(sp * (100 - p), 100)), inr(sp - F(sp * p, 100)), inr(cp + 50), inr(cp - 50)]
            note = f"CP = SP x 100/(100 + {p}) = {fmt(sp)} x 100/{100 + p} = {cp}."
        t.add("easy", q, inr(cp), wrongs, note + " Taking the percent off the selling price uses the wrong base.", ["cost-price"], True, "find cost price from profit or loss")
    for i in range(3):  # two articles same SP
        p, s = r.choice([10, 20, 25, 40]), r.choice([1200, 2400, 3000, 4800, 6000])
        cp_gain, cp_loss = F(s * 100, 100 + p), F(s * 100, 100 - p)
        net = 2 * s - cp_gain - cp_loss
        q = [f"Two radios are each sold for Rs {s}. One is sold at a gain of {p}% and the other at a loss of {p}%. What is the overall result of the deal in rupees?",
             f"A dealer sells a fan and a heater at Rs {s} apiece, making {p}% profit on the fan and {p}% loss on the heater. What is his net result on the two sales?",
             f"Two phones are priced at Rs {s} each when sold; the first brings a {p}% gain and the second a {p}% loss. Find the total gain or loss."][i]
        t.add("hard", q, f"Loss of {inr(abs(net))}", ["No gain, no loss", f"Gain of {inr(abs(net))}", f"Loss of {inr(F(s * p, 100))}", f"Loss of {inr(abs(net) * 2)}"],
              f"CP of the first = {s} x 100/{100 + p} = {fmt(cp_gain)}; CP of the second = {s} x 100/{100 - p} = {fmt(cp_loss)}. "
              f"Total CP = {fmt(cp_gain + cp_loss)} against revenue {2 * s}, so a loss of {fmt(abs(net))} (= {p}^2/100 percent of the cost). It is not zero.",
              ["equal-sp"], True, "same selling price, gain and loss percent")
    for _ in range(3):  # simple interest
        while True:
            pr, rate, yrs = r.randint(5, 40) * 500, r.choice([4, 5, 6, 8, 10, 12]), r.randint(2, 6)
            si = F(pr * rate * yrs, 100)
            if si.denominator == 1:
                break
        q = f"What is the amount payable after {yrs} years on a simple-interest loan of Rs {pr} at {rate}% per annum?"
        t.add("easy", q, inr(pr + si), [inr(si), inr(F(pr * (100 + rate) ** yrs, 100 ** yrs)), inr(pr + si + pr // 10), inr(pr + F(si, 2))],
              f"SI = {pr} x {rate} x {yrs}/100 = {fmt(si)}. Amount = principal + interest = {fmt(pr + si)}. The interest alone is not the amount.",
              ["simple-interest"], True, "simple interest amount")
    for _ in range(3):  # compound interest
        while True:
            rate, yrs, pr = r.choice([5, 10, 20]), r.choice([2, 3]), 1000 * r.randint(2, 12)
            amt = F(pr) * F(100 + rate, 100) ** yrs
            if amt.denominator == 1:
                break
        ci = amt - pr
        si = F(pr * rate * yrs, 100)
        q = f"Find the compound interest on Rs {pr} for {yrs} years at {rate}% per annum, compounded yearly."
        t.add("medium", q, inr(ci), [inr(si), inr(amt), inr(ci + F(pr, 100)), inr(ci - F(pr, 100))],
              f"Amount = {pr} x ({fmt(F(100 + rate, 100))})^{yrs} = {fmt(amt)}. CI = {fmt(amt)} - {pr} = {fmt(ci)}. Simple interest would be {fmt(si)}; "
              f"{fmt(amt)} is the amount, not the interest.",
              ["compound-interest"], True, "compound interest, yearly")
    for _ in range(3):  # CI - SI two years
        rate, pr = r.choice([4, 5, 8, 10, 20, 25]), r.choice([2000, 2500, 4000, 5000, 8000, 10000, 12500])
        diff = F(pr * rate * rate, 10000)
        q = (f"What is the difference between the compound interest and the simple interest on Rs {pr} "
             f"for 2 years at {rate}% per annum?")
        t.add("medium", q, inr(diff), [inr(F(pr * rate, 100)), inr(diff * 2), inr(F(pr * rate * rate, 1000)), inr(diff + 10)],
              f"For two years CI - SI = P x (R/100)^2 = {pr} x {fmt(F(rate, 100))}^2 = {fmt(diff)}. It is the interest earned on the first year's interest.",
              ["ci-si-difference"], True, "CI minus SI for 2 years")


# ---------------------------------------------------------- time, speed, distance
def gen_tsd(t: Topic) -> None:
    r = t.rng
    pairs = r.sample([(40, 60), (30, 45), (20, 30), (60, 90), (50, 75), (24, 40), (36, 45), (48, 72)], 3)
    for i, (a, b) in enumerate(pairs):  # average speed
        avg = F(2 * a * b, a + b)
        q = [f"A courier drives from town X to town Y at {a} km/h and returns along the same road at {b} km/h. What is the average speed for the whole trip?",
             f"A bus goes to a hill station at {a} km/h and comes back by the same route at {b} km/h. Find its average speed over the round trip.",
             f"Going to office a man drives at {a} km/h; coming home on the same road he drives at {b} km/h. What is his mean speed for the two journeys?"][i]
        t.add("easy", q, f"{fmt(avg)} km/h", [f"{fmt(F(a + b, 2))} km/h", f"{fmt(avg + 2)} km/h", f"{fmt(avg - 2)} km/h", f"{fmt(abs(a - b))} km/h"],
              f"Equal distances: average = 2ab/(a + b) = 2 x {a} x {b}/{a + b} = {fmt(avg)} km/h. The simple mean {fmt(F(a + b, 2))} is wrong because more time is spent at the slower speed.",
              ["average-speed"], True, "average speed for equal distances")
    for _ in range(3):  # train and platform
        while True:
            v, length, tm = r.choice([36, 54, 72, 90, 108]), r.choice([100, 120, 150, 180, 200, 240]), r.randint(12, 40)
            plat = F(v * 5, 18) * tm - length
            if plat > 0 and plat.denominator == 1:
                break
        q = (f"A train {length} m long runs at {v} km/h. It takes {tm} seconds to cross a platform completely. "
             f"What is the length of the platform?")
        t.add("medium", q, f"{fmt(plat)} m", [f"{fmt(plat + length)} m", f"{fmt(plat - length) if plat > length else fmt(plat + 50)} m", f"{fmt(F(v * 5, 18) * tm)} m", f"{fmt(plat + 50)} m"],
              f"Speed = {v} x 5/18 = {fmt(F(v * 5, 18))} m/s. Distance in {tm} s = {fmt(F(v * 5, 18) * tm)} m = train + platform, so platform = {fmt(F(v * 5, 18) * tm)} - {length} = {fmt(plat)} m.",
              ["train", "platform"], True, "train crossing a platform")
    for _ in range(3):  # two trains opposite
        while True:
            s1, s2 = r.randrange(30, 80, 6), r.randrange(30, 80, 6)
            if (s1 + s2) % 18 or s1 == s2:
                continue
            l1, l2 = r.choice([110, 130, 150, 170, 190, 210]), r.choice([90, 120, 140, 160, 180, 230])
            tm = F((l1 + l2) * 18, (s1 + s2) * 5)
            if tm.denominator == 1:
                break
        q = (f"Two trains of lengths {l1} m and {l2} m run towards each other on parallel tracks at {s1} km/h and {s2} km/h. "
             f"How many seconds do they take to cross each other?")
        same = F((l1 + l2) * 18, abs(s1 - s2) * 5)
        t.add("medium", q, f"{fmt(tm)} s", [f"{fmt(same)} s", f"{fmt(tm + 2)} s", f"{fmt(tm - 1)} s", f"{fmt(F(l1 * 18, (s1 + s2) * 5))} s"],
              f"Relative speed = {s1} + {s2} = {s1 + s2} km/h = {fmt(F((s1 + s2) * 5, 18))} m/s. Distance to clear = {l1} + {l2} = {l1 + l2} m, so time = {fmt(tm)} s. "
              f"Subtracting speeds is for trains moving the same way.",
              ["train", "relative-speed"], True, "two trains crossing, opposite directions")
    for _ in range(3):  # boat and stream
        while True:
            b, s = r.randint(6, 18), r.randint(2, 5)
            if b <= s + 1:
                continue
            d = (b + s) * (b - s) * r.randint(1, 2)
            if d <= 200:
                break
        down, up = F(d, b + s), F(d, b - s)
        q = (f"A boat goes {d} km downstream and comes back to the start. Its speed in still water is {b} km/h and the stream flows at {s} km/h. "
             f"How long does the full round trip take (in hours)?")
        t.add("hard", q, f"{fmt(down + up)} h", [f"{fmt(F(2 * d, b))} h", f"{fmt(down + up + 1)} h", f"{fmt(up)} h", f"{fmt(down + up - 1)} h"],
              f"Downstream speed = {b + s}, upstream = {b - s}. Time = {d}/{b + s} + {d}/{b - s} = {fmt(down)} + {fmt(up)} = {fmt(down + up)} h. Using still-water speed alone ignores the current.",
              ["boat-stream"], True, "upstream and downstream round trip")
    for _ in range(3):  # catch-up
        while True:
            a, b, head = r.randint(10, 30), r.randint(35, 70), r.randint(2, 5)
            if b <= a:
                continue
            tm = F(a * head, b - a)
            if tm.denominator == 1 or tm.denominator == 2:
                break
        q = (f"A cyclist rides at {a} km/h. A motorcycle leaves the same point {head} hours later at {b} km/h along the same route. "
             f"After how many hours of its own ride does the motorcycle overtake the cyclist?")
        t.add("medium", q, f"{fmt(tm)} h", [f"{fmt(tm + head)} h", f"{fmt(F(a * head, b + a))} h", f"{fmt(tm + 1)} h", f"{fmt(F(b * head, b - a))} h"],
              f"Head start = {a} x {head} = {a * head} km. Closing speed = {b} - {a} = {b - a} km/h. Time = {a * head}/{b - a} = {fmt(tm)} h of the motorcycle's own ride.",
              ["catch-up", "relative-speed"], False)
    for _ in range(3):  # late/early
        while True:
            v1, v2 = r.choice([(3, 4), (4, 5), (5, 6), (4, 6), (6, 8), (3, 5)])
            dist = r.randint(2, 30)
            gap = F((dist * (v2 - v1)) * 60, v1 * v2)
            if gap.denominator == 1 and gap >= 10:
                break
        late = r.randint(2, int(gap) - 2)
        early = int(gap) - late
        q = (f"A student walking at {v1} km/h reaches school {late} minutes late; walking at {v2} km/h she arrives {early} minutes early. "
             f"How far is the school (in km)?")
        t.add("hard", q, f"{fmt(dist)} km", [f"{fmt(dist + 1)} km", f"{fmt(dist - 1)} km", f"{fmt(F(dist * 3, 2))} km", f"{fmt(dist + 2)} km"],
              f"Time gap = {late} + {early} = {late + early} min = {late + early}/60 h. d/{v1} - d/{v2} = {late + early}/60 gives d = {dist} km.",
              ["late-early"], False)


# ----------------------------------------------------------------- work
def gen_work(t: Topic) -> None:
    r = t.rng
    for _ in range(3):  # together
        x, y = r.choice([(10, 15), (12, 24), (20, 30), (15, 30), (18, 36), (12, 18), (14, 21), (9, 18)])
        both = F(x * y, x + y)
        what = r.choice(["paint a hall", "stitch a batch of uniforms", "lay a pavement", "type a report"])
        q = f"Ravi can {what} in {x} days and Sana can do it in {y} days. Working together, how many days will they need?"
        t.add("easy", q, f"{fmt(both)} days", [f"{fmt(F(x + y, 2))} days", f"{fmt(both + 1)} days", f"{fmt(abs(y - x))} days", f"{fmt(both - 1)} days"],
              f"Daily rates add: 1/{x} + 1/{y} = {F(x + y, x * y)} per day, so together they need {x} x {y}/{x + y} = {fmt(both)} days.",
              ["together"], True, "two workers together")
    for _ in range(3):  # find other worker
        while True:
            x, y = r.randint(4, 12), r.randint(10, 40)
            if y > x and F(x * y, y - x).denominator == 1:
                break
        other = F(x * y, y - x)
        q = (f"A and B together finish a job in {x} days. A alone can finish it in {y} days. How long would B take alone?")
        t.add("medium", q, f"{fmt(other)} days", [f"{fmt(y - x)} days", f"{fmt(other + 2)} days", f"{fmt(F(x * y, x + y))} days", f"{fmt(other - 2)} days"],
              f"1/B = 1/{x} - 1/{y} = {F(y - x, x * y)}, so B = {x * y}/{y - x} = {fmt(other)} days. Subtracting the days ({y - x}) is not valid; rates subtract, not days.",
              ["find-partner"], True, "combined time given, one alone given")
    for _ in range(3):  # A leaves
        while True:
            x, y, d = r.choice([12, 15, 18, 20, 24, 30]), r.choice([10, 12, 15, 20, 30, 40]), r.randint(2, 6)
            rest = y * (1 - F(d, x)) - d
            if x != y and rest > 0 and rest.denominator == 1:
                break
        q = (f"A can complete a task in {x} days and B in {y} days. They start together, but A quits after {d} days. "
             f"In how many more days does B finish the remaining work?")
        t.add("hard", q, f"{fmt(rest)} days", [f"{fmt(rest + 2)} days", f"{fmt(y - d)} days", f"{fmt(rest - 1)} days", f"{fmt(F(x * y, x + y))} days"],
              f"Work done together in {d} days = {d} x ({fmt(F(x + y, x * y))}) = {fmt(F(d * (x + y), x * y))}. Remaining = {fmt(1 - F(d * (x + y), x * y))}; "
              f"B's rate is 1/{y}, so B needs {fmt(rest)} days.",
              ["partial-work"], True, "one worker leaves midway")
    for _ in range(3):  # pipes
        while True:
            a, b = r.randint(4, 20), r.randint(8, 40)
            if b > a and F(a * b, b - a).denominator == 1:
                break
        net = F(a * b, b - a)
        q = (f"An inlet pipe fills an empty tank in {a} hours and an outlet pipe empties a full tank in {b} hours. "
             f"If both are opened together, how many hours will the tank take to fill?")
        t.add("medium", q, f"{fmt(net)} hours", [f"{fmt(F(a * b, a + b))} hours", f"{fmt(b - a)} hours", f"{fmt(net + 2)} hours", f"{fmt(F(a + b, 2))} hours"],
              f"Net rate = 1/{a} - 1/{b} = {F(b - a, a * b)} per hour, so time = {a * b}/{b - a} = {fmt(net)} hours. Adding the rates is wrong because the outlet works against the inlet.",
              ["pipes", "cistern"], True, "inlet and outlet together")
    for i in range(3):  # wages
        while True:
            x, y = r.choice([6, 8, 10, 12, 15, 20]), r.choice([10, 12, 15, 20, 30])
            if x == y:
                continue
            k = r.randint(1, 9) * 100
            wage = k * (x + y)
            break
        q = [f"Two workers, one taking {x} days and the other {y} days to complete a job alone, finish it together and are paid Rs {wage}. How much does the faster worker get?",
             f"A contractor pays Rs {wage} to two masons who together complete a wall; working alone they would need {x} days and {y} days. What is the share of the quicker mason?",
             f"Together, two painters finish a house and receive Rs {wage}. Alone one needs {x} days, the other {y} days. How much of the money goes to the faster painter?"][i]
        faster_days = min(x, y)
        faster_share = F(wage * max(x, y), x + y)
        t.add("medium", q, inr(faster_share), [inr(F(wage, 2)), inr(F(wage * faster_days, x + y)), inr(faster_share + k), inr(faster_share - k)],
              f"Wages follow work done, i.e. rates 1/{x} : 1/{y} = {y}:{x}. The faster worker's share is {max(x, y)}/{x + y} of {wage} = {fmt(faster_share)}. Equal split ignores the speed difference.",
              ["wages"], False)
    for i in range(3):  # men added
        while True:
            m, days, passed, extra = r.choice([10, 12, 15, 20, 24, 30]), r.choice([20, 24, 30, 36, 40]), r.randint(4, 10), r.choice([2, 3, 4, 5, 6, 10])
            rem = F(m * (days - passed), m + extra)
            if rem.denominator == 1 and passed < days:
                break
        q = [f"{m} men can finish a road in {days} days. After {passed} days, {extra} more men join. How many days in all are taken to finish the road?",
             f"A gang of {m} labourers is hired to dig a canal in {days} days. {passed} days in, {extra} extra labourers arrive. In how many days in total is the canal finished?",
             f"{m} workers would take {days} days to plaster a building. After {passed} days {extra} more workers are added. What is the total time to complete the plastering?"][i]
        t.add("hard", q, f"{fmt(passed + rem)} days", [f"{fmt(days)} days", f"{fmt(rem)} days", f"{fmt(passed + rem + 1)} days", f"{fmt(days - passed)} days"],
              f"Total work = {m} x {days} = {m * days} man-days; done = {m} x {passed} = {m * passed}; left = {m * (days - passed)}. "
              f"With {m + extra} men that takes {fmt(rem)} days, so the total is {passed} + {fmt(rem)} = {fmt(passed + rem)}. Quoting only the remaining days misses the first {passed}.",
              ["man-days"], True, "workers added midway")


# ------------------------------------------------------------ averages and ages
def gen_avg_age(t: Topic) -> None:
    r = t.rng
    for _ in range(3):  # replacement
        n, avg, diff = r.randint(5, 12), r.randint(30, 60), r.randint(1, 4)
        out = avg + r.randint(10, 25)
        inn = out + n * diff
        q = (f"The mean weight of {n} boxes is {avg} kg. When a box of {out} kg is swapped for a new one, the mean rises by {diff} kg. "
             f"What is the weight of the new box?")
        t.add("medium", q, f"{inn} kg", [f"{out + diff} kg", f"{inn + n} kg", f"{avg + diff} kg", f"{inn - n} kg"],
              f"The total rises by {n} x {diff} = {n * diff}. New box = {out} + {n * diff} = {inn} kg. Adding just {diff} forgets that the change is shared over {n} boxes.",
              ["replacement"], True, "average after replacing one item")
    for i in range(3):  # teacher
        n, avg, d = r.randint(15, 40), r.randint(11, 15), r.randint(1, 2)
        teacher = avg + (n + 1) * d
        q = [f"The average age of {n} students in a class is {avg} years. If the teacher's age is included, the average becomes {avg + d} years. How old is the teacher?",
             f"A team of {n} juniors has a mean age of {avg} years. Adding their coach raises the mean to {avg + d} years. What is the coach's age?",
             f"Among {n} children the mean age is {avg} years; with the warden counted as well it is {avg + d} years. Find the warden's age."][i]
        t.add("medium", q, f"{teacher} years", [f"{avg + d + n} years", f"{teacher + n} years", f"{teacher - d} years", f"{avg + n * d} years"],
              f"New total = {n + 1} x {avg + d} = {(n + 1) * (avg + d)}; old total = {n} x {avg} = {n * avg}. Teacher = {(n + 1) * (avg + d) - n * avg} years.",
              ["include-member"], True, "average age with teacher or captain")
    for _ in range(3):  # weighted
        while True:
            n1, n2, a1, a2 = r.randint(10, 40), r.randint(10, 40), r.randint(40, 80), r.randint(40, 80)
            if n1 != n2 and a1 != a2 and F(n1 * a1 + n2 * a2, n1 + n2).denominator in (1, 2, 4, 5):
                break
        comb = F(n1 * a1 + n2 * a2, n1 + n2)
        q = (f"In a test, {n1} students of section P average {a1} marks and {n2} students of section Q average {a2} marks. "
             f"What is the average for the {n1 + n2} students together?")
        t.add("easy", q, fmt(comb), [fmt(F(a1 + a2, 2)), fmt(comb + 1), fmt(comb - 1), fmt(F(n1 * a1 + n2 * a2, n1 + n2 + 1))],
              f"Total marks = {n1} x {a1} + {n2} x {a2} = {n1 * a1 + n2 * a2}. Divide by {n1 + n2} students: {fmt(comb)}. The simple mean {fmt(F(a1 + a2, 2))} ignores the group sizes.",
              ["weighted-average"], True, "combined average of two groups")
    for _ in range(3):  # batsman
        n, d = r.randint(8, 18), r.randint(2, 4)
        score = r.randint(80, 150)
        new_avg = score - n * d
        q = (f"A batter has played {n} innings. In the next innings he scores {score} runs, which lifts his average by {d}. "
             f"What is his average after that innings?")
        t.add("medium", q, fmt(new_avg), [fmt(new_avg - d), fmt(score - (n + 1) * d + 1), fmt(new_avg + d), fmt(score - d)],
              f"The new score equals old average + {n + 1} x {d}, so old average = {score} - {(n + 1) * d} = {score - (n + 1) * d}, and the new average = {fmt(score - (n + 1) * d)} + {d} = {fmt(new_avg)}.",
              ["batting-average"], True, "batting average after one innings")
    for _ in range(3):  # ages with past
        while True:
            dau, ago, k = r.randint(14, 30), r.randint(3, 8), r.choice([2, 3, 4])
            if dau <= ago:
                continue
            mom = k * (dau - ago) + ago
            if mom - dau >= 18:
                break
        q = (f"A mother is {mom - dau} years older than her daughter. {ago} years ago the mother was {k} times as old as the daughter. "
             f"How old is the daughter now?")
        t.add("hard", q, f"{dau} years", [f"{dau - ago} years", f"{dau + ago} years", f"{mom} years", f"{dau + 2} years"],
              f"Let the daughter be d now. Mother = d + {mom - dau}. {ago} years ago: d + {mom - dau - ago} = {k}(d - {ago}), so {k - 1}d = {mom - dau - ago + k * ago}, d = {dau}. "
              f"The mother is {mom}, so {dau - ago} would be the daughter's age then, not now.",
              ["ages"], True, "ages in the past")
    for _ in range(3):  # sum of ages ratio later
        while True:
            a, b, t_yrs = r.randint(10, 30), r.randint(8, 25), r.choice([5, 6, 8, 10])
            g = gcd(a + t_yrs, b + t_yrs)
            ra, rb = (a + t_yrs) // g, (b + t_yrs) // g
            if a != b and ra + rb <= 15 and abs(ra - rb) > 0:
                break
        q = (f"The present ages of Ria and Sam add to {a + b} years. In {t_yrs} years their ages will be in the ratio {ra}:{rb}. "
             f"Which of these is Ria's present age?")
        t.add("hard", q, f"{a} years", [f"{b} years", f"{a + t_yrs} years", f"{a - 2} years", f"{a + 3} years"],
              f"In {t_yrs} years the sum is {a + b + 2 * t_yrs}, split {ra}:{rb} gives {fmt(F((a + b + 2 * t_yrs) * ra, ra + rb))} for Ria, so she is "
              f"{fmt(F((a + b + 2 * t_yrs) * ra, ra + rb))} - {t_yrs} = {a} now. Dividing the present sum by the ratio mixes two different times.",
              ["ages", "ratio"], False)


GENERATORS = {"q_percent": gen_percent, "q_ratio": gen_ratio, "q_profit": gen_profit,
              "q_tsd": gen_tsd, "q_work": gen_work, "q_avg_age": gen_avg_age}


def main() -> None:
    for topic_id, fn in GENERATORS.items():
        t = Topic(topic_id)
        fn(t)
        path = OUT_DIR / f"{topic_id}.gen.json"
        path.write_text(json.dumps(t.items, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
        print(f"{topic_id}: {len(t.items)} items -> {path.name}")


if __name__ == "__main__":
    main()
