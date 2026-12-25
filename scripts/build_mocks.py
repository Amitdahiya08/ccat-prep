#!/usr/bin/env python3
"""Build the 20 mock tests (50 Section A + 50 Section B each) from the question bank.

Each mock follows `mock_blueprint` in content/taxonomy.yaml: a fixed number of questions per subject bucket, laid out
subject by subject as in the real paper. Inside a bucket, topics are drawn in proportion to their share of the bank, each mock has one reading passage,
question sets (one passage or one arrangement, shared `set_id`) stay whole and adjacent, and a controlled number of
questions from earlier mocks come back as flagged repeats.

Mock file shape (read by ccatprep/seed.py and scripts/validate_content.py --check-mocks):
  sections: {A: [qid, ...], B: [qid, ...]}  plain id lists, in exam order
  repeats:  {qid: first_mock_id}            questions that already appeared in an earlier mock
  repeat_count, repeat_pct, stats{...}
"""
from __future__ import annotations

import argparse
import json
import random
import re
import sys
from collections import Counter, defaultdict
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parent.parent
CONTENT = ROOT / "content"
MOCKS = CONTENT / "mocks"
MOCK_COUNT = 20
SECTION_SIZE = 50
MIN_UNIQUE = 1400
DIFFICULTIES = ("easy", "medium", "hard")
ONE_SET_PER_MOCK = "eng_rc"  # every real paper has exactly one reading passage
FIXED_SHARE = {"eng_vocab": 6.5}  # real papers carry 3-4 synonyms and 3-4 antonyms


def mock_id(n: int) -> str:
    return f"mock_{n:02d}"


def vocab_words(q: dict) -> frozenset[str]:
    """Stem and key of a vocabulary item, so that one mock never asks (or gives away) the same word twice."""
    return frozenset(w.lower() for w in re.findall(r"\b[A-Z]{3,}\b", q["question"]) if w != "NOT") | {q["options"][q["answer"]].lower()}


def load_pool() -> tuple[dict[str, dict], dict]:
    taxonomy = yaml.safe_load((CONTENT / "taxonomy.yaml").read_text(encoding="utf-8"))
    bucket_of = {t["id"]: t["mock_bucket"] for t in taxonomy["topics"] if t.get("mock_bucket")}
    questions: dict[str, dict] = {}
    for path in sorted((CONTENT / "questions").glob("*.json")):
        for q in json.loads(path.read_text(encoding="utf-8")):
            if q.get("section") in ("A", "B") and q["topic"] in bucket_of:
                questions[q["id"]] = {
                    "id": q["id"], "section": q["section"], "topic": q["topic"], "bucket": bucket_of[q["topic"]],
                    "difficulty": q["difficulty"], "high_yield": q.get("high_yield") is True,
                    "set": f"{q['topic']}/{q['set_id']}" if q.get("set_id") else None,
                    "words": vocab_words(q) if q["topic"] == "eng_vocab" else frozenset(),
                }
    return questions, taxonomy["mock_blueprint"]


def spread(total: int, weights: dict[str, int]) -> dict[str, int]:
    """Split `total` over the keys in proportion to their weights (largest remainder)."""
    whole = sum(weights.values())
    raw = {k: total * w / whole for k, w in weights.items()}
    out = {k: int(v) for k, v in raw.items()}
    for k in sorted(raw, key=lambda k: (raw[k] - out[k], k), reverse=True)[: total - sum(out.values())]:
        out[k] += 1
    return out


