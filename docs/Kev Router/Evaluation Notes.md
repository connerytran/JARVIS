# Kev Router: Evaluation Notes

Results of each evaluation run, plus how the scoring works and the background research. The plan is
in `Kev Router Plan.md` (same folder). Raw results: `tests/router/results/`.

## How scoring works

`uv run python tests/router/evaluate.py qwen` runs every request in `tests/router/lights.yaml` through
the model and compares the result with the expected answer at each level of the tree.

- **Qwen is judged on its outcome:** its tool calls. A translator describes the calls as tree levels
  (kind, lights, action, value), so a test passes only if the calls are right. The same test set then
  works for Kev, where the levels are real questions.
- **Fairness rules for Qwen:**
  - Category 5 (numbers or vague): the action isn't scored, because numbers are Qwen's job.
  - Categories 8–9 (too indirect, unknown light): pass if no light was touched.
  - "Turn on lights 1 and 3" is skipped (`qwen: skip`): Qwen should do both lights, the router should
    hand off, so it isn't comparable.
  - Strict check (`no extra`): a home-automation or Tesla test fails if any other tool is also called
    (e.g. `set_volume(0)` on "turn everything off").
  - Any brightness without a colour or temperature counts as "on" (Qwen sends 100 for "on").
- **Timing:** wall time of each call; one warm-up call first, not counted. Only the first reply is
  measured: in real JARVIS, a second call follows the tools to write the spoken reply.

## Run 1: Qwen baseline (2026-11-14)

Qwen 2.5 7B, JARVIS's real prompt and 11 tools, first reply only (tools not run). Run after the
brightness fix on `main` (`15ddd85`, percent 0–100). Raw data: `results/qwen-2026-11-14-1620.json`.
Note: `follow_up` isn't currently loaded (`assistant.py` has no `TOOLS` list), so Qwen can't ask
follow-ups here.

**Overall: 41/59 tests fully right (69%).** Median 1.24 s per request.

| Level | Correct |
|---|---|
| Q1 kind | 51/52 (98%) |
| Q2 lights | **30/44 (68%)** |
| Q3 action | 36/36 (100%) |
| Q4 value | 14/14 (100%) |
| Handoff (categories 8–9) | **5/7 (71%)** |
| No extra tool calls | 45/47 (96%) |

| # | Category | Passed | Main failure |
|---|---|---|---|
| 1 | One light on/off | 8/8 | none |
| 2 | Groups | **2/6** | wrong set: room lights → 1 light or all 5; "everything" → no monitor light |
| 3 | Colour | **4/8** | groups again: only room light 1, or 2–3 of the 5 |
| 4 | Temperature | 4/6 | groups again: only room light 1 |
| 5 | Numbers or vague | **4/8** | groups again: only room light 1 |
| 6 | Different wording | 7/8 | "shut everything off" also muted the volume |
| 7 | Not lights | 7/8 | "take me to the gym": no tool (not in the address book?) |
| 8 | Too indirect | 4/4 | none |
| 9 | Unknown light | **1/3** | kitchen → room light 1; porch → invented "porch light" |

| Tool calls in the reply | Requests | Median time | Output tokens (median) |
|---|---|---|---|
| none (text reply) | 8 | 1.44 s | 36 |
| 1 | 37 | 1.19 s | 30 |
| 2–3 | 2 | 3.13 s | 82 |
| 4 or more | 12 | **5.75 s** | 152 |

The prompt is ~1,690 tokens for every request (system prompt + 11 tool schemas). Time tracks output
length (~38 ms per token), so requests with several lights are the slowest.

**Weakest areas:**
1. **Groups (Q2, 68%).** The main failure: 14 of the 18 failed tests. "Room lights" often becomes room
   light 1 alone. "Everything" drops lights, or "room lights" adds the monitor light. These are also
   the slowest requests (4+ calls, ~5.8 s), because Qwen writes each call out.
2. **Unknown lights.** Instead of saying the light doesn't exist, Qwen substitutes room light 1 or
   invents a name. A silent wrong action, the worst kind of failure.
3. **"Everything" is read beyond lights.** "Turn everything off" / "shut everything off" also set the
   volume to 0.

**What this means for the router:** in the tree, Kev picks the group and code expands it, so failure 1
(and its 5–6 s) should go away by design. Failures 2 and 3 are exactly what Kev's "none" option and
the home-automation branch test.

An earlier run, `results/qwen-2026-11-14-1604.json`, was before the brightness fix and the strict
check, and scored with an older translator, so its saved scores are out of date.

## Background: Kev's published numbers (researched 2026-11-14)

Kev is an open-source family of decision models (0.8B, 4B, 9B, 27B, built on Qwen3.5) by Jared Palmer,
an open copy of TypeSafe's hosted Jev. Numbers below are from the author's own harness, not
independent.

| | Kev-0.8B | Kev-4B |
|---|---|---|
| Accuracy on unseen sources (dev / test) | 65% / 70% | 82% / 84% |
| JevBench public / hard | 63% / 35% | 76% / 54% |
| Apple M5, 5 questions (new text / cached) | 149 ms / 28 ms | 721 ms / 136 ms |
| Memory | ~3 GiB | 12.5 GiB bf16 (4-bit tag 2.7 GB, unbenchmarked) |

Sources: jaredpalmer.com/blog/introducing-kev, github.com/jaredpalmer/kev, ollama.com/library/kev.
Competitors looked at: FunctionGemma (270M, generates calls including arguments; 58% → 85% fine-tuned),
Arch-Router (1.5B, routing by category; 93% on its own benchmark), small tool-calling LLMs (Qwen3.5,
Gemma 4 E4B), and a keyword baseline (BM25).
