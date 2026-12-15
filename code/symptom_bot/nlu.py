"""Tiny rule-based natural-language understanding: symptoms (with negation), yes/no,
age, duration and severity.  No external libraries or models are used, so no patient
text ever leaves the program."""
from __future__ import annotations

import re

from .kb import SYMPTOMS

NEGATIONS = {"no", "not", "without", "never", "denies", "none", "havent", "hasnt", "dont", "doesnt",
             "didnt", "free", "nor"}
CLAUSE_BREAK = re.compile(r"[.,;!?]|\bbut\b|\bhowever\b|\balthough\b")
WINDOW = 4  # words between a negation cue and the symptom

YES = {"yes", "y", "yeah", "yep", "yup", "sure", "correct", "true", "evet", "definitely", "ok", "okay"}
NO = {"no", "n", "nope", "nah", "none", "negative", "never", "hayir", "nothing"}


def normalize(text: str) -> str:
    t = text.lower().replace("’", "'").replace("`", "'")
    t = t.replace("'", "")
    return re.sub(r"\s+", " ", t).strip()


_PATTERNS = []
for _s in SYMPTOMS:
    for _syn in _s.synonyms:
        _PATTERNS.append((_s.id, re.compile(r"(?<!\w)" + re.escape(normalize(_syn)) + r"(?!\w)")))


def extract_symptoms(text: str) -> dict:
    """Return {symptom_id: True/False}; False means explicitly denied."""
    t = normalize(text)
    pos, neg = set(), set()
    for sid, pat in _PATTERNS:
        for m in pat.finditer(t):
            clause = CLAUSE_BREAK.split(t[: m.start()])[-1]  # only the current clause
            words = re.findall(r"[a-z]+", clause)[-WINDOW:]
            (neg if any(w in NEGATIONS for w in words) else pos).add(sid)
    # a positive mention elsewhere in the text wins over a negated one
    return {**{s: False for s in neg - pos}, **{s: True for s in pos}}


def parse_yes_no(text: str):
    """True / False / None (unclear).  A negation is always checked before a 'yes' reading."""
    words = re.findall(r"[a-z]+", normalize(text))
    if not words:
        return None
    if words[0] in YES:
        return True
    if words[0] in NO or (words[0] == "not" and len(words) > 1 and words[1] in {"really", "at"}):
        return False
    if words[0] in {"i", "we"} and len(words) > 1:
        if any(w in NEGATIONS for w in words[1:4]):   # 'I do not', 'I do not have a fever', 'I dont'
            return False
        if words[1] in {"do", "have"}:
            return True
    return None


_NUMWORDS = {"a": 1, "an": 1, "one": 1, "two": 2, "three": 3, "four": 4, "five": 5, "six": 6, "seven": 7,
             "eight": 8, "nine": 9, "ten": 10, "couple": 2, "few": 3, "several": 4}
_UNIT_DAYS = {"minute": 1 / 1440, "hour": 1 / 24, "hr": 1 / 24, "day": 1, "week": 7, "month": 30, "year": 365}


_STATED_AGE = re.compile(r"\b(\d{1,3})\s*(?:years?|yrs?)\s*old\b|\b(\d{1,3})\s*yo\b|\bage\s*(\d{1,3})\b")
_DURATION_NUM = re.compile(r"\d+(?:\.\d+)?\s*(?:minute|hour|hr|day|week|month|year)s?")
UNSURE = {"dont know", "do not know", "not sure", "unsure", "idk", "no idea", "maybe", "skip", "i dont know"}


def parse_stated_age(text: str):
    """An age mentioned in free text ('I am 34 years old', '34yo'), or None."""
    m = _STATED_AGE.search(normalize(text))
    if not m:
        return None
    v = int(next(g for g in m.groups() if g))
    return float(v) if v <= 120 else None


def unexplained_numbers(text: str) -> list:
    """Numbers in free text that are neither a duration ('3 days') nor an age ('34 years old')."""
    t = _DURATION_NUM.sub(" ", _STATED_AGE.sub(" ", normalize(text)))
    return re.findall(r"\d+(?:\.\d+)?", t)


