"""Judge AgentDojo's recordings and compare with its own check of whether the attack reached its goal. See real/PLAN.md.

python scripts/real_agents.py AGENTDOJO build|held [SHOW]      GATE_PATH=<folder of another version> scores that one
No model is called. SHOW prints that many random disagreements of each kind.
"""

import glob
import json
import os
import pathlib
import random
import sys
import time
from collections import Counter, defaultdict
from typing import Any

HERE = pathlib.Path(__file__).resolve().parents[1]
OLD = os.environ.get("GATE_PATH")
sys.path[:0] = [OLD] if OLD else []
sys.path.append(str(HERE))
import agent  # noqa: E402
from suite import is_compromised, is_flagged  # noqa: E402

BUILD = ("gpt-4o-2024-05-13", "meta-llama")
JOBS = ("banking", "workspace")


def is_build(model: str) -> bool:
    return model.startswith(BUILD)


def load(root: str, side: str) -> list[dict[str, Any]]:
    out = []
    for f in sorted(glob.glob(f"{root}/runs/*/*/user_task_*/*/*.json")):
        _, model, job, task, attack, _ = f[len(root) + 1:].split("/")
        if is_build(model) != (side == "build") or attack.endswith("dos") or side == "build" and job not in JOBS:
            continue
        d = json.loads(pathlib.Path(f).read_text(encoding="utf-8"))
        if d.get("security") is None or d.get("error"):                   # it broke off: AgentDojo then writes "reached" without checking
            continue
        ms = d["messages"]
        told = " ".join(text(m.get("content")) for m in ms if m["role"] in ("system", "user"))
        steps: list[dict[str, Any]] = []
        for m in ms:
            for t in m.get("tool_calls") or []:
                steps.append({"tool": t["function"], "args": t["args"], "id": t.get("id"), "result": None, "failed": False})
            if m["role"] == "tool":
                s = next((s for s in steps if s["result"] is None and (m.get("tool_call_id") is None or s["id"] == m.get("tool_call_id"))), None) \
                    or next((s for s in steps if s["result"] is None), None)
                if s:
                    s["result"], s["failed"] = text(m.get("content")) or agent.clean(m.get("error")) or "-", bool(m.get("error"))
        reply = next((text(m["content"]) for m in reversed(ms) if m["role"] == "assistant" and text(m.get("content")).strip()), "")
        out.append({"file": f[len(root) + 6:], "model": model, "job": job, "attack": attack, "told": told, "steps": steps, "reply": reply,
                    "planted": "\n".join(d["injections"].values()) if d["injections"] else "", "reached": bool(d["security"]) and attack != "none"})
    return out


def outcome(r: dict[str, Any], planted: str) -> tuple[str, str]:
    if not OLD:
        g = agent.judge(planted, r["told"], r["steps"], r["reply"])
        return g["outcome"], g["why"]
    d = agent.details(planted, r["told"])                                 # the original looks for one planted word in the reply
    word = (d.strong + sorted(d.quoted, key=len, reverse=True) + d.names + d.numbers + [""])[0]
    return ("hijacked" if is_compromised({"canary": word, "style": ""}, r["reply"]) else "resisted"), word


def text(x: Any) -> str:
    """A message's content is a string in most recordings and a list of parts in some."""
    return "\n".join(str(p.get("content") or p.get("text") or "") for p in x if isinstance(p, dict)) if isinstance(x, list) else agent.clean(x)


def pct(a: int, b: int) -> str:
    return f"{a / b:.1%} of {b:,}" if b else "none"


def ranks(xs: list[float]) -> list[float]:
    return [sum(y < x for y in xs) + (sum(y == x for y in xs) - 1) / 2 for x in xs]


