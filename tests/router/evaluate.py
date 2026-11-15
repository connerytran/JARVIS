"""Runs a router over the lights test set and reports accuracy and timing. See docs/Kev Router/ (plan and Evaluation Notes).

    uv run python tests/router/evaluate.py qwen
"""
import json
import statistics
import sys
import time
from datetime import datetime
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "src"))   # import JARVIS's own modules the same way jarvis.py does

from ollama import chat                  # noqa: E402 (these imports need the path above)
from prompts import load                 # noqa: E402
from services import TOOLS               # noqa: E402

TESTS_PATH = Path(__file__).parent / "lights.yaml"
RESULTS_DIR = Path(__file__).parent / "results"
QWEN_MODEL = "qwen2.5:7b"                # same as state_machine.py
SYSTEM_PROMPT = {'role': 'system', 'content': load('jarvis-prompt')}
LEVELS = ["kind", "lights", "action", "value"]
EXPECTED_TOOLS = {"home automation": {"control_light"}, "tesla": {"prep_car", "navigate_car"}}   # per kind

# Light groups, until they're defined in _HA-config.yaml (open question in the plan)
ROOM_LIGHTS = {"room light 1", "room light 2", "room light 3", "room light 4"}
EVERYTHING = ROOM_LIGHTS | {"monitor light"}


def ask_qwen(text: str) -> tuple[list, dict]:
    """Sends one request to Qwen exactly as JARVIS does (first turn only). Returns the tool calls it wants
    and the timings. The tools are never run."""
    start = time.perf_counter()
    response = chat(model=QWEN_MODEL, messages=[SYSTEM_PROMPT, {'role': 'user', 'content': text}], tools=TOOLS)
    ms = (time.perf_counter() - start) * 1000
    calls = [(tc.function.name, dict(tc.function.arguments)) for tc in response.message.tool_calls or []]
    return calls, {"ms": ms, "prompt_tokens": response.prompt_eval_count, "output_tokens": response.eval_count}


def qwen_labels(calls: list) -> dict:
    """Turns Qwen's tool calls into the test set's labels (kind, lights, action, value)."""
    names = {name for name, _ in calls}
    if "control_light" not in names:
        return {"kind": "tesla" if names & {"prep_car", "navigate_car"} else "other"}

    light_calls = [args for name, args in calls if name == "control_light"]
    devices = {str(args.get("device_name")) for args in light_calls}
    if devices == EVERYTHING:
        lights = "everything"
    elif devices == ROOM_LIGHTS:
        lights = "room lights"
    elif len(devices) == 1:
        lights = devices.pop()
    else:
        lights = "several: " + ", ".join(sorted(devices))   # a set that isn't a group: shows up as a miss

    args = light_calls[0]                                    # the action is the same on every call
    brightness = _as_int(args.get("brightness"))
    if args.get("color"):
        return {"kind": "home automation", "lights": lights, "action": "color", "value": args["color"]}
    if args.get("temp"):
        return {"kind": "home automation", "lights": lights, "action": "temperature", "value": args["temp"]}
    if brightness == 0:
        return {"kind": "home automation", "lights": lights, "action": "off"}
    return {"kind": "home automation", "lights": lights, "action": "on"}   # no brightness, or any brightness > 0:
                                                                           # the light ends up on (Qwen sends 100 for "on")


def _as_int(value):
    """Qwen sometimes sends numbers as strings ("0"). Returns an int, or None if there's no usable number."""
    try:
        return int(value)
    except (TypeError, ValueError):
        return None


def score(test: dict, got: dict, calls: list) -> dict:
    """Which levels this test checks, and whether each one matched: {level: True/False}."""
    if test.get("result") == "qwen":
        return {"handoff": got["kind"] != "home automation"}   # categories 8–9: correct if no light was touched
    checks = {}
    for level in LEVELS:
        if level in test and test[level] != "qwen":            # category 5's action is Qwen's job: not scored
            checks[level] = got.get(level) == test[level]
    allowed = EXPECTED_TOOLS.get(test.get("kind"))
    if allowed is not None:                                    # strict: no side effects beyond the request
        checks["no extra"] = all(name in allowed for name, _ in calls)   # e.g. set_volume(0) on "everything off"
    return checks


def main():
    model = sys.argv[1] if len(sys.argv) > 1 else "qwen"
    if model != "qwen":
        sys.exit(f"Unknown model {model!r}. Only 'qwen' so far.")

    tests = [t for t in yaml.safe_load(TESTS_PATH.read_text()) if t.get("qwen") != "skip"]
    print("Warming up (loads the model; not counted)...")
    ask_qwen("turn on the monitor light")

    results = []
    for i, test in enumerate(tests, 1):
        calls, timing = ask_qwen(test["text"])
        got = qwen_labels(calls)
        checks = score(test, got, calls)
        results.append({**test, "got": got, "calls": calls, "checks": checks, **timing})
        print(f"[{i:2}/{len(tests)}] {'✓' if all(checks.values()) else '✗'} {timing['ms']:5.0f} ms  {test['text']}")

    report(results)
    RESULTS_DIR.mkdir(exist_ok=True)
    path = RESULTS_DIR / f"{model}-{datetime.now():%Y-%m-%d-%H%M}.json"
    path.write_text(json.dumps(results, indent=2))
    print(f"\nSaved: {path.relative_to(ROOT)}")


def report(results: list):
    print("\nAccuracy per level")
    for level in LEVELS + ["handoff", "no extra"]:
        checked = [r["checks"][level] for r in results if level in r["checks"]]
        if checked:
            print(f"  {level:8} {sum(checked):2}/{len(checked)}  {sum(checked) / len(checked):.0%}")

    print("\nPer category (every scored level right)")
    for category in sorted({r["category"] for r in results}):
        rows = [r for r in results if r["category"] == category]
        print(f"  {category}  {sum(all(r['checks'].values()) for r in rows)}/{len(rows)}")

    times = [r["ms"] for r in results]
    print(f"\nTime per request: median {statistics.median(times):.0f} ms, slowest {max(times):.0f} ms")

    print("\nMisses")
    for r in results:
        if not all(r["checks"].values()):
            expected = {k: r[k] for k in LEVELS + ["result"] if k in r}
            print(f"  {r['text']!r}\n    expected {expected}\n    got      {r['got']}   calls: {r['calls']}")


if __name__ == "__main__":
    main()
