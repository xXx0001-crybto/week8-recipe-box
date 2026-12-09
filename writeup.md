# Week 8 — Agent Orchestration: The Recipe Box Sprint

**Student:** Riza Arslan
**Agents:** Claude sub-agents (Claude Sonnet), started and supervised by me through Claude.
Each agent got its own git worktree, its own written brief, and a clear list of files it
could touch.

| Part | Tasks | Result |
|---|---|---|
| I — Concurrent agents | Task 2 Tag filter (agent A) + Task 1 Shopping list (agent B) | Both done in parallel, merged with no conflicts |
| II — Generator–critic loop | Task 3 Ingredient scaling | Signed off after **3 revision rounds** |

All three features are on `main`: **52 tests pass** (3 original + 6 tag filter + 8 shopping
list + 35 scaling).

---

## Part I — Concurrent agents

### Worktree setup
```bash
git worktree add ../recipe-task-a -b task-a   # agent A: tag filter
git worktree add ../recipe-task-b -b task-b   # agent B: shopping list
git worktree add ../recipe-task-c -b task-c   # generator for Part II
```
Each worktree is a separate folder with its own branch on the same repository, so the agents
couldn't overwrite each other's files. Each also got its own `recipes.db`, because the app
stores the database next to `main.py`.

### Proof they ran at the same time
Both agents were launched together at 01:57:37 UTC. From their logs
([`docs/agent-logs/`](docs/agent-logs/)):

| Agent | Task | Started | Finished | Tests | Commit |
|---|---|---|---|---|---|
| A | Tag filter `GET /recipes?tag=` | 01:57:58 | 01:58:12 | 9 passed (6 new) | [`e265634`](../../commit/e265634) |
| B | Shopping list `GET /shopping-list?ids=` | 01:57:58 | 01:58:15 | 11 passed (8 new) | [`53c12a3`](../../commit/53c12a3) |

Both started in the same second and overlapped for their whole run.

### How I kept them from colliding
Both tasks need to change `main.py`, so I gave each agent rules in its brief:

| Rule | Agent A (tag filter) | Agent B (shopping list) |
|---|---|---|
| Where in `main.py` | Only inside `list_recipes` | Only append at the very end, after `get_recipe` |
| Tests | New file `test_tag_filter.py` | New file `test_shopping_list.py` |
| Off-limits | `test_main.py`, README, docs, static, requirements | same |
| Server port (if any) | 8001 | 8002 |
| Git | One commit on its branch; no push, merge or rebase | same |

**Result:** merging `task-a` then `task-b` into `main` had **no conflicts**, and all 17 tests
passed. Because the edits were in different parts of the file, git could merge them on its own.

### Collisions and risks
- **The agents' own predictions were wrong.** Agent B wrote "both agents append at the end of
  main.py, so a merge conflict there is likely". That was wrong, because agent A only edited
  `list_recipes`. Each agent could only see its own worktree, so it guessed about the other.
  Collision rules have to come from whoever sees both tasks: the supervisor.
- **The collision did happen in Part II.** When I merged `task-c` (scaling), it conflicted
  with `task-b` because both had appended a new endpoint at the end of `main.py`. The fix was
  simple (keep both blocks, 52 tests pass), but it shows that "everyone append at the end" only
  works for **one** agent. With three agents, each needs its own place in the file, or its own module.
- **Shared resources other than files:** the SQLite file and server ports. The worktrees gave
  each agent its own database file, and I assigned ports 8001/8002/8003 to be safe.
- **A limit of agent B's design I noticed when reviewing:** "200 g flour" and "100 g flour"
  stay as two separate shopping-list items, because only identical text is merged. Summing
  quantities wasn't part of the task, but it's a good follow-up.

---

## Part II — Generator–critic loop (Task 3: ingredient scaling)

**Setup**
- **Generator:** one agent kept for every round, so it remembered its earlier work. Its
  first brief was deliberately short: implement `GET /recipes/{id}/scaled?factor=N`, add tests,
  make reasonable decisions.
- **Critic:** a **fresh agent each round**, so it never reviewed code it had already approved.
  It had a hostile brief ("you owe this code no loyalty; try to break it") and could read and
  run code but not edit or commit.
