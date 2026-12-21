#!/usr/bin/env python3
"""Build the 20 mock tests (50 A + 50 B each) with a controlled, asserted repeat rate.

Mock file shape (read by ccatprep/seed.py and scripts/validate_content.py --check-mocks):
  sections: {A: [qid, ...], B: [qid, ...]}  plain id lists, in exam order
  repeats:  {qid: first_mock_id | null}      null = mock_01 core seed
  repeat_count, repeat_pct, stats{...}
"""
from __future__ import annotations

import argparse
import json
import math
import random
import sys
from collections import Counter, defaultdict
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parent.parent
CONTENT = ROOT / "content"
MOCKS = CONTENT / "mocks"
MOCK_COUNT = 20
SECTION_SIZE = 50
SECTION_REPEATS = (4, 8)
TOTAL_REPEATS = (10, 15)
MIN_UNIQUE_HARD, MIN_UNIQUE_WARN = 1200, 1500
DIFFICULTIES = ("easy", "medium", "hard")


def mock_id(n: int) -> str:
    return f"mock_{n:02d}"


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
                }
    return questions, taxonomy["mock_blueprint"]


class Builder:
    def __init__(self, questions: dict[str, dict], blueprint: dict, seed: int) -> None:
        self.q = questions
        self.rng = random.Random(seed)
        self.quota = {"A": blueprint["section_A"], "B": blueprint["section_B"]}
        mix = blueprint["difficulty_mix"]
        self.diff_target = {d: round(mix[d] * 2 * SECTION_SIZE) for d in DIFFICULTIES}
        self.unused: dict[str, dict[str, list[str]]] = {"A": defaultdict(list), "B": defaultdict(list)}
        for qid in sorted(questions):
            self.unused[questions[qid]["section"]][questions[qid]["bucket"]].append(qid)
        self.appearances: Counter = Counter()
        self.first_mock: dict[str, str] = {}
        self.seeds: dict[str, list[str]] = {"A": [], "B": []}
        self.borrowings: list[dict] = []

    def take(self, qid: str, mid: str) -> None:
        bucket_list = self.unused[self.q[qid]["section"]][self.q[qid]["bucket"]]
        if qid in bucket_list:
            bucket_list.remove(qid)
        self.appearances[qid] += 1
        self.first_mock.setdefault(qid, mid)

    def pick_repeats(self, section: str, count: int, candidates: list[str], bucket_left: Counter, chosen: list[str]) -> None:
        pool = sorted(candidates, key=lambda x: (self.appearances[x], x))
        by_level: dict[int, list[str]] = defaultdict(list)
        for qid in pool:
            by_level[self.appearances[qid]].append(qid)
        for level in sorted(by_level):
            self.rng.shuffle(by_level[level])
            for qid in by_level[level]:
                if len(chosen) >= count:
                    return
                bucket = self.q[qid]["bucket"]
                if bucket_left[bucket] > 0 and qid not in chosen:
                    chosen.append(qid)
                    bucket_left[bucket] -= 1

    def fresh_pick(self, section: str, bucket: str, mid: str, in_mock: set[str], diff_left: Counter, topic_picks: Counter) -> str:
        source_bucket = bucket
        candidates = [x for x in self.unused[section][bucket] if x not in in_mock]
        if not candidates:
            others = {b: [x for x in ids if x not in in_mock] for b, ids in self.unused[section].items() if b != bucket}
            source_bucket = max(sorted(others), key=lambda b: len(others[b]), default=None)
            if source_bucket is None or not others[source_bucket]:
                raise SystemExit(f"FAIL {mid}: section {section} has no unused questions left (bucket {bucket})")
            candidates = others[source_bucket]
            self.borrowings.append({"mock": mid, "section": section, "needed_bucket": bucket, "borrowed_from": source_bucket})
        available = {d for d in DIFFICULTIES if any(self.q[x]["difficulty"] == d for x in candidates)}
        difficulty = max(sorted(available), key=lambda d: (diff_left[d], self.rng.random()))
        diff_pool = [x for x in candidates if self.q[x]["difficulty"] == difficulty]
        remaining = Counter(self.q[x]["topic"] for x in self.unused[section][source_bucket])
        topics = sorted({self.q[x]["topic"] for x in diff_pool})
        topic = min(topics, key=lambda t: (topic_picks[t], -remaining[t], self.rng.random()))
        qid = self.rng.choice([x for x in diff_pool if self.q[x]["topic"] == topic])
        topic_picks[topic] += 1
        return qid

    def build_section(self, section: str, mid: str, repeat_ids: list[str], diff_left: Counter) -> list[str]:
        chosen = list(repeat_ids)
        bucket_left = Counter(self.quota[section])
        for qid in chosen:
            bucket_left[self.q[qid]["bucket"]] -= 1
            diff_left[self.q[qid]["difficulty"]] -= 1
        slots = [b for b, n in sorted(bucket_left.items()) for _ in range(n)]
        self.rng.shuffle(slots)
        topic_picks: Counter = Counter(self.q[x]["topic"] for x in chosen)
        in_mock = set(chosen)
        for bucket in slots:
            qid = self.fresh_pick(section, bucket, mid, in_mock, diff_left, topic_picks)
            diff_left[self.q[qid]["difficulty"]] -= 1
            in_mock.add(qid)
            chosen.append(qid)
        return self.interleave(chosen)

    def interleave(self, ids: list[str]) -> list[str]:
        self.rng.shuffle(ids)
        for i in range(1, len(ids)):
            if self.q[ids[i]]["topic"] == self.q[ids[i - 1]]["topic"]:
                for j in range(i + 1, len(ids)):
                    if self.q[ids[j]]["topic"] != self.q[ids[i - 1]]["topic"]:
                        ids[i], ids[j] = ids[j], ids[i]
                        break
        return ids

    def paced_targets(self, mocks_left: int) -> Counter:
        # Hard questions are scarcer than 20 per mock, so spread them evenly instead of exhausting them early.
        supply = Counter(self.q[x]["difficulty"] for sec in self.unused.values() for ids in sec.values() for x in ids)
        hard = min(self.diff_target["hard"], math.ceil(0.75 * supply["hard"] / mocks_left))
        spare = self.diff_target["hard"] - hard
        easy = self.diff_target["easy"] + round(spare * self.diff_target["easy"] / (self.diff_target["easy"] + self.diff_target["medium"]))
        return Counter({"easy": easy, "medium": 2 * SECTION_SIZE - hard - easy, "hard": hard})

    def build_all(self) -> list[dict]:
        mocks = []
        for n in range(1, MOCK_COUNT + 1):
            mid = mock_id(n)
            counts = {"A": self.rng.choice((5, 6, 6, 7)), "B": self.rng.choice((5, 6, 6, 7))}
            diff_left = self.paced_targets(MOCK_COUNT - n + 1)
            repeat_ids: dict[str, list[str]] = {}
            for section in ("A", "B"):
                chosen: list[str] = []
                bucket_left = Counter(self.quota[section])
                if n == 1:
                    cands = [x for x in sorted(self.q) if self.q[x]["section"] == section and self.q[x]["high_yield"]]
                else:
                    pending = [x for x in self.seeds[section] if self.appearances[x] == 1]
                    due = math.ceil(len(pending) / (MOCK_COUNT - n + 1)) if pending else 0
                    for qid in pending[:due]:
                        chosen.append(qid)
                        bucket_left[self.q[qid]["bucket"]] -= 1
                    cands = [x for x in sorted(self.first_mock) if self.q[x]["section"] == section and self.q[x]["high_yield"]
                             and self.appearances[x] < 3 and x not in chosen]
                self.pick_repeats(section, counts[section], cands, bucket_left, chosen)
                repeat_ids[section] = chosen
                if n == 1:
                    self.seeds[section] = list(chosen)
            sections = {s: self.build_section(s, mid, repeat_ids[s], diff_left) for s in ("A", "B")}
            for s in ("A", "B"):
                for qid in sections[s]:
                    self.take(qid, mid)
            mocks.append(self.describe(n, sections, repeat_ids))
        return mocks

    def describe(self, n: int, sections: dict[str, list[str]], repeat_ids: dict[str, list[str]]) -> dict:
        mid = mock_id(n)
        repeats = {}
        for s in ("A", "B"):
            for qid in repeat_ids[s]:
                repeats[qid] = None if n == 1 else self.first_mock[qid]
        repeat_count = len(repeats)
        everything = sections["A"] + sections["B"]
        return {
            "id": mid, "day": n, "title": f"Mock Test {n:02d}", "sections": sections, "repeats": repeats,
            "repeat_count": repeat_count, "repeat_pct": repeat_count / 100,
            "stats": {
                "repeat_count": repeat_count, "repeat_pct": repeat_count / 100,
                "A_repeats": len(repeat_ids["A"]), "B_repeats": len(repeat_ids["B"]),
                "difficulty": dict(Counter(self.q[x]["difficulty"] for x in everything)),
                "topic_counts": dict(sorted(Counter(self.q[x]["topic"] for x in everything).items())),
            },
        }


