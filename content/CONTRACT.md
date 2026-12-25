# Content Contract

Normative spec for everything under `content/`. `scripts/validate_content.py` enforces it. If this file and the validator disagree, fix the validator.

## What the content is (and is not)

The project prepares candidates for C-CAT (C-DAC Common Admission Test), Section A + Section B (Section C is an optional notes-only extra).

- Real C-CAT papers are not officially published. Only memory-based versions circulate on forums and coaching sites.
- **Every question here is original.** Never copy or closely paraphrase a question from a coaching site, forum or book.
- The bank follows the official Feb-2027 syllabus and the evidence summarised in `research/overview.yaml` ("What real papers ask"): a topic or question style is included only if a real paper or a candidate report shows it. Subtopics with no such evidence are left out.
- Questions modelled on patterns reported in every paper or often (for example macro expansion output, sorting complexity, constructor rules, one question per aptitude chapter, synonyms and antonyms, blood relations) carry `high_yield: true`.
- The "repeat rate" of the mocks is the share of questions that come back from an earlier mock. It is never a claim that C-CAT repeats these exact items.
- Honest disclaimer text the UI shows (use this wording or close to it): *"These are original practice questions modelled on question patterns that candidates commonly report for C-CAT. They are not real past papers. Topic weightage is an estimate from third-party reports, not an official figure."*

## Exam facts used by the app

Each section paper has 50 MCQs with 4 options, 60 minutes, +3 for correct, -1 for wrong, 0 unattempted, 150 marks. Section A then Section B. Tie-break (official Feb-2027 booklet): higher Section A marks first, then correct/attempted ratio. Other pattern figures are third-party and marked as such.

## Layout

```
content/
  taxonomy.yaml            sections, topics, mock_blueprint, exam
  topics/<topic_id>.yaml   notes, one per topic
  questions/<topic_id>.json       questions (JSON array), numbers 001-499
  mocks/mock_NN.json       built by scripts/build_mocks.py (not hand-written)
  CONTRACT.md              this file
```

Topic ids come only from `taxonomy.yaml`. An unknown topic id (file name or field) is a validation error. A topic's section (`A`/`B`/`C`) is fixed by the taxonomy.

## taxonomy.yaml

Each topic: `id, title, section, group, owner_task, target_questions, min_questions, est_minutes, mock_bucket`.
`mock_bucket` is one of ENG, QUANT, REASON, CF (section A) or C, DS, OOP, OS, NET, BDAI (section B); `null` for section C. Section C topics have `target_questions: 0` (notes only).
`mock_blueprint` gives questions per bucket per mock (A: ENG 15, QUANT 17, REASON 10, CF 8; B: C 12, DS 8, OOP 9, OS 6, NET 5, BDAI 10), difficulty mix, repeats per section and `max_appearances: 2`. `exam` holds the marking scheme.

## Question ID convention

`<S>-<topic_id>-<NNN>` matching `^[ABC]-[a-z0-9_]+-\d{3,4}$`, e.g. `B-os_sched-012`.

- `S` = section letter of the topic; `topic_id` = the topic's taxonomy id; `NNN` zero-padded.
- Numbers 001-499 in `<topic>.json`. (The 500-999 range and `<topic>.gen.json` files belonged to generators that were retired in the December 2026 rebuild; the validator still accepts them.)
- IDs are globally unique and never renumbered once published (mocks reference them).

## Question schema (JSON object)

| field | type | rule |
|---|---|---|
| `id` | string | convention above; topic part must equal the file's topic |
| `section` | "A" / "B" / "C" | equals the topic's section |
| `topic` | string | taxonomy id, equals the file's topic |
| `difficulty` | "easy" / "medium" / "hard" | relative to the real paper; target mix about 40/47/13 |
| `question` | string | plain text; code in fenced blocks, simple tables in markdown |
| `options` | 4 strings | exactly 4, distinct, non-empty, similar length |
| `answer` | int 0-3 | index into `options` |
| `explanation` | string | required; says why the key is right and where the common wrong pick fails |
| `high_yield` | bool | see below |
| `tags` | list of strings | free subtopic labels, may be empty |
| `source_pattern` | string, optional | short name of the reported pattern, never a claim of verbatim reproduction |
| `set_id` | string, optional | questions sharing one passage or arrangement carry the same id (2-5 per set, same topic); each repeats the full passage or setup at the start of `question`; the mock builder keeps a set whole and adjacent |

Example:

