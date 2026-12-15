"""Conversation manager (finite-state machine) shared by the CLI and the web UI."""
from __future__ import annotations

import copy
import re
import uuid

from . import nlu
from .engine import Assessment, Patient, assess, best_information_question, posterior, safety_followups
from .kb import AREA_BY_ID, CONTEXT_SCREENS, EMERGENCY_NUMBER, SYMPTOM_BY_ID

DISCLAIMER = ("I am an information and navigation tool. I do NOT diagnose and I do not replace a doctor. "
              f"If this is an emergency, call {EMERGENCY_NUMBER} now.")

SAFETY_ITEMS = [  # (menu number, symptom ids it sets)
    (1, ["severe_breathing"], "Severe trouble breathing"),
    (2, ["chest_pain"], "Chest pain or pressure"),
    (3, ["stroke_signs"], "Face drooping, weakness/numbness on one side, or slurred speech"),
    (4, ["fainting"], "Fainting or nearly fainting"),
    (5, ["confusion"], "New confusion or not making sense"),
    (6, ["severe_bleeding"], "Heavy bleeding that will not stop"),
]

# Varied, deterministic wording (rotated by a counter, not random, so evaluation runs stay reproducible).
ACKS = ["Got it.", "Okay, noted.", "Thanks.", "Understood.", "Alright."]
PAIN = {"headache", "abdominal_pain", "back_pain", "joint_pain", "ear_pain", "sore_throat", "muscle_pain",
        "painful_urination", "rlq_pain", "chest_pain"}
GI = {"nausea", "vomiting", "diarrhea"}
MOOD = {"low_mood", "insomnia"}


def empathy(present: set) -> str:
    if present & MOOD:
        return "Thank you for sharing that. It is not always easy to talk about how you feel."
    if present & PAIN:
        return "I am sorry you are dealing with this pain."
    if "fever" in present:
        return "Sorry to hear that, a fever can be really draining."
    if present & GI:
        return "That sounds really unpleasant, sorry you are going through it."
    return "Thank you for explaining."


MAX_FOLLOWUPS = 10
MIN_IG_BITS = 0.03
CONFIDENT_POSTERIOR = 0.75

LEVEL_TEXT = {
    "EMERGENCY": ("EMERGENCY", f"Call {EMERGENCY_NUMBER} or go to the nearest emergency department NOW. "
                  "Do not drive yourself; if you are alone, ask someone nearby to stay with you."),
    "URGENT": ("URGENT - be seen today", "Arrange to be seen TODAY: an urgent-care clinic, a same-day doctor "
               f"appointment or the emergency department. Call {EMERGENCY_NUMBER} if you get worse "
               "(for example worse pain, trouble breathing, fainting or confusion)."),
    "SOON": ("SOON - see a doctor within 1-3 days", "Book an appointment with a family physician within the "
             "next 1-3 days. Go to urgent care sooner if you get worse."),
    "ROUTINE": ("ROUTINE - self-care and routine visit", "This looks suitable for self-care at home (rest, "
                "fluids, simple symptom relief as per the package leaflet). Book a routine family-physician "
                "visit if it does not improve in about a week or gets worse."),
}


