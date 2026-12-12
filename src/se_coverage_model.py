"""
SE coverage optimization: size and assign a Sales Engineering team to a sales region
at minimum headcount, then minimum cost. Mixed integer program in Pyomo.

Run:  pip install pyomo highspy   then   python se_coverage_model.py
(The original notebook uses the CBC solver on Google Colab. This script uses HiGHS,
which installs with pip. Both reach the same optimal headcount and cost.)
"""
from pyomo.environ import *
from math import ceil

# --------------------------
# Problem data
# --------------------------
NUM_TEAMS = 5
REPS_PER_TEAM = 7
TEAMS = range(1, NUM_TEAMS + 1)

# Build reps 1-35 and a mapping rep -> team
REPS = []
REP_TEAM = {}
rep_id = 0
for t in TEAMS:
    for _ in range(REPS_PER_TEAM):
        rep_id += 1
        REPS.append(rep_id)
        REP_TEAM[rep_id] = t

TOTAL_REPS = len(REPS)

# With new caps/mix, tight but feasible upper bound on SE slots is 9
MAX_SE_SLOTS = 9
SE_SLOTS = range(1, MAX_SE_SLOTS + 1)

#SE Levels and costs
SE_TYPES = ['J', 'S', 'P']  # Junior, Senior, Principal
# Costs in **whole USD** now
COST_BY_TYPE = {'J': 150_000, 'S': 175_000, 'P': 200_000}
# Capacities for each SE level
CAPACITY_BY_TYPE = {'J': 3, 'S': 4, 'P': 5}

# Helper: reps per team set (for aggregated links)
REPS_OF_TEAM = {t: [r for r in REPS if REP_TEAM[r] == t] for t in TEAMS}
BIG_M_TEAM = REPS_PER_TEAM  # 7 (tight)


# --------------------------
# Model
# --------------------------
m = ConcreteModel()

# Sets - Using Pyomo Sets instead of using lists like in previous examples
m.SE_SLOTS = Set(initialize=SE_SLOTS)
m.REPS = Set(initialize=REPS)
m.TEAMS = Set(initialize=TEAMS)
m.SE_TYPES = Set(initialize=SE_TYPES)

# Params
m.cost_by_type = Param(m.SE_TYPES, initialize=COST_BY_TYPE, within=NonNegativeReals)
m.capacity_by_type = Param(m.SE_TYPES, initialize=CAPACITY_BY_TYPE, within=NonNegativeIntegers)

# Vars
m.se_slot_used = Var(m.SE_SLOTS, domain=Binary)
m.se_slot_is_type = Var(m.SE_SLOTS, m.SE_TYPES, domain=Binary)
m.rep_assigned_to_slot = Var(m.REPS, m.SE_SLOTS, domain=Binary)
m.slot_covers_team = Var(m.SE_SLOTS, m.TEAMS, domain=Binary)

# --------------------------
# Constraints
# --------------------------

# Slot usage equals chosen type (exactly one type if used; none if unused)
def link_slot_usage_to_type(m, s):
    return m.se_slot_used[s] == sum(m.se_slot_is_type[s, c] for c in m.SE_TYPES)
m.LinkSlotUsageToType = Constraint(m.SE_SLOTS, rule=link_slot_usage_to_type)

# Each sales rep has exactly one SE
def each_rep_assigned_once(m, r):
    return sum(m.rep_assigned_to_slot[r, s] for s in m.SE_SLOTS) == 1
m.AssignEachRepExactlyOnce = Constraint(m.REPS, rule=each_rep_assigned_once)

# Capacity per slot by type (J<=3, S<=4, P<=5)
def slot_capacity_limit(m, s):
    return sum(m.rep_assigned_to_slot[r, s] for r in m.REPS) <= sum(
        m.capacity_by_type[c] * m.se_slot_is_type[s, c] for c in m.SE_TYPES
    )
m.SlotCapacityLimit = Constraint(m.SE_SLOTS, rule=slot_capacity_limit)

# Aggregated team linking (fewer constraints & faster)
# If slot covers team t, it must have >=1 rep from t
def team_cover_requires_rep(m, s, t):
    return m.slot_covers_team[s, t] <= sum(m.rep_assigned_to_slot[r, s] for r in REPS_OF_TEAM[t])
m.TeamCoverRequiresRep = Constraint(m.SE_SLOTS, m.TEAMS, rule=team_cover_requires_rep)

# If a slot has any rep from team t, it must mark coverage for t
def reps_imply_team_cover(m, s, t):
    return sum(m.rep_assigned_to_slot[r, s] for r in REPS_OF_TEAM[t]) <= BIG_M_TEAM * m.slot_covers_team[s, t]
m.RepsImplyTeamCover = Constraint(m.SE_SLOTS, m.TEAMS, rule=reps_imply_team_cover)

# Each SE serves no more than two sales teams
def max_two_teams_per_se(m, s):
    return sum(m.slot_covers_team[s, t] for t in m.TEAMS) <= 2
m.MaxTwoTeamsPerSE = Constraint(m.SE_SLOTS, rule=max_two_teams_per_se)

# Team coverage only if slot is used
def team_cover_implies_used_slot(m, s, t):
    return m.slot_covers_team[s, t] <= m.se_slot_used[s]
m.TeamCoverImpliesUsedSlot = Constraint(m.SE_SLOTS, m.TEAMS, rule=team_cover_implies_used_slot)