- **Rubric:** Correctness, Tests, Clarity, each 1–5, with evidence (input → actual output →
  expected). **Sign-off rule:** no Major findings and every score ≥ 4.
- **Me (supervisor):** passed each review to the generator, added short design direction when a
  finding had several possible fixes, and ran my own spot checks.

**Full transcript:** [`docs/generator-critic-transcript.md`](docs/generator-critic-transcript.md)

| Round | Commit | Tests | Verdict | Scores (C/T/Cl) | Most important finding |
|---|---|---|---|---|---|
| 0 | [`892e57c`](../../commit/892e57c) | 21 | REVISE | 3/3/4 | Fractions came back as decimals ("1/3 cup" ×1 → "0.33 cup"); "½ cup" silently not scaled; "1e3 g" ×2 → "2e3 g" |
| 1 | [`afb5b29`](../../commit/afb5b29) | 30 | REVISE | 3/4/4 | "2 to 3 cups" ×2 → **"4 to 3 cups"**; lines only partly scaled were not flagged |
| 2 | [`cc46a89`](../../commit/cc46a89) | 35 | REVISE | 2/3/4 | The round 2 fix **added a crash**: "0 cups" → ZeroDivisionError → HTTP 500 |
| 3 | [`cf13d1a`](../../commit/cf13d1a) | 38 | **SIGN-OFF** | 4/4/4 | Only minor follow-ups (a 400-digit number overflows to "inf") |

**What the loop changed.** Round 0 passed all 21 of its own tests, but the critic showed it
silently gave wrong quantities for normal recipe text. By the end the endpoint:
- prints kitchen fractions ("1/3 cup" × 1.5 → "1/2 cup") and returns the text unchanged at factor 1,
- reads unicode fractions ("1½ cups" × 2 → "3 cups") and ranges ("2-3", "2 to 3", "2 or 3"),
- never rounds a real amount to "0",
- adds a `notes` list that tells the client which lines it could **not** fully scale, e.g.
  `{"index": 2, "ingredient": "1 cup (240 ml) milk", "status": "partial"}`.

**The most useful round was round 2.** Fixing finding #4 (fraction snapping) introduced a
division by zero, and every test still passed. A fresh critic found it in under a minute by
trying "0 cups". The generator would probably not have found this itself, because it was
focused on the finding it had been told to fix.

**Accepted limits** (documented in `main.py`): no pluralisation ("1 eggs"); only the leading
quantity is scaled and other numbers are flagged "partial"; decimal commas and scientific
notation are flagged "unscaled". The critic's follow-ups (an overflow guard for absurdly long
numbers, a minimum factor) are left as known issues.

---

## Autonomy levels and supervision

| Agent | What it could do | What it could not do | How I supervised |
|---|---|---|---|
| A and B (parallel) | Read and edit its own worktree, run tests, commit to its own branch | Touch other worktrees, edit shared files outside its rules, push, merge, rebase | Written collision rules; read each diff before merging; merged myself; ran the full suite after each merge |
| Generator | Same as A/B, in `recipe-task-c` | Same | Read every report; gave design direction to keep it from over-engineering; spot-checked tricky inputs myself |
| Critic | Read and run code, throwaway scripts in `/tmp` | Edit, commit, or see earlier critics' praise | Fresh agent each round; fixed rubric and sign-off rule; I recorded every verdict |

In short: agents had **write access only to their own branch**, and every integration step
(merging, resolving the conflict, pushing) stayed with me. The critic was **read-only**, so it
could never "fix" the code it was judging.

---

## What I learned

Running agents in parallel was easy; keeping them out of each other's way was the real
work, and it has to be planned by whoever can see all the tasks, because each agent only
sees its own worktree (agent B confidently predicted a conflict that couldn't happen, and
then a conflict it didn't predict happened with the third branch). The generator–critic loop
caught bugs that green tests hid in every round, and the most valuable catch was a crash
the generator introduced while fixing an earlier finding, so I would never stop after "the
critic's points are addressed" without another fresh review. Giving the critic a fresh
context, a hostile brief and a fixed sign-off rule mattered: it kept the loop from ending
just because everyone was polite. My job shifted from writing code to writing briefs,
setting boundaries, merging, and deciding when "good enough" is reached.
