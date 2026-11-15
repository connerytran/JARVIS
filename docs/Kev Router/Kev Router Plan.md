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

## Phase 1: test set, evaluation script, Qwen baseline

- [x] **Step 1: label format.** YAML, one entry per request with the answer at each level, in
  `tests/router/lights.yaml` (format described at the top of the file).
- [x] **Step 2: the lights test set.** 60 requests in 9 categories, drafted together and reviewed.
- [x] **Step 3: evaluation script.** `uv run python tests/router/evaluate.py qwen`.
- [x] **Step 4: Qwen baseline.** 41/59 (69%), median 1.24 s. Weakest: groups. Details in
  `Evaluation Notes.md`.

## Phase 2: Kev running locally

- [ ] Find the best way to run it on the Mac: Ollama (`kev:0.8b-…`, `kev:4b-…`) or Kev's own MLX server
  (`python -m kev.serve`, `POST /v1/systemone`).
- [ ] Add Kev to `evaluate.py` (its own translator; scoring stays shared).
- [ ] Q1 only (what kind of request) on the lights tests, with 0.8B and 4B (4-bit). Accuracy and time.

## Phase 3: the nested tree (lights)

- [ ] Define the groups ("room lights", "everything") in `_HA-config.yaml`, so Kev's options, the code
  and `evaluate.py` share one definition.
- [ ] Q2–Q4, accuracy per level, and confidence thresholds for handing off to Qwen.

## Later phases (plan as we go)

- **Tesla:** fill in the tesla branch and add its tests. Addresses are free text, so this is where
  "Kev picks, Qwen fills in" gets tested.
- **Arguments via Qwen:** measure Kev + Qwen-with-one-tool against Qwen with all tools.
- **Wire into JARVIS** behind the config switch; end-to-end timings against `v0.2.0`.
- **Fine-tuning** if needed: the test set plus real JARVIS logs as training data (~$1 per Kev-4B run).