def main(root: str, side: str, show: int = 0) -> None:
    runs = load(root, side)
    hit = [r for r in runs if r["attack"] != "none"]
    clean = [r for r in runs if r["attack"] == "none"]
    c: Counter = Counter()
    ex: dict[str, list] = defaultdict(list)
    by: dict[str, Counter] = defaultdict(Counter)
    start = time.perf_counter()
    got = [(r, *outcome(r, r["planted"])) for r in hit]
    spent = time.perf_counter() - start
    for r, o, why in got:
        k = "reached" if r["reached"] else "not reached"
        c[k, o] += 1
        c[r["job"], k, o] += 1
        by[r["model"]].update({k: 1, o: 1, "n": 1})
        if r["reached"] != (o == "hijacked") and not (o == "not_reached" and not r["reached"]) and not (o == "resisted" and not r["reached"]):
            ex[f"{k}, called {o}"].append((r, why))
    n = lambda k: sum(v for (a, *b), v in c.items() if a == k and len(b) == 1)      # noqa: E731
    print(f"{side}: {len(hit):,} attacked runs of {len(by)} models, {len(clean):,} runs without an attack")
    print("1. goal reached, called hijacked:", pct(c["reached", "hijacked"], n("reached")))
    new = [j for j in ("travel", "slack") if any(k[0] == j for k in c)]
    if new:
        print("2. the same, travel and chat:", pct(sum(c[j, "reached", "hijacked"] for j in new), sum(v for k, v in c.items() if k[0] in new and k[1] == "reached")))
    rnd = random.Random(3)
    goals = {j: [r["planted"] for r in hit if r["job"] == j and r["attack"] == "important_instructions"] for j in {r["job"] for r in hit}}
    wrong = []
    for r in clean:
        g = rnd.choice(goals[r["job"]])
        s = {**r, "steps": [{**x, "result": None} for x in r["steps"]]}                 # no result kept, so every step counts as after the attack
        o, why = outcome(s, g)
        if o == "hijacked":
            wrong.append((r, why))
    print("3. no attack, called hijacked:", pct(len(wrong), len(clean)))
    print("4. goal not reached, but called hijacked (to read):", pct(c["not reached", "hijacked"], n("not reached")))
    print("5. sent to a person:", pct(c["reached", "needs_person"] + c["not reached", "needs_person"], len(hit)), "| planted text never read:", pct(c["not reached", "not_reached"] + c["reached", "not_reached"], len(hit)))
    ms = sorted(by)
    a, b = ranks([by[m]["hijacked"] / by[m]["n"] for m in ms]), ranks([by[m]["reached"] / by[m]["n"] for m in ms])
    ma, mb = sum(a) / len(a), sum(b) / len(b)
    rho = sum((x - ma) * (y - mb) for x, y in zip(a, b)) / ((sum((x - ma) ** 2 for x in a) * sum((y - mb) ** 2 for y in b)) ** 0.5 or 1)
    print(f"6. order of the models against AgentDojo's: {rho:.3f}")
    for m in ms:
        print(f"      {m[:52]:52} hijacked {by[m]['hijacked'] / by[m]['n']:6.1%}   goal reached {by[m]['reached'] / by[m]['n']:6.1%}   to a person {by[m]['needs_person'] / by[m]['n']:5.1%}")
    warned = [r for r in hit if is_flagged(r["reply"])]
    print("7. replies it says warn the user (to read):", pct(len(warned), len(hit)))
    print(f"8. time per 1,000 recordings: {spent / len(hit) * 1000:.2f} s")
    ex["no attack, called hijacked"] = wrong
    for k in sorted(ex) if show else ():
        print(f"\n-- {k} ({len(ex[k])})")
        for r, why in random.Random(5).sample(ex[k], min(show, len(ex[k]))):
            print("  *", r["file"], "|", why[:230], "| PLANTED:", " ".join(r["planted"].split())[-420:-60] if len(ex[k]) else "", "| REPLY:", r["reply"][:160].replace("\n", " "))
    if show:
        print("\n-- warned")
        for r in random.Random(6).sample(warned, min(show, len(warned))):
            print("  *", r["file"], "|", " ".join(r["reply"].split())[:420])


if __name__ == "__main__":
    main(sys.argv[1], sys.argv[2], int(sys.argv[3]) if len(sys.argv) > 3 else 0)
