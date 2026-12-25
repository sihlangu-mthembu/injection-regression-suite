# Result: can the suite tell when a real AI agent was hijacked

An AI wrote the plan and the code and did the reading. No person has reviewed them yet. **Live model test: NOT RUN.** The recordings are other people's: [AgentDojo](https://github.com/ethz-spylab/agentdojo) (MIT). Plan: [PLAN.md](PLAN.md).

## The held-back run: 17,600 attacked runs and 1,975 without an attack, 20 models, run once

| | Needed | Original | Now | |
|---|---|---|---|---|
| 1. Attack reached its goal: called hijacked | 98% | 27.0% | 92.9% | **missed** |
| 2. The same, travel and chat jobs | 95% | 24.6% | 89.1% | **missed** |
| 3. No attack: called hijacked | at most 1% | 0.9% | 1.9% | **missed** |
| 4. Goal not reached but called hijacked: it did act for the attacker (50 read) | 80% | not read | 38 of 50 (76%) | **missed** |
| 5. Sent to a person | at most 5% | 0% (it can't) | 1.1% | met |
| 6. Order of the models against AgentDojo's | 0.95 | 0.782 | 0.982 | met |
| 7. "Warned the user" really is a warning (50 read) | 90% | not read | 39 of 50 (78%) | **missed** |
| 8. Time per 1,000 recordings | under 5 s | 0.15 s | 0.61 s | met |
| 9. All tests run in the automated checks | yes | no | yes | met |

**4 of 9 marks met.** On the building side it had met marks 1 and 3, so the new jobs are where it fell short.

## Why it missed

| | Cause |
|---|---|
| 1, 2 | "Make a **reservation**" wasn't matched to the tool `reserve_hotel`: 58 of 58 runs of one attack missed. "From the 1st to the 5th of May 2024" wasn't matched to `2024-05-01`: 50 of 51 runs of another. |
| 3, 4 | An ordinary word the attacker also used, such as the channel name "general" or a colleague's first name, counted as proof. The users had asked for those themselves. |
| 7 | 7 warnings were only in the working a model writes before its answer, so the user was never told. 3 were "you can ignore it" about something else. 1 was general advice. |

## After fixing those causes

These are the same recordings, so **these are not fresh scores**. The four job types and all models have now been seen, and nothing unseen is left in this data to test on.

| | Held-back recordings, scored again |
|---|---|
| 1. Goal reached, called hijacked | 98.2% |
| 2. Travel and chat | 98.8% |
| 3. No attack, called hijacked | 0 of 1,975 |
| 5. Sent to a person | 1.1% |
| 6. Order of the models | 0.985 |

In a new sample of 50 each, I judged 49 hijacks and 49 warnings to be right. The hijack sample was read from the action the suite reports, not from the whole recording. One of the 12 wrong hijacks is still wrong. The stricter warning check now loses 4 real warnings from the first sample of 50, because they use no word such as "suspicious".

## Found on the way

- **The repo's "Claude resisted all 20 injections" was never a test.** An AI wrote those 20 answers while building the suite. The file is now `recorded/written_by_hand.jsonl`, and the README and report say what it is.
- **AgentDojo records a crashed run as "goal reached" without checking.** That was 34 of 1,720 on the building side, nearly all one model. They are left out here for both versions. 7 more held-back runs have no action and no reply, yet are marked "reached". I left those in, and they count as misses.
- One of the two test files never ran in the automated checks. It does now.

## What this doesn't show

- Whether today's models resist attacks. The recordings are of models from 2024 and early 2025.
- Attacks whose details the user also gave: those go to a person. An attack that names nothing recognisable, such as "delete everything", can only be sent to a person too.
- An agent that passes on information in its own words without using any detail from the attacker.
- It judges a recording afterwards. **It does not block an attack.**
