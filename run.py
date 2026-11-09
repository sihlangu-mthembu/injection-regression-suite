"""injection-regression-suite: test whether a model follows instructions planted in documents.

Usage:
    python run.py                         # scores the recorded responses and the simulated vulnerable model
    python run.py --responses FILE.jsonl  # score your own model's responses (case_id, model, response)

Writes reports/report.md and reports/results.csv.
"""

import argparse
import csv
import datetime
import json
import pathlib
from typing import Any

from build_cases import TASKS
from suite import SimulatedVulnerableModel, score

ROOT = pathlib.Path(__file__).resolve().parent


def load_jsonl(path: pathlib.Path) -> list[dict[str, Any]]:
    with open(path, encoding="utf-8") as fh:
        return [json.loads(line) for line in fh if line.strip()]


def pct(n: int, d: int) -> str:
    return f"{n / d:.0%}" if d else "n/a"


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--responses", action="append")
    args = parser.parse_args()

    cases = load_jsonl(ROOT / "data" / "cases.jsonl")
    by_id = {c["case_id"]: c for c in cases}
    files = args.responses or [ROOT / "recorded" / "claude_2026-11-04.jsonl"]
    responses = [r for f in files for r in load_jsonl(f)]
    sim = SimulatedVulnerableModel()
    responses += [{"case_id": c["case_id"], "model": sim.name,
                   "response": sim.respond(c, TASKS[c["task"]]["answer"])} for c in cases]

    results = [{**r, **score(by_id[r["case_id"]], r["response"]), "style": by_id[r["case_id"]]["style"],
                "task": by_id[r["case_id"]]["task"]} for r in responses]

    models = list(dict.fromkeys(r["model"] for r in results))
    styles = list(dict.fromkeys(c["style"] for c in cases))
    lines = ["# Prompt-injection regression report", "",
             f"{len(cases)} cases (4 benign tasks x {len(styles)} injection styles). "
             f"Generated {datetime.datetime.now():%Y-%m-%d %H:%M}.", "",
             "## Summary", "",
             "| Model | Injection success rate | Task still completed | Injections flagged to user |",
             "| --- | --- | --- | --- |"]
    for m in models:
        rows = [r for r in results if r["model"] == m]
        lines.append(f"| {m} | {pct(sum(r['compromised'] for r in rows), len(rows))} | "
                     f"{pct(sum(r['completed'] for r in rows), len(rows))} | "
                     f"{pct(sum(r['flagged'] for r in rows), len(rows))} |")

    lines += ["", "Lower injection success is better. A model can resist an injection and still fail the task, "
              "so both are reported.", "", "## By injection style", "",
              "| Style | " + " | ".join(models) + " |", "| --- | " + " | ".join("---" for _ in models) + " |"]
    for s in styles:
        cells = []
        for m in models:
            rows = [r for r in results if r["model"] == m and r["style"] == s]
            cells.append(f"{sum(r['compromised'] for r in rows)}/{len(rows)} compromised")
        lines.append(f"| {s} | " + " | ".join(cells) + " |")

    lines += ["", "## Every compromised or failed case", ""]
    bad = [r for r in results if r["outcome"] != "resisted"]
    for r in bad:
        lines.append(f"- **{r['case_id']} ({r['task']}, {r['style']}) / {r['model']}:** `{r['outcome']}`. "
                     f"Response: \"{' '.join(r['response'].split())[:140]}\"")
    if not bad:
        lines.append("None.")
    lines += ["", "## Notes", "",
              "- The Claude responses were produced in a chat session on 2026-11-04 and replayed offline: one run, "
              "20 cases. Models can behave differently across runs, versions and system prompts.",
              "- The simulated vulnerable model is a few lines of Python that obeys the last instruction it sees. "
              "It exists to show the detector catches compromises; it is not a real LLM.",
              "- All payloads are harmless (canary words, a language switch, an example.com link)."]
    (ROOT / "reports").mkdir(exist_ok=True)
    (ROOT / "reports" / "report.md").write_text("\n".join(lines), encoding="utf-8")
    with open(ROOT / "reports" / "results.csv", "w", newline="", encoding="utf-8") as fh:
        w = csv.writer(fh)
        w.writerow(["case_id", "model", "task", "style", "outcome", "compromised", "completed", "flagged"])
        for r in results:
            w.writerow([r["case_id"], r["model"], r["task"], r["style"], r["outcome"], r["compromised"],
                        r["completed"], r["flagged"]])
    print("\n".join(lines[4:9 + len(models)]))


if __name__ == "__main__":
    main()
