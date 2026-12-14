# Kev Router Plan

Branch: `kev-router`. Started out of ROADMAP order: Kev was Phase 9, after test mode and LiveKit.
Results and research: `Evaluation Notes.md` (same folder).

## Summary

Put a small, fast decision model (Kev) in front of Qwen. Kev doesn't generate text. It picks from
options we supply and returns a probability for each, in one pass, and follow-up questions about the
same text are cheap. Kev picks *what* to do, code carries it out, and Qwen handles anything that needs
free text or that Kev isn't confident about. Success means faster replies for common commands at the
same or better accuracy, measured against Qwen on the same tests.

- Scope starts small: **lights only**, then Tesla, then the rest.
- Tests are typed text, not speech: repeatable and fast. Speech is compared end to end only when
  wiring into JARVIS.
- Kev goes into JARVIS behind a config switch (`router: none | kev`), so before/after is a setting.

## The tree

Nested questions. Each answer narrows the next question. Light names are exactly as in
`_HA-config.yaml` (how Connery says them), never Home Assistant IDs.

```
Q1  What kind of request?   home automation · tesla · other (→ Qwen)
│
├─ home automation
│   Q2  Which lights?   everything · room lights · monitor light · room light 1 · 2 · 3 · 4 · none (→ Qwen)
│   Q3  What to do?     on · off · colour · temperature · numbers or vague (→ Qwen) · none (→ Qwen)
│   ├─ on / off       → done
│   ├─ colour         Q4  the 18 colours in _HA-config.yaml
│   └─ temperature    Q4  warm · neutral · cool
│
├─ tesla              (sketch, later phase)
│   Q2  What to do?   prep the car · navigate · none (→ Qwen)
│   ├─ prep           temperature: scale or default
│   └─ navigate       destination is free text → Qwen fills in navigate_car only
│
└─ other              → Qwen with all tools, as today
```

- **Groups:** "everything" is all 5 lights (monitor light included); "room lights" is room lights 1–4.
  Code expands a group into one `control_light` call per light.
- **Handed to Qwen:** anything with a number or vague ("50 percent", "dim", "red at 30 percent"),
  anything too indirect ("it's too dark in here"), two specific lights at once, unknown devices.
- **Confidence:** if "none" wins, or the top probability is under a threshold, the request goes to Qwen.
- **Errors multiply down the tree** (90% × 90% × 90% ≈ 73%), so tests label every level.
- **Free text** (song names, addresses): Kev picks the tool; Qwen fills in only that tool's arguments.
- **Multi-step actions** (e.g. `search_song` then `play_song`) are routed once and sequenced by code.

## Design

The router is its own piece in `src/`, built and tried on its own; the evaluator only calls it. Kev
decides, plain Python acts (selector, not executor).

| Piece | Where | Job |
|---|---|---|
| Kev model | Ollama | Answers one multiple-choice question per request (~28 ms) |
| `QUESTIONS`, `TREE` | `src/kev_router.py` | Data: what to ask, and where each answer leads (next question, done, or Qwen) |
| `KevRouter.route(text)` | `src/kev_router.py` | Walks the tree, one request per question; returns a `Decision` |
| `Decision` (dataclass) | `src/kev_router.py` | The verdict: kind, lights, action, value, `handoff`, plus `steps` (each choice + confidence) and time |
| `plan_calls(decision)` | `src/kev_router.py` | Turns a Decision into tool calls (expands groups); doesn't run them |
| Running the calls | state machine, executing state | Already exists (`TOOL_MAP`) |
| Spoken reply | state machine, speaking state | To design: probably a template from the Decision |
| `router: none \| kev` | config | Whether JARVIS asks Kev first |
| Evaluator | `tests/router/evaluate.py` | Calls `route` + `plan_calls`, scores against `lights.yaml` |

- **Threshold** lives in `KevRouter`: an answer under it sets `handoff`. Off during evaluation, so the
  data can choose it.