```json
{
  "id": "B-os_sched-012",
  "section": "B",
  "topic": "os_sched",
  "difficulty": "medium",
  "question": "Three processes P1, P2, P3 arrive at time 0 with burst times 5, 3 and 8 ms. Under Round Robin with time quantum 4 ms, what is the average waiting time?",
  "options": ["5.67 ms", "6.00 ms", "6.33 ms", "7.00 ms"],
  "answer": 2,
  "explanation": "Order: P1 0-4, P2 4-7 (done), P3 7-11, P1 11-12 (done), P3 12-16 (done). Waiting = turnaround - burst: P1 12-5=7, P2 7-3=4, P3 16-8=8. Average = 19/3 = 6.33 ms.",
  "high_yield": true,
  "tags": ["round-robin", "waiting-time"],
  "source_pattern": "round-robin average waiting time"
}
```

## Writing rules

1. Original items only; plain exam-style wording; one unambiguous correct option.
2. Every answer key is verified. Numeric items are computed in Python; C and C++ snippets are compiled and run (64-bit, int 4 bytes); no key rests on undefined behaviour unless "Undefined behaviour" is itself the keyed option.
3. `high_yield: true` marks patterns commonly reported for C-CAT-style papers. At least 15% of each topic's questions must be high-yield.
4. Spread correct answers evenly over positions 0-3; the validator warns when one position exceeds 40% in a topic.
5. Avoid "all of the above": the validator warns above 5% of a topic. "None of these" and "Cannot be determined" are live options in real aptitude papers and may be used.
6. No near-duplicates: token-set Jaccard of 0.9 or more within a topic is an error (members of one set are exempt), and identical normalised text is an error across the whole bank. The same fact asked from different angles is wanted.
7. Difficulty is relative to the real paper; mix about 40% easy, 47% medium, 13% hard.

## Notes schema (`topics/<topic_id>.yaml`)

Keys (all required): `id, title, section, group, summary, est_minutes, concepts, formulas, shortcuts, worked_examples, traps, high_yield, quiz_ids`.

- `concepts`: list of `{heading, body_md}`, non-empty (markdown allowed).
- `formulas`: list of `{name, formula, note}`; may be empty for non-aptitude topics. Aptitude topics need them.
- `shortcuts`, `traps`, `high_yield`: lists of strings (empty allowed for shortcuts).
- `worked_examples`: non-empty list of `{problem, solution_md}`.
- `quiz_ids`: 8-15 distinct ids of existing questions in the same topic (empty allowed only for notes-only section C topics).

Example:

```yaml
id: os_sched
title: CPU Scheduling
section: B
group: Operating Systems
summary: How the CPU picks the next process, and the metrics used to compare policies.
est_minutes: 48
concepts:
  - heading: Metrics
    body_md: |
      **Turnaround** = completion - arrival. **Waiting** = turnaround - burst. **Response** = first run - arrival.
formulas:
  - name: Waiting time
    formula: WT = TAT - BT
    note: Holds for every non-I/O workload.
shortcuts:
  - For Round Robin, draw the Gantt chart first; never compute waiting by hand.
worked_examples:
  - problem: P1(0,5) P2(0,3) under FCFS. Average waiting time?
    solution_md: P1 waits 0, P2 waits 5, average 2.5.
traps:
  - Forgetting arrival time when computing waiting time.
high_yield:
  - Round Robin average waiting time with a given quantum.
quiz_ids: [B-os_sched-001, B-os_sched-002, B-os_sched-003, B-os_sched-004, B-os_sched-005, B-os_sched-006, B-os_sched-007, B-os_sched-008]
```

## Mock files (`mocks/mock_NN.json`)

Built by `scripts/build_mocks.py`. Minimum shape the validator checks (`--check-mocks`): an object with `sections: {"A": [50 question ids], "B": [50 question ids]}`; every id exists, has the matching section, and is unique within the section. `build_mocks.py --check` asserts the rest: blueprint counts per subject, subject-by-subject order, sets kept whole, repeats flagged with their first mock. Extra keys (id, day, title, repeat stats) are allowed.

## Validating

```
uv run python scripts/validate_content.py --topics os_sched,os_mem   # while writing a topic
uv run python scripts/validate_content.py --summary                  # whole bank, strict counts
uv run python scripts/validate_content.py --check-mocks              # also verify mocks/
```

`--topics` limits checks to those topics (missing files are errors only for them). `--strict-counts` enforces `min_questions` per topic and at least 1,200 questions in total; it is on by default when `--topics` is absent. `--content-dir` points at another content tree. Exit code is non-zero if any error is printed; warnings do not fail the run.