class Session:
    def __init__(self):
        self.id = uuid.uuid4().hex[:8]
        self.reset()

    # ------------------------------------------------------------------ setup
    def reset(self):
        self.p = Patient()
        self.state = "complaint"
        self.complaint = ""
        self.pending: str | None = None
        self.asked: set = set()
        self.followups = 0
        self.retries = 0
        self.clarify_num: str | None = None   # a number we could not interpret, waiting for confirmation
        self.clarify_next = "age"              # where to go after the number is cleared up
        self.assessment: Assessment | None = None
        self.last_level: str | None = None

    def greeting(self) -> list:
        return [
            "Hello! I am a symptom-checking assistant. " + DISCLAIMER,
            "I will ask a few questions and then suggest what kind of care to look for. "
            "Nothing you type is stored or sent anywhere.",
            "In your own words: what is bothering you? (e.g. 'sore throat and cough since 2 days')",
        ]

    # ------------------------------------------------------------- main entry
    def handle(self, text: str) -> list:
        text = (text or "").strip()
        low = nlu.normalize(text)
        if low in {"restart", "reset", "start over"}:
            self.reset()
            return self.greeting()
        if not text:
            return ["Please type something, or 'restart' to begin again."]
        if self.state == "done_offer":
            return self._on_done_offer(low)

        # Free text can always reveal a red flag, whatever the current question is.
        extracted = nlu.extract_symptoms(text)
        if self.state not in ("age", "duration", "severity", "clarify_number"):
            self._absorb(extracted)
        else:
            # While a number is being asked for, newly reported symptoms are only taken in
            # if together with what we know they make an emergency.
            alarm = {sid: v for sid, v in extracted.items() if v}
            if alarm:
                trial = copy.deepcopy(self.p)
                self.p, saved = trial, self.p
                self._absorb(alarm)
                if self._emergency_now():
                    return self._finish()
                self.p = saved
        if "self_harm" in self.p.present:
            return self._finish()

        handler = getattr(self, f"_on_{self.state}")
        return handler(text, extracted)

    # --------------------------------------------------------------- helpers
    def _absorb(self, extracted: dict, skip=()):
        for sid, val in extracted.items():
            if sid in skip:
                continue
            (self.p.present if val else self.p.absent).add(sid)
            (self.p.absent if val else self.p.present).discard(sid)

    def _emergency_now(self) -> bool:
        a = assess(self.p)
        return a.rule_driven_level == "EMERGENCY"

    # ----------------------------------------------------------------- states
    def _on_complaint(self, text, extracted):
        self.complaint += (" " if self.complaint else "") + text
        d = nlu.parse_duration_days(text)
        if d is not None:
            self.p.duration_days = d
        age = nlu.parse_stated_age(text)
        if age is not None:
            self.p.age = age
        if not self.p.present:
            self.retries += 1
            if self.retries < 3:
                return ["I could not pick out a specific symptom. Could you describe it with a few words, "
                        "for example 'headache and nausea' or 'burning when I urinate'?"]
        if self._emergency_now():
            return self._finish()
        self.retries = 0
        recognised = ", ".join(SYMPTOM_BY_ID[s].label for s in sorted(self.p.present)) or "nothing specific yet"
        msgs = [f"{empathy(self.p.present)} I understood: {recognised}."]
        stray = nlu.unexplained_numbers(text)
        if stray and self.p.duration_days is None:
            return msgs + self._ask_number(stray[0], then="age")
        return msgs + self._after_complaint()

    def _after_complaint(self):
        if self.p.age is not None:   # already said, e.g. 'I am 34 years old with a headache'
            return self._ask_safety()
        self.state = "age"
        return ["How old are you? (years; for a baby you can say '8 months')"]

    # ---- a number we could not interpret: ask instead of silently dropping it
    def _ask_number(self, num, then):
        self.clarify_num, self.clarify_next, self.state = num, then, "clarify_number"
        return [f'You wrote "{num}". Do you mean you have had these symptoms for {num} days? (yes / no)']

    def _on_clarify_number(self, text, extracted):
        num, nxt = self.clarify_num, self.clarify_next
        d = nlu.parse_duration_days(text)          # they may simply rephrase: '10 hours'
        yn = None if d is not None else (False if nlu.is_unsure(text) else nlu.parse_yes_no(text))
        if d is None and yn is True:
            d = float(num)
        if d is None and yn is None:
            return [f"{nlu.describe_unclear(text)} Have you had the symptoms for {num} days? (yes / no)"]
        self.clarify_num = None
        if d is not None:
            self.p.duration_days = d
            return ["Thanks, noted."] + (self._after_complaint() if nxt == "age" else self._ask_severity())
        if nxt == "age":
            return ["Okay, I will leave that number out."] + self._after_complaint()
        self.state = "duration"
        return ["Okay. How long then? Please include a unit, for example '5 hours', '10 days' or '2 weeks'."]

    def _on_age(self, text, extracted):
        age = nlu.parse_age_years(text)
        if age is None:
            return [f"{nlu.describe_unclear(text)} Please tell me the age as a number between 0 and 120, "
                    "for example 34 (or '8 months' for a baby)."]
        self.p.age = age
        return self._ask_safety()

    def _ask_safety(self):
        self.state = "safety"
        menu = "\n".join(f"  {n}. {label}" for n, _, label in SAFETY_ITEMS)
        return ["Before we go on, do any of these apply to you RIGHT NOW?\n" + menu +
                "\nReply with the numbers that apply (e.g. '2 and 3'), or 'none'."]

    def _on_safety(self, text, extracted):
        nums = nlu.parse_number_list(text, 1, len(SAFETY_ITEMS))
        yn = nlu.parse_yes_no(text)
        bad = [n for n in re.findall(r"\d+", text) if not 1 <= int(n) <= len(SAFETY_ITEMS)]
        if bad:  # '7' or '12' must not be read as 'none of these'
            return [f'There is no option "{bad[0]}". Please reply with numbers from 1 to {len(SAFETY_ITEMS)}, '
                    "or 'none'."]
        if nums is not None:
            for n, ids, _ in SAFETY_ITEMS:
                for sid in ids:
                    if n in nums:
                        self.p.present.add(sid)
                        self.p.absent.discard(sid)
                    elif sid not in self.p.present:
                        self.p.absent.add(sid)
        elif yn is False and not extracted:
            for _, ids, _l in SAFETY_ITEMS:
                self.p.absent.update(s for s in ids if s not in self.p.present)
        elif not extracted:
            return [f"{nlu.describe_unclear(text)} Please reply with the numbers that apply (1-6), or 'none'."]
        if self._emergency_now():
            return self._finish()
        self.state = "duration"
        if self.p.duration_days is not None:
            return self._ask_severity()
        return ["How long have you had these symptoms? (e.g. '2 days', '3 weeks', 'since this morning')"]

    def _on_duration(self, text, extracted):
        d = nlu.parse_duration_days(text)
        if d is not None:
            self.p.duration_days = d
            return ["Thanks."] + self._ask_severity()
        if nlu.is_unsure(text):  # an explicit 'not sure' is accepted; gibberish never is
            return ["No problem, we can do without it."] + self._ask_severity()
        nums = nlu.unexplained_numbers(text)
        if nums and re.fullmatch(r"[\d\s.]+", text.strip()):   # a bare number: ask which unit
            self.clarify_num, self.clarify_next, self.state = nums[0], "severity", "clarify_number"
            return [f'Do you mean {nums[0]} days? (yes / no)  You can also write it with a unit, '
                    f"for example '{nums[0]} hours'."]
        return [f"{nlu.describe_unclear(text)} How long have you had the symptoms, roughly? "
                "(for example '2 days' or '5 hours', or say 'not sure')"]

    def _ask_severity(self):
        self.state = "severity"
        return ["On a scale of 1 to 10, how bad is it overall? (1 = barely noticeable, 10 = worst imaginable)"]

    def _on_severity(self, text, extracted):
        sev = nlu.parse_severity(text)
        if sev is None:
            why = nlu.describe_unclear(text)
            if re.fullmatch(r"[\d\s.,]+", text.strip()):
                why = f'"{text.strip()}" is outside the scale.'
            return [f"{why} Please give a number from 1 to 10 (or 'mild', 'moderate', 'severe')."]
        self.p.severity = sev
        self.state = "followup"
        msgs = self._next_question()
        if self.state == "followup":
            lead = "That sounds hard, I am sorry. " if sev >= 8 else "Thank you. "
            msgs[0] = lead + "A few short questions now. " + msgs[0]
        return msgs

    def _on_followup(self, text, extracted):
        sid = self.pending
        if sid:
            unsure = nlu.is_unsure(text)          # before yes/no: 'no idea' is not a 'no'
            yn = None if unsure else nlu.parse_yes_no(text)
            if yn is None and not unsure:
                yn = extracted.get(sid)
            if yn is None and not unsure:
                # Never accept gibberish or stray numbers as an answer: ask again, saying why.
                self.retries += 1
                hint = "You can also say 'not sure'. " if self.retries >= 2 else ""
                return [f"{nlu.describe_unclear(text)} Please answer yes or no. {hint}"
                        f"{SYMPTOM_BY_ID[sid].question} (yes / no)"]
            self.asked.add(sid)
            if not unsure:
                (self.p.present if yn else self.p.absent).add(sid)
                (self.p.absent if yn else self.p.present).discard(sid)
            self.retries = 0
            self.followups += 1
            ack = "Okay, I will leave that one out." if unsure else ACKS[self.followups % len(ACKS)]
        if self._emergency_now():
            return self._finish()
        msgs = self._next_question()
        if sid and self.state == "followup":
            msgs[0] = f"{ack} {msgs[0]}"
        return msgs

    # ----------------------------------------------------------- questioning
    def _next_question(self):
        if self.followups < MAX_FOLLOWUPS:
            # 0) context-triggered red-flag screens (data-driven in kb.CONTEXT_SCREENS)
            for trigger in sorted(self.p.present):
                for sid in CONTEXT_SCREENS.get(trigger, []):
                    if sid not in self.asked and sid not in self.p.present and sid not in self.p.absent:
                        return self._ask(sid)
            # 1) goal-driven safety follow-ups (backward chaining)
            for sid in safety_followups(self.p):
                if sid not in self.asked:
                    return self._ask(sid)
            # 2) information-gain question
            post_top = max(posterior(self.p).values())
            if not (post_top >= CONFIDENT_POSTERIOR and self.followups >= 2):
                sid, ig = best_information_question(self.p, exclude=self.asked)
                if sid and ig >= MIN_IG_BITS:
                    return self._ask(sid)
        return self._finish()

    def _ask(self, sid):
        self.pending = sid
        self.retries = 0
        return [SYMPTOM_BY_ID[sid].question + " (yes / no)"]

    # ---------------------------------------------------------------- result
    def _finish(self):
        self.state = "done"
        self.pending = None
        a = assess(self.p)
        self.assessment = a
        self.last_level = a.level
        title, advice = LEVEL_TEXT[a.level]
        msgs = [f"RESULT: {title}", advice]
        if "self_harm" in self.p.present:
            msgs.append("I am really sorry you are going through this. You deserve support right now. Please "
                        f"call {EMERGENCY_NUMBER} or go to the nearest emergency department, and tell someone you "
                        "trust where you are. If you can, do not stay alone.")
        fired = [r.reason for r in a.fired if r.level == a.level][:3]
        if fired and a.level != "ROUTINE":
            msgs.append("Why: " + "; ".join(fired) + ".")
        if a.level in ("SOON", "ROUTINE", "URGENT") and a.top_areas and not a.low_confidence:
            names = [f"{ar.name} ({p:.0%})" for ar, p in a.top_areas[:2] if ar.id != "other"]
            if names:
                msgs.append("Your answers fit best with: " + " / ".join(names) +
                            f". Useful specialist: {a.top_areas[0][0].service}. This is NOT a diagnosis.")
        elif a.low_confidence:
            msgs.append("Your symptoms do not clearly match a common pattern, so a doctor should look at them. "
                        "Start with a family physician.")
        if not (a.level in ("SOON", "ROUTINE", "URGENT") and a.top_areas and not a.low_confidence):
            msgs.append("This is guidance about where to go, not a diagnosis.")
        msgs.append("Would you like a short summary to show your doctor? (yes / no). "
                    "You can also type 'why' to see how I reached this, or 'restart'.")
        self.state = "done_offer"
        return msgs

    def _on_done_offer(self, low):
        if low == "why":
            return [self.explain()]
        yn = nlu.parse_yes_no(low)
        if yn is True:
            return [self.summary(), "Type 'restart' to check something else. Take care!"]
        if yn is False:
            return ["Okay. Take care! Type 'restart' to check something else."]
        return ["Type 'yes' for a summary, 'why' for the reasoning, or 'restart' to begin again."]

    # --------------------------------------------------- transparency outputs
    def explain(self) -> str:
        a = self.assessment
        lines = ["How I reached this result (decision trace):"]
        lines.append(f"- Urgency from rules: {a.rule_driven_level}; from likely care area: {a.area_driven_level}; "
                     f"final = the higher of the two.")
        if a.low_confidence:
            lines.append("- No common symptom pattern matched, so the level was raised to at least SOON as a safety step.")
        if a.fired:
            lines.append("- Rules that fired: " + "; ".join(f"{r.id}: {r.reason}" for r in a.fired))
        lines.append("- Bayesian pattern scores (prior x symptom likelihoods): " +
                     ", ".join(f"{ar.name} {p:.0%}" for ar, p in a.top_areas))
        return "\n".join(lines)

    def summary(self) -> str:
        a = self.assessment
        pos = ", ".join(SYMPTOM_BY_ID[s].label for s in sorted(self.p.present)) or "none recorded"
        neg = ", ".join(SYMPTOM_BY_ID[s].label for s in sorted(self.p.absent)) or "none recorded"
        dur = f"{self.p.duration_days:g} day(s)" if self.p.duration_days is not None else "not stated"
        age = f"{self.p.age:g}" if self.p.age is not None else "not stated"
        title, advice = LEVEL_TEXT[a.level]
        area = a.top_areas[0][0].service if a.top_areas and not a.low_confidence else "Family physician"
        return (
            "SUMMARY FOR YOUR DOCTOR (self-reported, generated by a triage chatbot - not a medical record)\n"
            f"S (Subjective): age {age}; complaint: \"{self.complaint}\"; reported: {pos}; denied: {neg}; "
            f"duration: {dur}; overall severity: {self.p.severity if self.p.severity is not None else 'n/a'}/10.\n"
            "O (Objective): not assessed - no examination or measurements.\n"
            f"A (Assessment): triage level {a.level}. This is not a diagnosis.\n"
            f"P (Plan): {advice} Suggested service: {area}."
        )