# Each sales team has at most 3 different SEs assigned
def max_three_SEs_per_team(m, t):
    return sum(m.slot_covers_team[s, t] for s in m.SE_SLOTS) <= 3
m.MaxThreeSEsPerTeam = Constraint(m.TEAMS, rule=max_three_SEs_per_team)

# At most 1 Principal SE in the SE team (zero is allowed)
def principal_cap(m):
    return sum(m.se_slot_is_type[s, 'P'] for s in m.SE_SLOTS) <= 1
m.PrincipalCap = Constraint(rule=principal_cap)

# Mix caps: Juniors ≤ 50% of active SEs; Seniors ≤ 70% of active SEs
def junior_share_limit(m):
    return 2 * sum(m.se_slot_is_type[s, 'J'] for s in m.SE_SLOTS) <= sum(m.se_slot_used[s] for s in m.SE_SLOTS)
m.JuniorShareLimit = Constraint(rule=junior_share_limit)

def senior_share_limit(m):
    return 10 * sum(m.se_slot_is_type[s, 'S'] for s in m.SE_SLOTS) <= 7 * sum(m.se_slot_used[s] for s in m.SE_SLOTS)
m.SeniorShareLimit = Constraint(rule=senior_share_limit)

# Symmetry breaking: pack used slots to the front (u1 >= u2 >= ... >= uN)
def pack_used_slots(m, s):
    if s < MAX_SE_SLOTS:
        return m.se_slot_used[s] >= m.se_slot_used[s + 1]
    return Constraint.Skip
m.PackUsedSlots = Constraint(m.SE_SLOTS, rule=pack_used_slots)
#this was super intersting to learn about and really helped cut down on time to run
#since it would have to test all permiatations of having seniors,
#juniors, principals in all slots eventhough their slot position does not impact
#the validity of the solution we can eliminate these permieatations and cut down
#on time
# --------------------------
# Single Objective: M * headcount + total_cost (headcount dominates cost)
# --------------------------
max_total_cost = max(COST_BY_TYPE.values()) * MAX_SE_SLOTS  # in dollars
M = max_total_cost + 1

headcount = sum(m.se_slot_used[s] for s in m.SE_SLOTS)
total_cost = sum(m.cost_by_type[c] * m.se_slot_is_type[s, c] for s in m.SE_SLOTS for c in m.SE_TYPES)

m.MinimizeHeadcountThenCost = Objective(expr=M * headcount + total_cost, sense=minimize)
# --------------------------
# Solve (HiGHS)
# --------------------------
opt = SolverFactory('appsi_highs')
# HiGHS solves this to proven optimality in seconds; no gap setting needed
results = opt.solve(m, tee=False)
# --------------------------
# Report (whole $ + per-team table)
# --------------------------
opt_headcount = int(round(value(headcount)))
opt_cost = int(round(value(total_cost)))

print(f"Optimal headcount: {opt_headcount}")
print(f"Minimum total cost: ${opt_cost:,.0f}")
print("Solver used: HiGHS\n")

#SE coverage by SE
for s in m.SE_SLOTS:
    if value(m.se_slot_used[s]) > 0.5:
        if value(m.se_slot_is_type[s, 'J']) > 0.5:
            se_type = 'Junior'
        elif value(m.se_slot_is_type[s, 'S']) > 0.5:
            se_type = 'Senior'
        else:
            se_type = 'Principal'
        teams_covered = [t for t in m.TEAMS if value(m.slot_covers_team[s, t]) > 0.5]
        reps_assigned = [r for r in m.REPS if value(m.rep_assigned_to_slot[r, s]) > 0.5]
        print(f"SE slot {s}: Level={se_type:<9}  Teams_Covered={teams_covered}, Reps={reps_assigned}")



# Helper: get SE title for a given slot
def _slot_title(s):
    if value(m.se_slot_is_type[s, 'J']) > 0.5: return 'Junior'
    if value(m.se_slot_is_type[s, 'S']) > 0.5: return 'Senior'
    if value(m.se_slot_is_type[s, 'P']) > 0.5: return 'Principal'
    return '-'

# Helper: find the slot that covers a given rep
def _assigned_slot_for_rep(r):
    for s in m.SE_SLOTS:
        if value(m.rep_assigned_to_slot[r, s]) > 0.5:
            return s
    return None

# Build header: Team | Rep 1 ... Rep 7
headers = ["Team"] + [f"Rep {j}" for j in range(1, REPS_PER_TEAM + 1)]

# Build rows: one per team; columns show the SE title assigned to each rep of that team
rows = []
for t in m.TEAMS:
    # Get this team's reps in the order they were created
    reps_of_t = REPS_OF_TEAM[t]  # length == REPS_PER_TEAM
    # Map each rep to its SE title
    titles = []
    for r in reps_of_t:
        s = _assigned_slot_for_rep(r)
        titles.append(_slot_title(s) if s is not None else "-")
    rows.append([str(t)] + titles)

# Pretty print as fixed-width text table
col_widths = [max(len(h), *(len(row[i]) for row in rows)) for i, h in enumerate(headers)]
fmt = "  ".join("{:" + str(w) + "}" for w in col_widths)

print("\nAssignment Table (Teams x Reps → SE Title)\n")
print(fmt.format(*headers))
print(fmt.format(*["-" * w for w in col_widths]))
for row in rows:
    print(fmt.format(*row))


