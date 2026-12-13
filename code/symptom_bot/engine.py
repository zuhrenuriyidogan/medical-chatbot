"""Decision-support engine: forward chaining, Bayesian scoring, information-gain
question selection and goal-driven (backward-chaining style) safety follow-ups."""
from __future__ import annotations

import math
from dataclasses import dataclass, field

from .kb import (AREAS, AREA_BY_ID, EPS, LEVELS, RULES, SYMPTOM_BY_ID, SYMPTOMS, rank)


# ----------------------------------------------------------------------------- #
# Patient context
# ----------------------------------------------------------------------------- #
@dataclass
class Patient:
    present: set = field(default_factory=set)   # symptom ids reported
    absent: set = field(default_factory=set)    # symptom ids denied
    age: float | None = None
    duration_days: float | None = None
    severity: int | None = None                 # 1..10 overall discomfort

    def context_facts(self) -> set:
        f = set()
        if self.age is not None and (self.age >= 65 or self.age < 2):
            f.add("age_high_risk")
        if self.severity is not None and self.severity >= 8:
            f.add("severe_pain")
        for d, name in ((3, "duration_ge_3d"), (7, "duration_ge_7d"), (14, "duration_ge_14d")):
            if self.duration_days is not None and self.duration_days >= d:
                f.add(name)
        return f


# ----------------------------------------------------------------------------- #
# 1. Production rules with forward chaining
# ----------------------------------------------------------------------------- #
def forward_chain(patient: Patient):
    """Fire rules until no new fact can be derived.  Returns (facts, fired_rules)."""
    facts = set(patient.present) | patient.context_facts()
    fired: list = []
    changed = True
    while changed:
        changed = False
        for rule in RULES:
            if rule in fired or not rule.matches(facts):
                continue
            fired.append(rule)
            if rule.derives and rule.derives not in facts:
                facts.add(rule.derives)
                changed = True
    return facts, fired


# ----------------------------------------------------------------------------- #
# 2. Bayesian scoring over areas of care (naive Bayes, Bayes' theorem)
# ----------------------------------------------------------------------------- #
def posterior(patient: Patient, present=None, absent=None) -> dict:
    present = patient.present if present is None else present
    absent = patient.absent if absent is None else absent
    total = sum(a.prior for a in AREAS)
    logp = {}
    for a in AREAS:
        lp = math.log(a.prior / total)
        for s in present:
            lp += math.log(min(.99, max(.01, a.likelihood.get(s, EPS))))
        for s in absent:
            lp += math.log(1 - min(.99, max(.01, a.likelihood.get(s, EPS))))
        logp[a.id] = lp
    m = max(logp.values())
    w = {k: math.exp(v - m) for k, v in logp.items()}
    z = sum(w.values())
    return {k: v / z for k, v in w.items()}


def entropy(dist: dict) -> float:
    return -sum(p * math.log2(p) for p in dist.values() if p > 0)


def information_gain(patient: Patient, sid: str) -> float:
    """Expected reduction in entropy (bits) from asking about symptom `sid`."""
    post = posterior(patient)
    p_yes = sum(post[a.id] * min(.99, max(.01, a.likelihood.get(sid, EPS))) for a in AREAS)
    h0 = entropy(post)
    post_yes = posterior(patient, present=patient.present | {sid})
    post_no = posterior(patient, absent=patient.absent | {sid})
    return h0 - (p_yes * entropy(post_yes) + (1 - p_yes) * entropy(post_no))


def best_information_question(patient: Patient, exclude=()):
    best, best_ig = None, 0.0
    for s in SYMPTOMS:
        if s.safety or s.id in patient.present or s.id in patient.absent or s.id in exclude:
            continue
        ig = information_gain(patient, s.id)
        if ig > best_ig:
            best, best_ig = s.id, ig
    return best, best_ig


# ----------------------------------------------------------------------------- #
# 3. Goal-driven follow-ups (backward chaining): which one missing fact would make
#    an urgent / emergency rule fire?
# ----------------------------------------------------------------------------- #
def safety_followups(patient: Patient) -> list:
    known = patient.present | patient.absent
    facts = set(patient.present) | patient.context_facts()
    out: list = []
    for rule in sorted(RULES, key=lambda r: -rank(r.level) if r.level else 0):
        if not rule.level or rank(rule.level) < rank("URGENT"):
            continue
        if any(f in patient.absent for f in rule.all):
            continue
        if rule.any and all(f in patient.absent for f in rule.any):
            continue
        missing = [f for f in rule.all if f not in facts]
        any_met = bool(rule.any) and any(f in facts for f in rule.any)
        satisfied = len(rule.all) - len(missing) + (1 if any_met else 0)
        if satisfied < 1:   # nothing in this rule is true yet -> not a goal worth pursuing
            continue
        askable = lambda f: f in SYMPTOM_BY_ID and f not in known
        if len(missing) == 1 and askable(missing[0]) and (not rule.any or any(f in facts for f in rule.any)):
            out.append(missing[0])
        elif not missing and rule.any and not any(f in facts for f in rule.any):
            out.extend(f for f in rule.any if askable(f))
    seen, uniq = set(), []
    for f in out:
        if f not in seen:
            seen.add(f)
            uniq.append(f)
    return uniq


# ----------------------------------------------------------------------------- #
# 4. Final assessment
# ----------------------------------------------------------------------------- #
@dataclass
class Assessment:
    level: str
    fired: list
    posterior: dict
    top_areas: list          # [(Area, prob)]
    area_driven_level: str
    rule_driven_level: str
    low_confidence: bool


AREA_THRESHOLD = 0.25


def assess(patient: Patient) -> Assessment:
    facts, fired = forward_chain(patient)
    rule_level = "ROUTINE"
    for r in fired:
        if r.level and rank(r.level) > rank(rule_level):
            rule_level = r.level
    post = posterior(patient)
    ranked = sorted(((AREA_BY_ID[k], v) for k, v in post.items()), key=lambda x: -x[1])
    area_level = "ROUTINE"
    for a, p in ranked:
        if p >= AREA_THRESHOLD and rank(a.base_level) > rank(area_level):
            area_level = a.base_level
    level = LEVELS[max(rank(rule_level), rank(area_level))]
    low_conf = (not patient.present) or ranked[0][0].id == "other"
    if low_conf and rank(level) < rank("SOON"):
        level = "SOON"  # unclear picture: let a clinician look at it
    return Assessment(level, fired, post, ranked[:3], area_level, rule_level, low_conf)