def assert_mocks(mocks: list[dict], questions: dict[str, dict], blueprint: dict) -> dict:
    errors: list[str] = []
    seen_in: dict[str, list[int]] = defaultdict(list)
    first_seen: dict[str, int] = {}
    quota = {"A": blueprint["section_A"], "B": blueprint["section_B"]}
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
            for qid in ids:
                if qid not in questions:
                    errors.append(f"{mid}: unknown id {qid}")
                elif questions[qid]["section"] != s:
                    errors.append(f"{mid}: {qid} placed in wrong section {s}")
            rep = [x for x in ids if x in m["repeats"]]
            if not SECTION_REPEATS[0] <= len(rep) <= SECTION_REPEATS[1]:
                errors.append(f"{mid}: section {s} repeats {len(rep)} outside {SECTION_REPEATS}")
        if not set(m["repeats"]) <= set(flat):
            errors.append(f"{mid}: repeats map lists ids not in the mock")
        if not TOTAL_REPEATS[0] <= len(m["repeats"]) <= TOTAL_REPEATS[1]:
            errors.append(f"{mid}: repeat_count {len(m['repeats'])} outside {TOTAL_REPEATS}")
        if m["repeat_count"] != len(m["repeats"]) or abs(m["repeat_pct"] - len(m["repeats"]) / 100) > 1e-9:
            errors.append(f"{mid}: repeat_count/pct inconsistent")
        for qid in m["repeats"]:
            if qid in questions and not questions[qid]["high_yield"]:
                errors.append(f"{mid}: repeat {qid} is not high_yield")
        for qid in flat:
            seen_in[qid].append(index)
            first_seen.setdefault(qid, index)
        for qid, origin in m["repeats"].items():
            if index == 1:
                if origin is not None:
                    errors.append(f"{mid}: core seed {qid} must have null origin")
            elif origin != mock_id(first_seen[qid]) or first_seen[qid] >= index:
                errors.append(f"{mid}: repeat {qid} claims origin {origin} but first appeared in mock {first_seen[qid]}")
        for qid in flat:
            if qid not in m["repeats"] and first_seen[qid] != index:
                errors.append(f"{mid}: {qid} reappears without being flagged as a repeat")
    for qid, where in seen_in.items():
        if len(where) > blueprint["max_appearances"]:
            errors.append(f"{qid}: {len(where)} appearances > {blueprint['max_appearances']}")
    for qid in mocks[0]["repeats"] if mocks else []:
        if len(seen_in[qid]) < 2:
            errors.append(f"core seed {qid} never reappears")
    unique = len(seen_in)
    if unique < MIN_UNIQUE_HARD:
        errors.append(f"unique questions used {unique} < {MIN_UNIQUE_HARD}")
    if errors:
        for e in errors[:40]:
            print(f"ASSERT {e}", file=sys.stderr)
        raise SystemExit(f"{len(errors)} assertion(s) failed")
    if unique < MIN_UNIQUE_WARN:
        print(f"WARN unique questions used {unique} < {MIN_UNIQUE_WARN}", file=sys.stderr)
    return {"unique": unique, "seen_in": seen_in}


