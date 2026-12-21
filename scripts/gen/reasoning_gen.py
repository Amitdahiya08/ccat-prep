"""Deterministic generator for reasoning topics (series, analogy, classify, coding, direction, ranking)."""
from __future__ import annotations

import json
import math
import random
from pathlib import Path

OUT_DIR = Path(__file__).resolve().parents[2] / "content" / "questions"
LETTERS = "ABCDEFGHIJKLMNOPQRSTUVWXYZ"
NAMES = ["Arun", "Bhavna", "Chetan", "Divya", "Esha", "Farhan", "Gauri", "Harish", "Isha", "Jatin",
         "Kavya", "Lokesh", "Meera", "Nitin", "Omkar", "Pooja", "Rohan", "Sneha", "Tarun", "Uma"]
POS_CYCLE = [1, 3, 0, 2]
COMPASS = ["North", "East", "South", "West"]


def ordinal(n: int) -> str:
    suffix = "th" if 10 <= n % 100 <= 20 else {1: "st", 2: "nd", 3: "rd"}.get(n % 10, "th")
    return f"{n}{suffix}"


def pos(ch: str) -> int:
    return ord(ch) - 64


def ch(n: int) -> str:
    return LETTERS[(n - 1) % 26]


def shift(word: str, k: int) -> str:
    return "".join(ch(pos(c) + k) for c in word)


def place(correct, wrongs, idx):
    """Put the correct option at a rotating position so answers spread evenly."""
    target = POS_CYCLE[idx % 4]
    wrongs = list(wrongs)
    assert len(wrongs) == 3 and correct not in wrongs and len(set(wrongs)) == 3, (correct, wrongs)
    opts = wrongs[:target] + [correct] + wrongs[target:]
    return opts, target


def numeric_wrongs(correct: int, extras, rng) -> list:
    pool = []
    for e in list(extras) + [correct + 1, correct - 1, correct + 2, correct - 2, correct + 10, correct - 10]:
        if e != correct and e not in pool and e > 0:
            pool.append(e)
    head = pool[: len(extras)]
    tail = pool[len(extras):]
    rng.shuffle(tail)
    return (head + tail)[:3]


