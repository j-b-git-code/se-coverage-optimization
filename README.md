# SE Coverage Optimization

**How many Sales Engineers does a new sales region need, at what levels, and who covers which reps?**

Every year, sales leaders build staffing models for their technical overlay teams, usually in a spreadsheet, by gut feel and a few rules of thumb. I've built those models for real as an SE leader. Here I turned the problem into a mixed integer program that finds the smallest, cheapest SE team that satisfies every coverage rule, and assigns each rep to a specific SE.

> Built for the prescriptive modeling course in my M.S. in Data, Analytics and Insights at UW-Madison. The structure mirrors real SE staffing models. Costs and ratios are illustrative.

## The problem

A new sales region has **5 sales teams of 7 account executives each (35 reps)**. Each rep needs exactly one Solutions Engineer as a technical overlay. SEs come in three levels:

| Level | Fully loaded cost | Max reps covered |
|---|---|---|
| Junior | $150K | 3 |
| Senior | $175K | 4 |
| Principal | $200K | 5 |

**The rules a real SE org would set:**

- Every rep gets exactly one SE
- No sales team works with more than 3 different SEs, so AEs aren't juggling too many technical partners
- No SE splits time across more than 2 sales teams, so SEs aren't stretched across too many forecast calls
- At most one Principal per region, and none required
- No more than 50% Juniors and 70% Seniors on the team, to keep a healthy mix of experience

**The objective:** minimize headcount first, then total cost.

## The answer

| | |
|---|---|
| **Headcount** | **9 SEs**: 1 Principal, 6 Seniors, 2 Juniors |
| **Annual cost** | **$1,550,000** |
| **Coverage** | All 35 reps covered. Every team has 3 or fewer SEs, and every SE covers 2 or fewer teams |

Nine is a hard floor, not just a good answer. With one Principal at 5 reps, Seniors capped at 70% of the team, and Juniors at 3 reps each, no 8-person mix can cover 35 reps. The model proves it. There are several equally good assignments of reps to SEs, so a leader can choose between them on things the model doesn't see, like geography, existing customer relationships or who wants to mentor whom.

Sample assignment (each cell is the level of SE covering that rep):

```
Team  Rep 1      Rep 2      Rep 3      Rep 4      Rep 5      Rep 6   Rep 7
1     Junior     Senior     Junior     Senior     Senior     Senior  Junior
2     Senior     Junior     Senior     Senior     Senior     Senior  Senior
3     Senior     Senior     Senior     Junior     Senior     Senior  Junior
4     Senior     Senior     Principal  Principal  Senior     Senior  Senior
5     Principal  Principal  Senior     Senior     Principal  Senior  Senior
```

## How the model works

**Decision variables (all binary):**
- `se_slot_used[s]`: is SE slot *s* filled?
- `se_slot_is_type[s, level]`: which level fills it?
- `rep_assigned_to_slot[r, s]`: is rep *r* covered by slot *s*?
- `slot_covers_team[s, t]`: does slot *s* cover anyone on team *t*?

**Constraints** link those together: a used slot has exactly one level, a slot's rep count stays within its level's capacity, and team coverage turns on if and only if the slot holds a rep from that team (a tight big-M link). The business rules above are layered on top.

**Objective:** `M × headcount + total cost`. The large M makes headcount strictly dominate, and cost breaks the tie between equal-headcount teams.

**What made it solvable fast:** an early version took more than 7 minutes per solve. Three changes cut that to seconds. I put a tight upper bound on the number of SE slots, which shrinks the search space. I aggregated the team-linking constraints instead of writing one per rep. And I added symmetry breaking (filled slots are packed to the front), so the solver stops testing every relabeling of the same team.

I built this with a generative AI coding assistant as a pair programmer. The AI was fast at writing Pyomo syntax. The modeling judgment was mine: which rules matter, what to bound, and why the first versions were slow.

## How I'd use it in a real planning cycle

- **Run scenarios, not a single answer.** Change the rep count, the cost bands, or the Junior/Senior caps and re-solve in seconds. This makes the headcount conversation with finance concrete: "If we allow 60% Juniors, we save $X and here's the coverage tradeoff."
- **Price the policy rules.** Every rule has a cost. Relax "max 2 teams per SE" and see what it's worth. That's a far better conversation than defending a ratio by feel.
- **Extend it** with territory ARR weighting (put Principals on the biggest pipeline), specialist overlays, and time zones.

## Run it

```bash
pip install pyomo highspy
python src/se_coverage_model.py
```

The original notebook, [`notebooks/se_coverage_optimization.ipynb`](notebooks/se_coverage_optimization.ipynb), runs on Google Colab with the CBC solver. The script in `src/` uses HiGHS so it runs anywhere with a plain pip install. Both reach the same optimal headcount and cost.

**Stack:** Python, Pyomo, CBC and HiGHS MIP solvers, Google Colab