def make_report(mocks: list[dict], questions: dict[str, dict], seen: dict, borrowings: list[dict]) -> dict:
    pool_by_section = Counter(q["section"] for q in questions.values())
    used = set(seen["seen_in"])
    repeat_total = sum(m["repeat_count"] for m in mocks)
    return {
        "mocks": [{"id": m["id"], "day": m["day"], **m["stats"]} for m in mocks],
        "totals": {
            "mocks": len(mocks), "total_slots": 100 * len(mocks), "unique_questions_used": seen["unique"],
            "repeat_total": repeat_total, "repeat_pct_overall": repeat_total / (100 * len(mocks)),
            "pool_size": len(questions), "unused_pool": len(questions) - seen["unique"],
            "unused_by_section": {s: pool_by_section[s] - sum(1 for x in used if questions[x]["section"] == s) for s in ("A", "B")},
            "max_appearances": max(len(v) for v in seen["seen_in"].values()),
            "borrowings": len(borrowings),
        },
        "borrowings": borrowings,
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
    ap.add_argument("--seed", type=int, default=20261221)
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
    report = make_report(mocks, questions, seen, builder.borrowings)
    MOCKS.mkdir(parents=True, exist_ok=True)
    for m in mocks:
        (MOCKS / f"{m['id']}.json").write_text(dump(m), encoding="utf-8")
    (MOCKS / "report.json").write_text(dump(report), encoding="utf-8")
    t = report["totals"]
    print(f"wrote {len(mocks)} mocks: unique used {t['unique_questions_used']}/{t['pool_size']}, repeats {t['repeat_total']}, borrowings {t['borrowings']}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