class Builder:
    def __init__(self, questions: dict[str, dict], blueprint: dict, seed: int) -> None:
        self.q = questions
        self.rng = random.Random(seed)
        self.quota = {"A": blueprint["section_A"], "B": blueprint["section_B"]}
        self.repeat_range = (blueprint["repeat_pct"]["per_section_min"], blueprint["repeat_pct"]["per_section_max"])
        self.max_appearances = blueprint["max_appearances"]
        # A unit is one standalone question or one whole set; unused[bucket][topic] = list of units.
        self.unused: dict[str, dict[str, list[list[str]]]] = defaultdict(lambda: defaultdict(list))
        sets: dict[str, list[str]] = defaultdict(list)
        for qid in sorted(questions):
            q = questions[qid]
            if q["set"]:
                sets[q["set"]].append(qid)
            else:
                self.unused[q["bucket"]][q["topic"]].append([qid])
        for members in sets.values():
            q = questions[members[0]]
            self.unused[q["bucket"]][q["topic"]].append(members)
        self.appearances: Counter = Counter()
        self.first_mock: dict[str, str] = {}
        self.last_mock: dict[str, int] = {}
        self.shortfalls: list[dict] = []
        self.credit: dict[str, float] = defaultdict(float)
        self.level_credit: dict[tuple[str, str], float] = defaultdict(float)

    def left(self, bucket: str) -> int:
        return sum(len(u) for units in self.unused[bucket].values() for u in units)

    def pick_repeats(self, bucket: str, count: int, n: int) -> list[str]:
        pool = [x for x, q in self.q.items() if q["bucket"] == bucket and not q["set"] and x in self.first_mock
                and self.appearances[x] < self.max_appearances and self.last_mock[x] < n - 1]
        self.rng.shuffle(pool)
        pool.sort(key=lambda x: (self.appearances[x], not self.q[x]["high_yield"]))
        chosen: list[str] = []
        topics: Counter = Counter()
        for cap in (1, 2, 99):  # spread repeats over topics before doubling up
            for x in pool:
                if len(chosen) < count and x not in chosen and topics[self.q[x]["topic"]] < cap:
                    chosen.append(x)
                    topics[self.q[x]["topic"]] += 1
        return chosen

    def pick_fresh(self, bucket: str, count: int, taken: list[str]) -> list[list[str]]:
        """Fresh units. Each topic earns credit equal to its share of the unused pool, so thin topics also get their turn."""
        units_out: list[list[str]] = []
        need = count
        words = set().union(*(self.q[x]["words"] for x in taken)) if taken else set()

        def use(topic: str, unit: list[str]) -> None:
            nonlocal need
            self.unused[bucket][topic].remove(unit)
            units_out.append(unit)
            self.credit[topic] -= len(unit)
            need -= len(unit)
            for x in unit:
                self.level_credit[bucket, self.q[x]["difficulty"]] -= 1
                words.update(self.q[x]["words"])

        pool = self.unused[bucket]
        levels = Counter(self.q[x]["difficulty"] for units in pool.values() for u in units for x in u)
        for d in DIFFICULTIES:  # each mock takes its share of the hard questions left, so they last until mock 20
            self.level_credit[bucket, d] += count * levels[d] / max(1, sum(levels.values()))
        if pool.get(ONE_SET_PER_MOCK):
            use(ONE_SET_PER_MOCK, self.rng.choice(pool[ONE_SET_PER_MOCK]))
        others = {t: u for t, u in pool.items() if t != ONE_SET_PER_MOCK}
        fixed = {t: FIXED_SHARE[t] for t in others if t in FIXED_SHARE}
        supply = {t: sum(len(u) for u in units) for t, units in others.items() if t not in fixed}
        for t in others:
            self.credit[t] += fixed[t] if t in fixed else (need - sum(fixed.values())) * supply[t] / max(1, sum(supply.values()))
        while need > 0:
            fitting = {t: [u for u in units if len(u) <= need and not any(self.q[x]["words"] & words for x in u)] for t, units in others.items()}
            topics = [t for t, u in fitting.items() if u]
            if not topics:
                break
            topic = max(topics, key=lambda t: (self.credit[t], t))
            wanted = sorted(DIFFICULTIES, key=lambda d: (-self.level_credit[bucket, d], d))
            unit = None
            for d in wanted:
                options = [u for u in fitting[topic] if self.q[u[0]]["difficulty"] == d]
                if options:
                    unit = self.rng.choice(options)
                    break
            use(topic, unit)
        return units_out

    def build_section(self, section: str, n: int) -> tuple[list[str], list[str]]:
        mocks_left = MOCK_COUNT - n + 1
        quota = self.quota[section]
        base = 0 if n == 1 else self.rng.randint(*self.repeat_range)
        repeat_plan = spread(base, quota) if base else {b: 0 for b in quota}
        order: list[str] = []
        repeats: list[str] = []
        for bucket, size in quota.items():
            want_repeats = repeat_plan[bucket]
            if n > 1:  # a thin bucket leans more on repeats so that fresh questions last until mock 20
                fresh_budget = self.left(bucket) // mocks_left
                want_repeats = max(want_repeats, size - fresh_budget)
            rep = self.pick_repeats(bucket, min(want_repeats, size), n) if want_repeats > 0 else []
            units = self.pick_fresh(bucket, size - len(rep), rep)
            got = len(rep) + sum(len(u) for u in units)
            if got < size:  # fresh supply ran out: top up with more repeats
                extra = [x for x in self.pick_repeats(bucket, size - got + len(rep), n) if x not in rep][: size - got]
                rep += extra
                got += len(extra)
            if got < size:
                raise SystemExit(f"FAIL {mock_id(n)}: bucket {bucket} needs {size} questions, only {got} available")
            if n > 1 and len(rep) > repeat_plan[bucket]:
                self.shortfalls.append({"mock": mock_id(n), "bucket": bucket, "planned_repeats": repeat_plan[bucket], "used_repeats": len(rep)})
            blocks = units + [[x] for x in rep]
            self.rng.shuffle(blocks)
            order += [x for block in blocks for x in block]
            repeats += rep
        return order, repeats

    def build_all(self) -> list[dict]:
        mocks = []
        for n in range(1, MOCK_COUNT + 1):
            sections, repeats = {}, {}
            for s in ("A", "B"):
                sections[s], rep = self.build_section(s, n)
                repeats.update({x: self.first_mock[x] for x in rep})
            for s in ("A", "B"):
                for x in sections[s]:
                    self.appearances[x] += 1
                    self.first_mock.setdefault(x, mock_id(n))
                    self.last_mock[x] = n
            mocks.append(self.describe(n, sections, repeats))
        return mocks

    def describe(self, n: int, sections: dict[str, list[str]], repeats: dict[str, str]) -> dict:
        everything = sections["A"] + sections["B"]
        count = len(repeats)
        return {
            "id": mock_id(n), "day": n, "title": f"Mock Test {n:02d}", "sections": sections, "repeats": repeats,
            "repeat_count": count, "repeat_pct": count / 100,
            "stats": {
                "repeat_count": count, "repeat_pct": count / 100,
                "A_repeats": sum(1 for x in sections["A"] if x in repeats), "B_repeats": sum(1 for x in sections["B"] if x in repeats),
                "difficulty": dict(Counter(self.q[x]["difficulty"] for x in everything)),
                "bucket_counts": dict(Counter(self.q[x]["bucket"] for x in everything)),
                "topic_counts": dict(sorted(Counter(self.q[x]["topic"] for x in everything).items())),
            },
        }


