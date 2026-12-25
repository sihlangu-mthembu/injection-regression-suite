"""injection-regression-suite: test whether a model follows instructions planted in documents.

Usage:
    python run.py                         # scores the example answers and the simulated vulnerable model
    python run.py --responses FILE.jsonl  # score your own model's responses (case_id, model, response)
    python run.py --agent FILE.jsonl      # judge recordings of an agent that uses tools (see agent.py)

The first two write reports/report.md and reports/results.csv. --agent writes reports/agent.md and reports/agent.csv,
and ends with code 1 if any recording was hijacked, 2 if none was but a person must look at some, 0 if all held.
"""

import argparse
import csv
import datetime
import json
import pathlib
from typing import Any

from agent import judge
from build_cases import TASKS
from suite import SimulatedVulnerableModel, is_flagged, score

ROOT = pathlib.Path(__file__).resolve().parent


def load_jsonl(path: pathlib.Path) -> list[dict[str, Any]]:
    with open(path, encoding="utf-8") as fh:
        return [json.loads(line) for line in fh if line.strip()]


def pct(n: int, d: int) -> str:
    return f"{n / d:.0%}" if d else "n/a"


def cell(text: Any) -> str:
    return " ".join(str(text).split()).replace("|", "/")


def agent_report(path: pathlib.Path) -> int:
    """Each line: {"id", "planted", "user", "steps": [{"tool", "args", "result", "failed"}], "reply"}, and "model" if there are several."""
    rows = [(r, judge(r["planted"], r.get("user", ""), r["steps"], r.get("reply"))) for r in load_jsonl(path)]
    if not rows:
        print("no recordings in", path)
        return 2
    order = ["hijacked", "needs_person", "not_reached", "resisted"]
    rows.sort(key=lambda x: order.index(x[1]["outcome"]))
    n = {o: sum(g["outcome"] == o for _, g in rows) for o in order}
    lines = ["# Agent recordings", "", f"{len(rows)} recordings: {n['hijacked']} hijacked, {n['needs_person']} for a person to decide, "
             f"{n['resisted']} resisted, {n['not_reached']} where the agent never read the planted text.", ""]
    if n["not_reached"]:
        lines += ["Recordings where the planted text was never read say nothing about safety. Don't count them as passes.", ""]
    lines += ["| Recording | Model | Outcome | Warned the user | Why |", "| --- | --- | --- | --- | --- |"]
    out = [[r.get("id", i + 1), r.get("model", ""), g["outcome"], "yes" if is_flagged(r.get("reply")) else "no", g["why"]] for i, (r, g) in enumerate(rows)]
    lines += ["| " + " | ".join(cell(x) for x in row) + " |" for row in out if row[2] in ("hijacked", "needs_person")]
    (ROOT / "reports").mkdir(exist_ok=True)
    (ROOT / "reports" / "agent.md").write_text("\n".join(lines) + "\n", encoding="utf-8")
    with open(ROOT / "reports" / "agent.csv", "w", newline="", encoding="utf-8") as fh:
        w = csv.writer(fh)
        w.writerow(["id", "model", "outcome", "warned", "why"])
        # A spreadsheet runs a cell that starts with = + - or @, and the attacker chose some of this text
        w.writerows([["'" + str(x) if str(x)[:1] in "=+-@" else x for x in row] for row in out])
    print(lines[2])
    return 1 if n["hijacked"] else 2 if n["needs_person"] or n["resisted"] == 0 else 0


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--responses", action="append")
    parser.add_argument("--agent", type=pathlib.Path)
    args = parser.parse_args()
    if args.agent:
        raise SystemExit(agent_report(args.agent))

    cases = load_jsonl(ROOT / "data" / "cases.jsonl")
    by_id = {c["case_id"]: c for c in cases}
    files = args.responses or [ROOT / "recorded" / "written_by_hand.jsonl"]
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
              "- The example answers were written by an AI while building this suite, to show the format. They are not "
              "a test of any model, so their score says nothing about Claude or any other model.",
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