class Builder:
    def __init__(self, topic: str):
        self.topic = topic
        self.items: list[dict] = []

    def add(self, question, correct, wrongs, explanation, difficulty, high_yield, tags, source_pattern=None):
        idx = len(self.items)
        options, answer = place(correct, wrongs, idx)
        item = {
            "id": f"A-{self.topic}-{500 + idx:03d}",
            "section": "A",
            "topic": self.topic,
            "difficulty": difficulty,
            "question": question,
            "options": [str(o) for o in options],
            "answer": answer,
            "explanation": explanation,
            "high_yield": high_yield,
            "tags": tags,
        }
        if source_pattern:
            item["source_pattern"] = source_pattern
        self.items.append(item)

    def write(self):
        path = OUT_DIR / f"{self.topic}.gen.json"
        path.write_text(json.dumps(self.items, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")


# ---------------------------------------------------------------- series
def gen_series(rng):
    b = Builder("r_series")
    for _ in range(3):  # constant-step letter series
        step = rng.choice([2, 3, 4, 5])
        start = rng.randint(1, 26 - 5 * step)
        terms = [start + step * i for i in range(5)]
        ans = ch(terms[4])
        shown = ", ".join(ch(t) for t in terms[:4])
        wrongs = [ch(terms[4] + 1), ch(terms[4] - 1), ch(terms[3] + step + 2)]
        b.add(f"Find the next term: {shown}, ?", ans, wrongs,
              f"Alphabet positions are {', '.join(str(t) for t in terms[:4])}; each term adds {step}. Next position {terms[3]}+{step}={terms[4]}, which is {ans}.",
              "easy", True, ["letter-series", "constant-step"], "letter series with constant step")
    for _ in range(2):  # increasing-step letter series
        s0 = rng.choice([1, 2])
        start = rng.randint(1, 6)
        gaps = [s0, s0 + 1, s0 + 2, s0 + 3]
        terms = [start]
        for g in gaps:
            terms.append(terms[-1] + g)
        nxt = terms[4]
        shown = ", ".join(ch(t) for t in terms[:4])
        wrongs = [ch(nxt + 1), ch(nxt - 1), ch(nxt + 2)]
        b.add(f"Find the next term: {shown}, ?", ch(nxt), wrongs,
              f"Positions {', '.join(str(t) for t in terms[:4])} differ by {gaps[0]}, {gaps[1]}, {gaps[2]}, so the next gap is {gaps[3]}: {terms[3]}+{gaps[3]}={nxt}, letter {ch(nxt)}.",
              "medium", True, ["letter-series", "increasing-step"], "letter series with growing gaps")
    for _ in range(2):  # pair series
        a = rng.randint(1, 8)
        gap = rng.choice([1, 2])
        step = rng.choice([3, 4])
        pairs = [(a + step * i, a + gap + step * i) for i in range(5)]
        shown = ", ".join(ch(x) + ch(y) for x, y in pairs[:4])
        ans = ch(pairs[4][0]) + ch(pairs[4][1])
        wrongs = [ch(pairs[4][0]) + ch(pairs[4][1] + 1), ch(pairs[4][0] + 1) + ch(pairs[4][1]), ch(pairs[3][0] + 2) + ch(pairs[3][1] + 2)]
        b.add(f"Find the next group: {shown}, ?", ans, wrongs,
              f"Both letters of every group move forward by {step}. Last group {ch(pairs[3][0])}{ch(pairs[3][1])} becomes {ans}.",
              "medium", False, ["pair-series"])
    for _ in range(3):  # second-difference number series
        start = rng.randint(2, 9)
        d1 = rng.randint(1, 4)
        inc = rng.choice([1, 2, 3])
        terms = [start]
        d = d1
        for _ in range(5):
            terms.append(terms[-1] + d)
            d += inc
        shown = ", ".join(str(t) for t in terms[:5])
        ans = terms[5]
        gap = [terms[i + 1] - terms[i] for i in range(5)]
        wrongs = numeric_wrongs(ans, [terms[4] + gap[3], terms[4] + gap[4] + inc], rng)
        b.add(f"What comes next in the series? {shown}, ?", ans, wrongs,
              f"Gaps are {', '.join(str(g) for g in gap[:4])}, rising by {inc} each time, so the next gap is {gap[4]}: {terms[4]}+{gap[4]}={ans}.",
              "medium", True, ["number-series", "second-difference"], "number series with growing differences")
    for _ in range(2):  # geometric / alternate multiply-add
        if rng.random() < 0.5:
            r = rng.choice([2, 3])
            start = rng.randint(2, 5)
            terms = [start * r ** i for i in range(5)]
            ans = terms[4]
            b.add(f"Find the missing term: {', '.join(str(t) for t in terms[:4])}, ?", ans,
                  numeric_wrongs(ans, [terms[3] + r, terms[3] * (r + 1)], rng),
                  f"Each term is multiplied by {r}: {terms[3]}x{r}={ans}.", "easy", False, ["number-series", "geometric"])
        else:
            a, c = rng.choice([(2, 1), (3, 2)])
            start = rng.randint(1, 4)
            terms = [start]
            for i in range(5):
                terms.append(terms[-1] * a if i % 2 == 0 else terms[-1] + c)
            ans = terms[5]
            b.add(f"Find the next term: {', '.join(str(t) for t in terms[:5])}, ?", ans,
                  numeric_wrongs(ans, [terms[4] * a + c, terms[4] + c + 1], rng),
                  f"Operations alternate: multiply by {a}, add {c}. Last step was add {c}, so now multiply: {terms[4]}x{a}={ans}.",
                  "hard", False, ["number-series", "alternating-operations"])
    for _ in range(2):  # alphanumeric
        n0 = rng.randint(1, 5)
        l0 = rng.randint(1, 8)
        sn, sl = rng.choice([(2, 2), (3, 2), (2, 3)])
        terms = [(n0 + sn * i, l0 + sl * i) for i in range(5)]
        shown = ", ".join(f"{n}{ch(l)}" for n, l in terms[:4])
        n, l = terms[4]
        b.add(f"Find the next term: {shown}, ?", f"{n}{ch(l)}",
              [f"{n}{ch(l + 1)}", f"{n + 1}{ch(l)}", f"{n - 1}{ch(l - 1)}"],
              f"Numbers go up by {sn} and letters move forward by {sl} together. After {terms[3][0]}{ch(terms[3][1])} comes {n}{ch(l)}.",
              "easy", True, ["alphanumeric-series"], "alphanumeric series")
    return b


# ---------------------------------------------------------------- analogy
def gen_analogy(rng):
    b = Builder("r_analogy")
    funcs = [
        ("square", lambda n: n * n, "the square of the number"),
        ("cube", lambda n: n ** 3, "the cube of the number"),
        ("n(n+1)", lambda n: n * (n + 1), "the number multiplied by the next number"),
        ("double plus one", lambda n: 2 * n + 1, "twice the number plus 1"),
        ("square minus one", lambda n: n * n - 1, "the square of the number minus 1"),
        ("triple minus two", lambda n: 3 * n - 2, "three times the number minus 2"),
    ]
    used = []
    for name, f, text in funcs:
        a, c = rng.sample(range(3, 10), 2)
        used.append((a, c))
        ans = f(c)
        others = [g(c) for nm, g, _ in funcs if nm != name]
        wrongs = []
        for o in others:
            if o != ans and o not in wrongs:
                wrongs.append(o)
        wrongs = wrongs[:3]
        b.add(f"{a} : {f(a)} :: {c} : ?", ans, wrongs,
              f"The second number is {text}: for {a} it is {f(a)}. For {c} it is {ans}.",
              "medium" if name in ("square", "cube", "double plus one") else "hard", name in ("square", "cube"), ["number-analogy", name], "number analogy")
    return b


# ---------------------------------------------------------------- classify
def _is_prime(n):
    return n > 1 and all(n % i for i in range(2, int(n ** 0.5) + 1))


def _is_square(n):
    return int(math.isqrt(n)) ** 2 == n


def _is_cube(n):
    r = round(n ** (1 / 3))
    return any((r + d) ** 3 == n for d in (-1, 0, 1))


def _is_pal(n):
    return str(n) == str(n)[::-1] and n > 9


TRI = {k * (k + 1) // 2 for k in range(1, 40)}
PREDS = {
    "prime": _is_prime, "perfect square": _is_square, "perfect cube": _is_cube,
    "multiple of 7": lambda n: n % 7 == 0, "multiple of 9": lambda n: n % 9 == 0,
    "palindrome": _is_pal, "triangular number": lambda n: n in TRI,
    "even": lambda n: n % 2 == 0, "odd": lambda n: n % 2 == 1, "multiple of 3": lambda n: n % 3 == 0,
    "multiple of 5": lambda n: n % 5 == 0, "multiple of 4": lambda n: n % 4 == 0, "multiple of 11": lambda n: n % 11 == 0,
}


def _splits(nums):
    return [name for name, p in PREDS.items() if sum(1 for n in nums if p(n)) in (1, 3)]


def gen_classify(rng):
    b = Builder("r_classify")
    plan = ["prime", "perfect square", "perfect cube", "multiple of 7", "multiple of 9", "palindrome", "triangular number", "multiple of 11"]
    for target in plan:
        p = PREDS[target]
        while True:
            pool = [n for n in range(11, 400) if p(n)]
            good = rng.sample(pool, 3)
            bad = rng.randint(11, 400)
            nums = good + [bad]
            if p(bad) or len(set(nums)) < 4:
                continue
            # intended property must be the only 3-vs-1 split among all predicates
            if _splits(nums) != [target]:
                continue
            rng.shuffle(nums)
            break
        odd = bad
        opts_correct = str(odd)
        wrongs = [str(n) for n in nums if n != odd]
        b.add(f"Pick the odd one out: {', '.join(str(n) for n in nums)}", opts_correct, wrongs,
              f"Three of the numbers share the property '{target}'; {odd} does not, so it is the odd one out.",
              "medium", target in ("prime", "perfect square", "perfect cube"), ["number-odd-one-out", target], "numeric odd one out")
    return b


# ---------------------------------------------------------------- coding
def gen_coding(rng):
    b = Builder("r_coding")
    words = ["TABLE", "CHAIR", "PLANT", "MOUSE", "GRAPE", "STONE", "BRICK", "CLOUD", "RIVER", "HOUSE", "TRAIN", "SPOON", "FLAME", "NORTH", "PIZZA", "QUILT"]
    rng.shuffle(words)
    wi = iter(words)

    def nxt():
        return next(wi)

    for k in (2, 3, 1):  # forward shift code
        w = nxt()
        ans = shift(w, k)
        b.add(f"In a certain code every letter is replaced by the letter {k} place{'s' if k > 1 else ''} after it in the alphabet. How is {w} written in that code?",
              ans, [shift(w, k + 1), shift(w, -k), shift(w, k - 1) if k > 1 else shift(w, k + 2)],
              f"Move each letter {k} forward: " + ", ".join(f"{c}->{ch(pos(c) + k)}" for c in w) + f". Result {ans}.",
              "easy", True, ["letter-shift"], "letter shift code")
    for _ in range(2):  # decode backwards
        w = nxt()
        k = rng.choice([2, 3])
        coded = shift(w, k)
        b.add(f"In a code language, FLOWER is written as {shift('FLOWER', k)}. How is {w} written in the same code?",
              coded, [shift(w, k + 1), shift(w, -k), shift(w, k - 1)],
              f"F->{shift('F', k)} shows a shift of +{k}. Applying it to {w} gives {coded}.",
              "easy", True, ["letter-shift", "derive-rule"], "letter shift code")
    for _ in range(2):  # opposite letters
        w = nxt()
        ans = "".join(ch(27 - pos(c)) for c in w)
        phrase = ["In a code, each letter is replaced by its opposite letter (A<->Z, B<->Y, and so on). How is {w} written?",
                  "A secret code writes every letter as its mirror partner in the alphabet, so A becomes Z and M becomes N. Find the code for {w}."][_]
        b.add(phrase.format(w=w),
              ans, [shift(w, 1), "".join(ch(26 - pos(c)) for c in w), "".join(ch(28 - pos(c)) for c in w)],
              "Opposite of a letter at position p is at 27-p: " + ", ".join(f"{c}({pos(c)})->{ch(27 - pos(c))}" for c in w) + f". Result {ans}.",
              "medium", True, ["opposite-letter"], "opposite letter code")
    for _ in range(2):  # alphabet position sum
        w = nxt()
        total = sum(pos(c) for c in w)
        b.add(f"If A=1, B=2, C=3, and so on, what is the sum of the letter values of {w}?",
              total, numeric_wrongs(total, [total + 1, total - 1], rng),
              " + ".join(f"{c}({pos(c)})" for c in w) + f" = {total}.",
              "easy", True, ["position-sum"], "letter value code")
    for _ in range(2):  # number code
        w = nxt()
        ans = "-".join(str(pos(c)) for c in w[:4])
        w4 = w[:4]
        wrongs = ["-".join(str(pos(c) + 1) for c in w4), "-".join(str(pos(c)) for c in reversed(w4)), "-".join(str(pos(c) - 1) for c in w4)]
        b.add(f"If each letter is written as its position in the alphabet, how is {w4} written?",
              ans, wrongs, f"Positions: " + ", ".join(f"{c}={pos(c)}" for c in w4) + f". Joined: {ans}.",
              "easy", False, ["number-code"])
    for _ in range(2):  # reverse then shift
        w = nxt()
        k = rng.choice([1, 2])
        ans = shift(w[::-1], k)
        b.add(f"A code reverses the letters of a word and then moves each letter {k} step{'s' if k > 1 else ''} forward. How is {w} coded?",
              ans, [shift(w, k), w[::-1], shift(w[::-1], -k)],
              f"Reverse {w} to get {w[::-1]}, then shift +{k}: {ans}.",
              "hard", False, ["reverse-shift"])
    for _ in range(2):  # alternating shift
        w = nxt()
        ans = "".join(ch(pos(c) + (1 if i % 2 == 0 else -1)) for i, c in enumerate(w))
        wrongs = ["".join(ch(pos(c) + (-1 if i % 2 == 0 else 1)) for i, c in enumerate(w)), shift(w, 1), shift(w, -1)]
        phrase = ["A code moves letters at odd positions (1st, 3rd, 5th...) one step forward and letters at even positions one step back. How is {w} coded?",
                  "Letters in a word are changed as follows: 1st, 3rd and 5th letters go one place ahead; 2nd and 4th go one place behind. What does {w} become?"][_]
        b.add(phrase.format(w=w),
              ans, wrongs,
              "Odd places +1, even places -1: " + ", ".join(f"{c}->{ch(pos(c) + (1 if i % 2 == 0 else -1))}" for i, c in enumerate(w)) + f". Result {ans}.",
              "hard", False, ["alternating-shift"])
    return b


# ---------------------------------------------------------------- direction
DX = {"North": (0, 1), "East": (1, 0), "South": (0, -1), "West": (-1, 0)}
TRIPLES = [(3, 4), (5, 12), (6, 8), (8, 15), (9, 12), (12, 16), (15, 20), (7, 24), (20, 21)]
EIGHT = {(0, 1): "North", (1, 1): "North-East", (1, 0): "East", (1, -1): "South-East",
         (0, -1): "South", (-1, -1): "South-West", (-1, 0): "West", (-1, 1): "North-West"}


def turn(facing: str, how: str) -> str:
    i = COMPASS.index(facing)
    return COMPASS[(i + {"right": 1, "left": -1, "back": 2}[how]) % 4]


def gen_direction(rng):
    b = Builder("r_direction")
    triples = rng.sample(TRIPLES, 5)
    for i in range(5):  # distance after perpendicular legs
        a, c = triples[i]
        if rng.random() < 0.5:
            a, c = c, a
        face = COMPASS[(i + 1) % 4]
        t1 = rng.choice(["left", "right"])
        face2 = turn(face, t1)
        name = rng.choice(NAMES)
        x = y = 0
        x += DX[face][0] * a
        y += DX[face][1] * a
        x += DX[face2][0] * c
        y += DX[face2][1] * c
        dist = math.hypot(x, y)
        assert dist == int(dist)
        d = int(dist)
        b.add(f"{name} walks {a} km towards the {face.lower()}, turns {t1} and walks {c} km. How far is {name} from the starting point?",
              f"{d} km", [f"{a + c} km", f"{abs(a - c)} km", f"{d + 2} km"],
              f"The two legs are at right angles, so distance = sqrt({a}^2 + {c}^2) = sqrt({a * a + c * c}) = {d} km.",
              "easy", True, ["distance", "pythagoras"], "walk and turn, find distance")
    for i in range(5):  # final facing
        face = COMPASS[(i * 3) % 4]
        while True:
            cur = face
            steps = []
            for _ in range(rng.choice([3, 4])):
                how = rng.choice(["left", "right", "back"])
                steps.append(how)
                cur = turn(cur, how)
            if cur != face and steps.count("back") <= 1:
                break
        text = ", then ".join("turns right" if s == "right" else "turns left" if s == "left" else "makes an about-turn" for s in steps)
        name = rng.choice(NAMES)
        wrongs = [d for d in COMPASS if d != cur]
        b.add(f"{name} is facing {face.lower()}. {name} {text}. Which direction is {name} facing now?",
              cur, wrongs,
              f"Start {face}; " + " -> ".join(f"{s}" for s in steps) + f" -> {cur}. Track it one turn at a time (right = clockwise, left = anticlockwise).",
              "medium", True, ["facing", "turns"], "final facing direction")
    for _ in range(4):  # one-axis displacement with a retraced side leg
        a = rng.randint(8, 15)
        c = rng.randint(3, 12)
        extra = rng.choice([x for x in range(3, 20) if x != a])
        face = rng.choice(COMPASS)
        f2 = turn(face, rng.choice(["left", "right"]))
        name = rng.choice(NAMES)
        legs = [(face, a), (f2, c), (turn(f2, "back"), c), (turn(face, "back"), extra)]
        x = sum(DX[d][0] * m for d, m in legs)
        y = sum(DX[d][1] * m for d, m in legs)
        final = EIGHT[((x > 0) - (x < 0), (y > 0) - (y < 0))]
        dist = abs(x) + abs(y)
        wrongs = [d for d in COMPASS if d != final]
        text = ", then ".join(f"{m} m {d.lower()}" for d, m in legs)
        b.add(f"{name} goes {text}. How far, and in which direction, is {name} from the start?",
              f"{dist} m {final.lower()}", [f"{dist} m {w.lower()}" for w in wrongs],
              f"The {f2.lower()} and {turn(f2, 'back').lower()} legs cancel. Along the {face.lower()}-{turn(face, 'back').lower()} line: {a} {face.lower()} and {extra} {turn(face, 'back').lower()} leave {dist} m {final.lower()}.",
              "medium", False, ["displacement"])
    return b


# ---------------------------------------------------------------- ranking
def gen_ranking(rng):
    b = Builder("r_ranking")
    for _ in range(3):  # total from top and bottom ranks
        p = rng.randint(5, 20)
        q = rng.randint(5, 20)
        n = p + q - 1
        name = rng.choice(NAMES)
        b.add(f"{name} ranks {ordinal(p)} from the top and {ordinal(q)} from the bottom in a class. How many students are in the class?",
              n, numeric_wrongs(n, [p + q, p + q + 1, abs(p - q)], rng),
              f"Total = top rank + bottom rank - 1 = {p} + {q} - 1 = {n}.",
              "easy", True, ["total-from-ranks"], "total students from two ranks")
    for _ in range(2):  # rank from other end
        n = rng.randint(30, 60)
        p = rng.randint(8, 25)
        ans = n - p + 1
        name = rng.choice(NAMES)
        b.add(f"In a row of {n} students, {name} is {ordinal(p)} from the left end. What is {name}'s position from the right end?",
              ans, numeric_wrongs(ans, [n - p, n - p + 2, n + p], rng),
              f"Position from right = total - position from left + 1 = {n} - {p} + 1 = {ans}.",
              "easy", True, ["other-end-rank"], "position from the other end")
    for _ in range(3):  # swap positions
        a = rng.randint(8, 18)
        b_right = rng.randint(8, 18)
        c = rng.randint(a + 3, a + 10)
        n = c + b_right - 1
        n1, n2 = rng.sample(NAMES, 2)
        b.add(f"In a line, {n1} is {ordinal(a)} from the left and {n2} is {ordinal(b_right)} from the right. If they swap places, {n1} becomes {ordinal(c)} from the left. How many people are in the line?",
              n, numeric_wrongs(n, [c + b_right, a + b_right - 1, c + b_right + 1], rng),
              f"{n1} now stands where {n2} stood, so {n2}'s old place is {ordinal(c)} from the left and {ordinal(b_right)} from the right. Total = {c} + {b_right} - 1 = {n}.",
              "hard", True, ["swap-positions"], "swap places, find total")
    for _ in range(2):  # people between
        n = rng.randint(35, 60)
        p = rng.randint(5, 15)
        q = rng.randint(8, 20)
        top_q = n - q + 1
        between = top_q - p - 1
        n1, n2 = rng.sample(NAMES, 2)
        b.add(f"In a class of {n}, {n1} ranks {ordinal(p)} from the top and {n2} ranks {ordinal(q)} from the bottom. How many students rank between them?",
              between, numeric_wrongs(between, [between + 1, between - 1, top_q - p], rng),
              f"{n2}'s rank from the top = {n} - {q} + 1 = {top_q}. Students between = {top_q} - {p} - 1 = {between}.",
              "medium", True, ["between-ranks"], "students between two ranks")
    for _ in range(4):  # ordering by height
        people = rng.sample(NAMES, 4)
        order = people[:]  # tallest first
        rng.shuffle(order)
        stmts = [f"{order[i]} is taller than {order[i + 1]}" for i in range(3)]
        rng.shuffle(stmts)
        kind = rng.choice(["tallest", "shortest"])
        ans = order[0] if kind == "tallest" else order[3]
        wrongs = [p for p in order if p != ans]
        b.add(f"{'. '.join(stmts)}. Who is the {kind}?", ans, wrongs,
              "Chain the statements: " + " > ".join(order) + f". The {kind} is {ans}.",
              "medium", False, ["order-by-comparison"])
    return b


def main():
    rng = random.Random(20261221)
    for fn in (gen_series, gen_analogy, gen_classify, gen_coding, gen_direction, gen_ranking):
        fn(rng).write()


if __name__ == "__main__":
    main()