def assert_mocks(mocks: list[dict], questions: dict[str, dict], blueprint: dict) -> dict:
    errors: list[str] = []
    seen_in: dict[str, list[int]] = defaultdict(list)
    quota = {"A": blueprint["section_A"], "B": blueprint["section_B"]}
    set_members: dict[str, list[str]] = defaultdict(list)
    for qid, q in questions.items():
        if q["set"]:
            set_members[q["set"]].append(qid)
    if len(mocks) != MOCK_COUNT:
        errors.append(f"expected {MOCK_COUNT} mocks, found {len(mocks)}")
    for index, m in enumerate(mocks, 1):
        mid = m["id"]
        if mid != mock_id(index) or m["day"] != index:
            errors.append(f"{mid}: id/day mismatch at position {index}")
        flat = m["sections"]["A"] + m["sections"]["B"]
        if len(set(flat)) != len(flat):
            errors.append(f"{mid}: duplicate question inside mock")
        for s in ("A", "B"):
            ids = m["sections"][s]
            if len(ids) != SECTION_SIZE:
                errors.append(f"{mid}: section {s} has {len(ids)} questions")
            unknown = [x for x in ids if x not in questions]
            for x in unknown:
                errors.append(f"{mid}: unknown id {x}")
            if unknown:
                continue
            if any(questions[x]["section"] != s for x in ids):
                errors.append(f"{mid}: section {s} holds a question of the other section")
            counts = Counter(questions[x]["bucket"] for x in ids)
            if dict(counts) != dict(quota[s]):
                errors.append(f"{mid}: section {s} bucket counts {dict(counts)} != blueprint {quota[s]}")
            buckets_in_order = [questions[x]["bucket"] for x in ids]
            if [b for i, b in enumerate(buckets_in_order) if i == 0 or b != buckets_in_order[i - 1]] != list(quota[s]):
                errors.append(f"{mid}: section {s} is not laid out subject by subject")
            for i, x in enumerate(ids):
                key = questions[x]["set"]
                if key:
                    members = set_members[key]
                    first = min(ids.index(y) for y in members if y in ids)
                    if set(ids[first:first + len(members)]) != set(members):
                        errors.append(f"{mid}: set {key} is split or incomplete")
        passages = {questions[x]["set"] for x in flat if x in questions and questions[x]["topic"] == ONE_SET_PER_MOCK}
        if len(passages) != 1:
            errors.append(f"{mid}: has {len(passages)} reading passages, expected 1")
        if not set(m["repeats"]) <= set(flat):
            errors.append(f"{mid}: repeats map lists ids not in the mock")
        if m["repeat_count"] != len(m["repeats"]) or abs(m["repeat_pct"] - len(m["repeats"]) / 100) > 1e-9:
            errors.append(f"{mid}: repeat_count/pct inconsistent")
        for x in flat:
            earlier = seen_in.get(x)
            if earlier and x not in m["repeats"]:
                errors.append(f"{mid}: {x} reappears without being flagged as a repeat")
            if x in m["repeats"] and (not earlier or m["repeats"][x] != mock_id(earlier[0])):
                errors.append(f"{mid}: repeat {x} has the wrong origin {m['repeats'][x]}")
            if earlier and earlier[-1] == index - 1:
                errors.append(f"{mid}: {x} repeats from the mock just before")
        for x in flat:
            seen_in[x].append(index)
    for x, where in seen_in.items():
        if len(where) > blueprint["max_appearances"]:
            errors.append(f"{x}: {len(where)} appearances > {blueprint['max_appearances']}")
    unique = len(seen_in)
    if unique < MIN_UNIQUE:
        errors.append(f"unique questions used {unique} < {MIN_UNIQUE}")
    if errors:
        for e in sorted(set(errors))[:40]:
            print(f"ASSERT {e}", file=sys.stderr)
        raise SystemExit(f"{len(set(errors))} assertion(s) failed")
    return {"unique": unique, "seen_in": seen_in}