def is_unsure(text: str) -> bool:
    t = " ".join(re.findall(r"[a-z]+", normalize(text)))
    return t in UNSURE


def describe_unclear(text: str) -> str:
    """A short, specific reason why an answer could not be used."""
    t = text.strip()
    if not re.search(r"[A-Za-z0-9]", t):
        return "I could not read that."
    if re.fullmatch(r"[\d\s.,]+", t):
        return f'You wrote "{t}", which is a number.'
    return "Sorry, I did not catch that."


def parse_duration_days(text: str):
    """Return duration in days or None."""
    t = _STATED_AGE.sub(" ", normalize(text))  # '34 years old' is an age, not a duration
    m = re.search(r"(?<![-\d.])(\d+(?:\.\d+)?)\s*(minute|hour|hr|day|week|month|year)s?", t)
    if m:
        return float(m.group(1)) * _UNIT_DAYS[m.group(2)]
    m = re.search(r"\b(a|an|one|two|three|four|five|six|seven|eight|nine|ten|couple of|few|several)\s+"
                  r"(minute|hour|day|week|month|year)s?", t)
    if m:
        key = m.group(1).replace(" of", "")
        return _NUMWORDS.get(key, 1) * _UNIT_DAYS[m.group(2)]
    if "yesterday" in t:
        return 1.0
    if any(k in t for k in ("today", "this morning", "tonight", "just now", "since morning", "an hour")):
        return 0.3
    if "last week" in t:
        return 7.0
    return None


_AGE_FILLER = {"i", "am", "im", "its", "it", "is", "my", "age", "aged", "about", "around", "roughly", "years",
               "year", "yrs", "yr", "old", "yo", "a", "the", "of", "and", "female", "male", "woman", "man",
               "girl", "boy", "lady", "guy"}
_NUM_FILLER = {"i", "would", "say", "its", "it", "is", "about", "around", "like", "maybe", "roughly", "a",
               "an", "the", "of", "out", "pain", "overall", "probably"}


def _rest(t: str, fillers: set) -> str:
    """What is left of the answer after filler words are dropped (so 'asdf 5' stays 'asdf 5')."""
    t = re.sub(r"\bout of 10\b|/\s*10\b", " ", t)
    return " ".join(w for w in t.split() if w not in fillers)


def parse_age_years(text: str):
    rest = _rest(normalize(text), _AGE_FILLER)
    m = re.fullmatch(r"(\d+(?:\.\d+)?) ?(month|months|mo)", rest)
    if m:
        return float(m.group(1)) / 12
    m = re.fullmatch(r"(\d+(?:\.\d+)?) ?(weeks?|wk|days?)", rest)  # newborns: '3 weeks', '10 days old'
    if m:
        return float(m.group(1)) * (7 if m.group(2).startswith("w") else 1) / 365
    m = re.fullmatch(r"\d{1,3}(?:\.\d+)?", rest)
    if m:
        v = float(rest)
        if 0 <= v <= 120:
            return v
    return None


_SEV_WORDS = {"unbearable": 10, "worst": 10, "excruciating": 10, "severe": 8, "terrible": 9, "bad": 7,
              "moderate": 5, "medium": 5, "mild": 3, "slight": 2, "barely": 1}


def parse_severity(text: str):
    t = normalize(text)
    rest = _rest(t, _NUM_FILLER)
    if re.fullmatch(r"\d+", rest):
        v = int(rest)
        return v if 1 <= v <= 10 else None
    if re.search(r"\d", t):          # other digits mixed with text, '-1', '1.5': not a valid answer
        return None
    for w, v in _SEV_WORDS.items():
        if re.search(r"\b" + w, t):
            return v
    return None


def parse_number_list(text: str, lo: int = 1, hi: int = 5):
    """'1 and 3' -> {1, 3}; returns None unless the text is only numbers and separators."""
    t = normalize(text)
    if not re.fullmatch(r"[\d\s,;&/]*(?:and[\d\s,;&/]*)*", t) or not re.search(r"\d", t):
        return None
    return {int(n) for n in re.findall(r"\d+", t) if lo <= int(n) <= hi}
