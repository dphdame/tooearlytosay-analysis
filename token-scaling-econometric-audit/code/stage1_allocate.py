#!/usr/bin/env python3
"""Freeze the mechanic x packet x author x closure allocation before any baseline exists."""
import json, os, random

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
OUT = os.path.join(ROOT, "data", "key_vault", "mutation_allocation.json")
SEED = 20261101
K = dict(P01=3, P02=3, P03=4, P04=2, P05=4, P06=2, P07=3, P08=2, P09=4, P10=3,
         P11=4, P12=2, P13=3, P14=2, P15=4)
SLICES = {"S1": {"A1", "A3"}, "S2": {"A2", "A4"}, "S3": {"A1", "A2"}, "S4": {"A3", "A4"}}
# (mutated artifact, witness artifact) options per mechanic.
MECH = {
    "prose_table_number": [("A1", "A1"), ("A2", "A2")],
    "sign_reversal": [("A2", "A2")],
    "denominator_or_n": [("A1", "A2"), ("A1", "A1")],
    "weight_or_scale": [("A4", "A2"), ("A3", "A1")],
    "se_type": [("A4", "A2")],
    "column_mapping": [("A4", "A2"), ("A3", "A1")],
    "filter_operator": [("A3", "A1")],
    "rhs_variable": [("A4", "A2")],
    "script_handoff": [("A4", "A3")],
}
# Claude authors 3 of the first four mechanics and 2 of the other five: 12 + 10 = 22.
CLAUDE_N = {m: (3 if i < 4 else 2) for i, m in enumerate(MECH)}


def findable(mut, wit):
    return sorted(s for s, arts in SLICES.items() if mut in arts and wit in arts)


def valid(rows):
    empty = sum(1 for s in SLICES if not any(s in r["findable_slices"] for r in rows))
    if empty < 1:
        return False
    for s in SLICES:
        if sum(1 for r in rows if r["findable_slices"] == [s]) > 2:
            return False
    return len({r["mechanic"] for r in rows}) == len(rows)


def draw(rng):
    pool = [m for m in MECH for _ in range(5)]
    rng.shuffle(pool)
    out, i = [], 0
    for p, k in K.items():
        for m in pool[i:i + k]:
            mut, wit = rng.choice(MECH[m])
            fs = findable(mut, wit)
            out.append(dict(packet=p, mechanic=m, mutated_artifact=mut, witness_artifact=wit,
                            findable_slices=fs, slice_span="single_slice" if len(fs) == 1 else "multi_slice"))
        if not valid(out[i:i + k]):
            return None
        i += k
    return out


def authors(rows, rng):
    left = dict(CLAUDE_N)
    idx = list(range(len(rows)))
    rng.shuffle(idx)
    per = {p: 0 for p in K}
    for j in idx:
        r = rows[j]
        if left[r["mechanic"]] > 0 and per[r["packet"]] < (K[r["packet"]] + 1) // 2:
            r["author_family"] = "claude"
            left[r["mechanic"]] -= 1
            per[r["packet"]] += 1
        else:
            r["author_family"] = "codex"
    ok = all(v == 0 for v in left.values()) and all(per[p] >= K[p] // 2 for p in K)
    return ok


rng = random.Random(SEED)
for attempt in range(2_000_000):
    rows = draw(rng)
    if rows and authors(rows, rng):
        break
else:
    raise SystemExit("no allocation found")
for n, r in enumerate(rows, 1):
    r["flaw_id"] = f"F{n:02d}"
json.dump({"seed": SEED, "attempt": attempt, "rows": rows}, open(OUT, "w"), indent=1)
os.chmod(OUT, 0o600)

from collections import Counter
print("attempt", attempt, Counter(r["author_family"] for r in rows), Counter(r["slice_span"] for r in rows))
print(Counter((r["mechanic"], r["author_family"]) for r in rows))
print({p: [r["author_family"][:2] for r in rows if r["packet"] == p] for p in K})
print(Counter(tuple(r["findable_slices"]) for r in rows))