def make_report(mocks: list[dict], questions: dict[str, dict], seen: dict, shortfalls: list[dict]) -> dict:
    pool_by_section = Counter(q["section"] for q in questions.values())
    used = set(seen["seen_in"])
    repeat_total = sum(m["repeat_count"] for m in mocks)
    topic_pool = Counter(q["topic"] for q in questions.values())
    topic_used = Counter(questions[x]["topic"] for x in used)
    return {
        "mocks": [{"id": m["id"], "day": m["day"], **m["stats"]} for m in mocks],
        "totals": {
            "mocks": len(mocks), "total_slots": 100 * len(mocks), "unique_questions_used": seen["unique"],
            "repeat_total": repeat_total, "repeat_pct_overall": repeat_total / (100 * len(mocks)),
            "pool_size": len(questions), "unused_pool": len(questions) - seen["unique"],
            "unused_by_section": {s: pool_by_section[s] - sum(1 for x in used if questions[x]["section"] == s) for s in ("A", "B")},
            "unused_by_topic": {t: topic_pool[t] - topic_used[t] for t in sorted(topic_pool) if topic_pool[t] - topic_used[t]},
            "max_appearances": max(len(v) for v in seen["seen_in"].values()),
            "extra_repeat_events": len(shortfalls),
        },
        "extra_repeats": shortfalls,
    }


def dump(data: dict) -> str:
    return json.dumps(data, indent=1, ensure_ascii=False) + "\n"


def load_existing() -> tuple[list[dict], dict]:
    mocks = [json.loads(p.read_text(encoding="utf-8")) for p in sorted(MOCKS.glob("mock_*.json"))]
    report = json.loads((MOCKS / "report.json").read_text(encoding="utf-8"))
    return mocks, report


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--check", action="store_true", help="re-assert existing files without rewriting")
    ap.add_argument("--seed", type=int, default=20270109)
    args = ap.parse_args()
    questions, blueprint = load_pool()
    if args.check:
        mocks, report = load_existing()
        seen = assert_mocks(mocks, questions, blueprint)
        if report["totals"]["unique_questions_used"] != seen["unique"] or [m["id"] for m in report["mocks"]] != [m["id"] for m in mocks]:
            raise SystemExit("report.json is out of date with the mock files")
        print(f"OK {len(mocks)} mocks, {seen['unique']} unique questions, repeat counts "
              f"{min(m['repeat_count'] for m in mocks)}..{max(m['repeat_count'] for m in mocks)}")
        return 0
    builder = Builder(questions, blueprint, args.seed)
    mocks = builder.build_all()
    seen = assert_mocks(mocks, questions, blueprint)
    report = make_report(mocks, questions, seen, builder.shortfalls)
    MOCKS.mkdir(parents=True, exist_ok=True)
    for m in mocks:
        (MOCKS / f"{m['id']}.json").write_text(dump(m), encoding="utf-8")
    (MOCKS / "report.json").write_text(dump(report), encoding="utf-8")
    t = report["totals"]
    print(f"wrote {len(mocks)} mocks: unique used {t['unique_questions_used']}/{t['pool_size']}, repeats {t['repeat_total']}, "
          f"unused {t['unused_pool']}, extra-repeat events {t['extra_repeat_events']}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