- **State machine** only conducts: thinking asks the router (handoff → Qwen as today, else
  `plan_calls`), executing runs a neutral list of calls (`self.calls`, not Qwen's response object).

## Phase 1: test set, evaluation script, Qwen baseline

- [x] **Step 1: label format.** YAML, one entry per request with the answer at each level, in
  `tests/router/lights.yaml` (format described at the top of the file).
- [x] **Step 2: the lights test set.** 60 requests in 9 categories, drafted together and reviewed.
- [x] **Step 3: evaluation script.** `uv run python tests/router/evaluate.py qwen`.
- [x] **Step 4: Qwen baseline.** 41/59 (69%), median 1.24 s. Weakest: groups. Details in
  `Evaluation Notes.md`.

## Phase 2: Kev running locally

Running on **Ollama with MLX tags** (server: Ollama; engine and format: MLX), through the same
`POST localhost:11434/v1/systemone` API as Kev's own server. Kev's own server (`python -m kev.serve`) is
the fallback if Ollama falls short (e.g. no caching across questions).

- [x] **Step 0: download.** `ollama pull kev:0.8b-mxfp8` (1.0 GB, ~2.8 GiB in memory).
- [x] **Step 1: smoke test.** One `curl` request with Q1 on "turn on my room lights". See the real reply
  shape, and time a cold call (model loading) against a warm one. Works.
- [x] **Step 2: speed probe.** Warm requests with Q1 alone, then Q1–Q3 in one request. Shows whether
  extra questions are cheap on this Mac, which decides between one request per level and all levels
  in one request. Result: each question costs about the same (~28 ms) either way, so **one request per
  level**: it stops early ("other" needs only Q1) and asks only the questions a branch needs.
- [x] **Step 3: Q1's option descriptions.** Write them together (Kev understands options through their
  descriptions, like Qwen's tool docstrings). Decide: a "none" option on Q1, or a confidence threshold.
  Decided:
  - Instructions: "What kind of request is this?"
  - home automation: "Controls the lights in the home: on, off, colour, colour temperature or
    brightness. The lights are room lights 1–4 and the monitor light."
  - tesla: "Controls the Tesla car: preheating, warming up or cooling the car, the heater or climate,
    or driving somewhere (take me to, navigate to, directions to)."
  - other: "Anything else: music, Spotify, volume, weather, time, general questions, conversation, or
    how the speaker is feeling."
  - No "none" option ("other" already goes to Qwen); a **confidence threshold** instead, set from
    step 7's data. Descriptions describe categories, never copy test phrases (avoid overfitting).
  - Extended to the whole tree (asking Q1 alone would say little about Q2/Q3, where the probe was
    shaky). Q2, Q3 and Q4 drafted and approved. Wording lives in `src/kev_router.py` (see Design).
  - Q3 keeps colour, temperature and "numbers or vague". If accuracy is poor, fallback: Q3 becomes
    on · off · none, no Q4, and colour/temperature return later via "Kev picks, Qwen fills in".
- [ ] **Step 4: build the router.** `src/kev_router.py`: `QUESTIONS`, `TREE`, `KevRouter` (`_ask`: one
  question per request to `/v1/systemone`; `route`: walks the tree, capped at Q4) and the `Decision`
  dataclass. Groups hardcoded until Phase 3. Mock first.
- [ ] **Step 5: execution.** `plan_calls(decision)`: a Decision → `control_light` calls. Try by hand:
  run the router on a typed request, print the Decision and planned calls, then run the calls on the
  real lights. Also the way to see what plain "the lights" resolves to. Mock first.
- [ ] **Step 6: connect the evaluator.** `evaluate.py kev [model]` calls `route` + `plan_calls`; scoring
  stays shared (Kev scored on its handoffs too). Report adds: misses split into handed to Qwen (safe,
  slower) and wrong action (unsafe), time by walk length, and a confidence table per threshold.
- [ ] **Step 7: run 0.8B on the 60 tests.** Record in `Evaluation Notes.md`: accuracy per level against
  Qwen's, time against Qwen's 1.2–5.8 s, the category 7 traps, and the confidence table.
- [ ] **Step 8: decide on 4B.** Depending on 0.8B: `kev:4b-mlx-bf16` (8.4 GB, 12.5 GiB in memory: no
  4-bit MLX for 4B) and/or `kev:4b-q4_K_M` (GGUF, 2.7 GB: the size that fits next to JARVIS). Same tests.

## Phase 3: the nested tree (lights)

- [ ] Define the groups ("room lights", "everything") in `_HA-config.yaml`, so Q2's options,
  `plan_calls` and `evaluate.py` share one definition.
- [ ] Confidence thresholds for handing off to Qwen, per level, from Phase 2's results.

## Later phases (plan as we go)

- **Tesla:** fill in the tesla branch and add its tests. Addresses are free text, so this is where
  "Kev picks, Qwen fills in" gets tested.
- **Arguments via Qwen:** measure Kev + Qwen-with-one-tool against Qwen with all tools.
- **Wire into JARVIS** behind the config switch; end-to-end timings against `v0.2.0`. Includes:
  - Move Qwen's `chat(...)` out of `on_enter_thinking` into a shared function (the evaluator's
    `ask_qwen` then calls it instead of a copy).
  - Thinking asks the router first; executing loops over `self.calls` (from either path).
  - The spoken reply on the Kev path (template vs fixed acknowledgement).
  - Add Kev-handled turns to `self.messages`, so Qwen understands follow-ups ("turn them off").
- **Fine-tuning** if needed: the test set plus real JARVIS logs as training data (~$1 per Kev-4B run).
