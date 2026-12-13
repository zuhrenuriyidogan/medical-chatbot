"""Evaluate triage on the synthetic vignettes, (a) with full information and (b) through a simulated dialogue.
Run:  python -m symptom_bot.evaluate"""
from __future__ import annotations

import json
import os
import random
from collections import Counter

from .dialogue import Session
from .engine import Patient, assess
from .kb import LEVELS, SYMPTOM_BY_ID, rank
from .vignettes import V

SAFETY_MENU = {"severe_breathing": 1, "chest_pain": 2, "stroke_signs": 3, "fainting": 4, "confusion": 5,
               "severe_bleeding": 6}


def full_info(v):
    _, _, age, present, dur, sev, *_ = v
    p = Patient(present=set(present), absent={s for s in SYMPTOM_BY_ID if s not in present}, age=age,
                duration_days=dur, severity=sev)
    return assess(p)


def simulate(v):
    """A scripted 'patient' who answers truthfully from the vignette; returns (assessment, n_followups)."""
    _, _, age, present, dur, sev, *_ = v
    ordered = list(present)          # keep the vignette's own order (deterministic)
    present = set(present)
    s = Session()
    first = [x for x in ordered if not SYMPTOM_BY_ID[x].safety][:2] or ordered[:2]
    complaint = " and ".join(SYMPTOM_BY_ID[x].synonyms[0] for x in first)
    msgs = s.handle(complaint)
    for _ in range(40):
        if s.state == "done_offer":
            break
        if s.state == "complaint":
            reply = complaint
        elif s.state == "age":
            reply = f"{age * 12:g} months" if age < 2 else str(int(age))
        elif s.state == "safety":
            nums = sorted(n for k, n in SAFETY_MENU.items() if k in present)
            reply = " ".join(map(str, nums)) if nums else "none"
        elif s.state == "duration":
            reply = f"{dur} days"
        elif s.state == "severity":
            reply = str(sev)
        else:
            reply = "yes" if s.pending in present else "no"
        s.handle(reply)
    return s.assessment, s.followups


def main():
    rows = []
    for v in V:
        vid, desc, age, present, dur, sev, exp, exp_area = v
        a = full_info(v)
        d, nq = simulate(v)
        rows.append(dict(id=vid, desc=desc, expected=exp, full=a.level, dialogue=d.level, followups=nq,
                         area_expected=exp_area, area_top1=a.top_areas[0][0].id,
                         area_top3=[x.id for x, _ in a.top_areas]))
    n = len(rows)

    def metrics(key):
        exact = sum(r[key] == r["expected"] for r in rows)
        under = [r for r in rows if rank(r[key]) < rank(r["expected"])]
        over = [r for r in rows if rank(r[key]) > rank(r["expected"])]
        within1 = sum(abs(rank(r[key]) - rank(r["expected"])) <= 1 for r in rows)
        tp = sum(r["expected"] == "EMERGENCY" and r[key] == "EMERGENCY" for r in rows)
        fn = sum(r["expected"] == "EMERGENCY" and r[key] != "EMERGENCY" for r in rows)
        tn = sum(r["expected"] != "EMERGENCY" and r[key] != "EMERGENCY" for r in rows)
        fp = sum(r["expected"] != "EMERGENCY" and r[key] == "EMERGENCY" for r in rows)
        # "safe" = never lower than expected by 2+ levels and never missing an emergency
        return dict(exact=exact, exact_pct=round(100 * exact / n, 1), within_one=within1,
                    under_triaged=len(under), over_triaged=len(over),
                    emergency_sensitivity=round(tp / (tp + fn), 3), emergency_specificity=round(tn / (tn + fp), 3),
                    tp=tp, fn=fn, tn=tn, fp=fp,
                    under_cases=[r["id"] for r in under], over_cases=[r["id"] for r in over])

    # robustness: the patient mentions a random 2 of their symptoms first (30 draws per vignette)
    rng = random.Random(1)
    draws = under_draws = over_draws = 0
    bad = Counter()
    for v in V:
        for _ in range(30):
            order = list(v[3])
            rng.shuffle(order)
            a, _nq = simulate((v[0], v[1], v[2], order, v[4], v[5], v[6], v[7]))
            draws += 1
            if rank(a.level) < rank(v[6]):
                under_draws += 1
                bad[v[0]] += 1
            elif rank(a.level) > rank(v[6]):
                over_draws += 1
    robust = dict(draws=draws, under_triaged=under_draws, over_triaged=over_draws, under_by_vignette=dict(bad))

    graded = [r for r in rows if r["area_expected"]]
    area = dict(n=len(graded),
                top1=sum(r["area_top1"] == r["area_expected"] for r in graded),
                top3=sum(r["area_expected"] in r["area_top3"] for r in graded))
    cm = {e: Counter(r["full"] for r in rows if r["expected"] == e) for e in LEVELS}
    cmd = {e: Counter(r["dialogue"] for r in rows if r["expected"] == e) for e in LEVELS}
    out = dict(n_vignettes=n, full_information=metrics("full"), dialogue=metrics("dialogue"), area=area, robustness=robust,
               mean_followups=round(sum(r["followups"] for r in rows) / n, 2),
               max_followups=max(r["followups"] for r in rows),
               confusion_full={k: dict(v) for k, v in cm.items()},
               confusion_dialogue={k: dict(v) for k, v in cmd.items()}, rows=rows)
    os.makedirs("results", exist_ok=True)
    json.dump(out, open("results/evaluation.json", "w"), indent=1)
    print(json.dumps({k: v for k, v in out.items() if k not in ("rows",)}, indent=1))
    print("\nMismatches (expected -> full / dialogue):")
    for r in rows:
        if r["expected"] != r["full"] or r["expected"] != r["dialogue"]:
            print(f"  {r['id']} {r['desc'][:48]:48s} {r['expected']:9s} -> {r['full']:9s} / {r['dialogue']:9s}")


if __name__ == "__main__":
    main()
