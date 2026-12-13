"""Knowledge base for the symptom-triage chatbot.

IMPORTANT: every number in this file (priors, likelihoods) is an *illustrative,
team-authored* estimate used to demonstrate the techniques from the course
(Bayes' theorem, production rules, forward/backward chaining).  They are NOT
clinically validated.  The bot is a triage/navigation aid, never a diagnostic tool.
"""
from __future__ import annotations

from dataclasses import dataclass

EMERGENCY_NUMBER = "112"  # Türkiye / EU emergency number; change for other countries

LEVELS = ["ROUTINE", "SOON", "URGENT", "EMERGENCY"]  # index = severity rank


def rank(level: str) -> int:
    return LEVELS.index(level)


# --------------------------------------------------------------------------- #
# Symptoms ("findings").  Internal ids only; a production system would bind each
# one to SNOMED CT / MEDCIN / LOINC codes (terminology binding, see report).
# --------------------------------------------------------------------------- #
@dataclass(frozen=True)
class Symptom:
    id: str
    label: str
    question: str
    synonyms: tuple
    safety: bool = False  # safety-critical findings are never chosen by information gain


def S(id, label, question, synonyms, safety=False):
    return Symptom(id, label, question, tuple(synonyms), safety)


SYMPTOMS = [
    S("fever", "fever", "Do you have a fever or chills?",
      ["fever", "feverish", "high temperature", "chills", "temperature"]),
    S("cough", "cough", "Do you have a cough?", ["cough", "coughing"]),
    S("sore_throat", "sore throat", "Do you have a sore throat?",
      ["sore throat", "throat pain", "painful throat", "scratchy throat"]),
    S("runny_nose", "runny or blocked nose", "Do you have a runny or blocked nose?",
      ["runny nose", "blocked nose", "stuffy nose", "congestion", "nasal congestion", "sneezing"]),
    S("loss_smell", "loss of smell or taste", "Have you lost your sense of smell or taste?",
      ["loss of smell", "lost my sense of smell", "cant smell", "cannot smell", "loss of taste", "cant taste"]),
    S("fatigue", "fatigue", "Do you feel unusually tired or run down?",
      ["tired", "fatigue", "exhausted", "worn out", "low energy"]),
    S("shortness_of_breath", "shortness of breath", "Are you short of breath, even with light activity?",
      ["shortness of breath", "short of breath", "breathless", "difficulty breathing",
       "trouble breathing", "hard to breathe", "out of breath"]),
    S("severe_breathing", "severe difficulty breathing", "Are you struggling to breathe or unable to speak full sentences?",
      ["cant breathe", "cannot breathe", "struggling to breathe", "gasping", "cant speak full sentences",
       "severe difficulty breathing", "severe shortness of breath"], safety=True),
    S("wheezing", "wheezing", "Do you hear a whistling or wheezing sound when you breathe?",
      ["wheezing", "wheeze", "whistling sound when breathing"]),
    S("chest_pain", "chest pain or pressure", "Do you have chest pain, pressure or tightness?",
      ["chest pain", "chest pressure", "chest tightness", "tightness in my chest", "pain in my chest",
       "pressure in my chest", "chest hurts"], safety=True),
    S("chest_pain_radiating", "pain spreading to the arm, jaw or back",
      "Does the pain spread to your arm, jaw, neck or back?",
      ["pain in my left arm", "spreads to my arm", "spreading to my arm", "pain in my jaw", "jaw pain",
       "radiating", "arm pain", "pain going down my arm", "arm hurts", "left arm", "jaw hurts"]),
    S("sweating", "cold sweats", "Are you breaking out in cold sweats?",
      ["cold sweat", "cold sweats", "sweating", "sweaty", "sweating a lot", "sweating heavily", "drenched in sweat"]),
    S("palpitations", "palpitations", "Do you feel your heart racing, pounding or skipping beats?",
      ["palpitations", "heart racing", "racing heart", "fast heartbeat", "heart pounding",
       "irregular heartbeat", "heart fluttering", "heart is pounding"]),
    S("fainting", "fainting", "Have you fainted or nearly fainted?",
      ["fainted", "fainting", "passed out", "blacked out", "lost consciousness", "syncope"], safety=True),
    S("dizziness", "dizziness", "Do you feel dizzy or lightheaded?",
      ["dizzy", "dizziness", "lightheaded", "light-headed", "vertigo", "room spinning"]),
    S("headache", "headache", "Do you have a headache?",
      ["headache", "head ache", "head hurts", "migraine", "pain in my head"]),
    S("severe_sudden_headache", "sudden, severe headache",
      "Did the headache come on suddenly and is it the worst you have ever had?",
      ["worst headache of my life", "worst headache ever", "thunderclap", "sudden severe headache",
       "sudden terrible headache"], safety=True),
    S("stiff_neck", "stiff neck", "Is your neck stiff, so that bending your head forward is painful?",
      ["stiff neck", "neck stiffness", "neck is stiff"], safety=True),
    S("light_sensitivity", "sensitivity to light", "Does bright light bother your eyes?",
      ["sensitive to light", "light sensitivity", "photophobia", "light hurts my eyes", "bright light bothers"]),
    S("nausea", "nausea", "Do you feel nauseous?", ["nausea", "nauseous", "feel sick", "queasy"]),
    S("vomiting", "vomiting", "Have you been vomiting?", ["vomit", "vomiting", "threw up", "throwing up"]),
    S("diarrhea", "diarrhea", "Do you have diarrhea or loose stools?",
      ["diarrhea", "diarrhoea", "loose stools", "watery stools"]),
    S("abdominal_pain", "abdominal pain", "Do you have stomach or abdominal pain or cramps?",
      ["stomach pain", "abdominal pain", "belly pain", "stomach ache", "stomachache", "tummy ache",
       "pain in my stomach", "stomach cramps", "abdominal cramps", "stomach hurts"]),
    S("rlq_pain", "pain in the lower right abdomen", "Is the pain mainly in the lower right part of your abdomen?",
      ["lower right abdomen", "right lower abdomen", "pain in lower right side", "lower right belly"]),
    S("blood_stool", "blood in stool", "Have you noticed blood in your stool, or black stool?",
      ["blood in stool", "blood in my stool", "bloody stool", "black stool", "black tarry stool",
       "blood when i poop"], safety=True),
    S("painful_urination", "burning when urinating", "Do you have burning or pain when you urinate?",
      ["burning when i pee", "burning when urinating", "painful urination", "burning urination",
       "hurts to pee", "pain when urinating", "pain when peeing", "burning when i urinate",
       "burns when i pee", "burns when i urinate", "burns to pee", "pain when i pee", "pain when i urinate",
       "painful peeing"]),
    S("frequent_urination", "frequent urination", "Are you urinating more often than usual?",
      ["frequent urination", "urinating often", "peeing a lot", "need to pee often", "urgency to urinate",
       "peeing often"]),
    S("blood_urine", "blood in urine", "Have you seen blood in your urine?",
      ["blood in urine", "blood in my urine", "bloody urine", "red urine"]),
    S("back_pain", "back pain", "Do you have back pain?",
      ["back pain", "backache", "lower back", "pain in my back", "back hurts"]),
    S("joint_pain", "joint pain", "Do you have joint pain?",
      ["joint pain", "joints hurt", "knee pain", "shoulder pain", "hip pain", "ankle pain", "wrist pain",
       "elbow pain"]),
    S("muscle_pain", "muscle aches", "Do you have muscle aches?",
      ["muscle pain", "muscle ache", "muscle aches", "body aches", "sore muscles", "myalgia"]),
    S("joint_swelling", "swollen joint", "Is a joint swollen?",
      ["swollen joint", "swollen knee", "swollen ankle", "swelling in my knee", "swollen wrist",
       "joint swelling"]),
    S("injury", "recent injury or fall", "Did this start after an injury or a fall?",
      ["injury", "injured", "i fell", "a fall", "sprain", "twisted my", "hit my", "accident",
       "sports injury", "broke my", "fracture"]),
    S("rash", "skin rash", "Do you have a skin rash?",
      ["rash", "hives", "red spots", "skin irritation", "spots on my skin", "blisters"]),
    S("itching", "itching", "Is anything itching?", ["itch", "itching", "itchy"]),
    S("throat_swelling", "swelling of lips, tongue or throat",
      "Are your lips, tongue, face or throat swelling?",
      ["swollen tongue", "swollen lips", "swelling of my throat", "throat swelling", "throat is closing",
       "tongue swelling", "face swelling", "swollen face", "lips are swollen"], safety=True),
    S("stroke_signs", "face drooping, one-sided weakness or slurred speech",
      "Do you have face drooping, weakness or numbness on one side, or slurred speech?",
      ["face drooping", "drooping face", "slurred speech", "cant speak properly", "weakness on one side",
       "numbness on one side", "one side of my body", "trouble speaking", "difficulty speaking",
       "face is numb", "arm weakness"], safety=True),
    S("vision_change", "change in vision", "Have you noticed a change in your vision (blurring, double vision, loss)?",
      ["blurred vision", "blurry vision", "vision loss", "double vision", "cant see", "vision changes",
       "flashes of light", "losing my sight"]),
    S("red_eye", "red or watery eye", "Is an eye red, sticky or watery?",
      ["red eye", "red eyes", "pink eye", "eye redness", "eye discharge", "eye is red", "watery eye"]),
    S("ear_pain", "ear pain", "Do you have ear pain?",
      ["ear pain", "earache", "ear ache", "pain in my ear", "ear hurts"]),
    S("hearing_loss", "reduced hearing or ringing", "Has your hearing dropped, or do you hear ringing?",
      ["hearing loss", "cant hear", "muffled hearing", "ringing in my ears", "tinnitus"]),
    S("leg_swelling", "leg swelling", "Are your legs or ankles swollen?",
      ["swollen leg", "swollen legs", "leg swelling", "swollen ankles", "swelling in my leg"]),
    S("severe_bleeding", "heavy bleeding", "Is there heavy bleeding that will not stop?",
      ["heavy bleeding", "bleeding heavily", "wont stop bleeding", "bleeding a lot", "severe bleeding",
       "bleeding that doesnt stop"], safety=True),
    S("seizure", "seizure", "Have you had a seizure or convulsion?",
      ["seizure", "convulsion", "convulsing"], safety=True),
    S("confusion", "new confusion", "Are you (or is the patient) suddenly confused or disoriented?",
      ["confused", "confusion", "disoriented", "dont know where i am", "not making sense"], safety=True),
    S("low_mood", "low mood or anxiety", "Have you been feeling very anxious, low or hopeless?",
      ["anxious", "anxiety", "panic attack", "panic", "depressed", "depression", "low mood",
       "feeling down", "feel low", "feeling low", "feel very low", "hopeless", "stressed"]),
    S("insomnia", "trouble sleeping", "Do you have trouble sleeping?",
      ["cant sleep", "cannot sleep", "insomnia", "trouble sleeping", "sleepless", "not sleeping"]),
    S("self_harm", "thoughts of self-harm", "Have you had thoughts of harming yourself?",
      ["kill myself", "suicidal", "suicide", "want to die", "end my life", "hurt myself", "self harm",
       "self-harm", "dont want to live"], safety=True),
]

SYMPTOM_BY_ID = {s.id: s for s in SYMPTOMS}

# --------------------------------------------------------------------------- #
# Areas of care ("categories").  The bot never names a disease as a diagnosis; it
# only reports which *area* the pattern is most consistent with, to route the patient.
# --------------------------------------------------------------------------- #
@dataclass(frozen=True)
class Area:
    id: str
    name: str
    service: str          # who to see
    base_level: str       # urgency floor when this area is plausible
    prior: float          # relative frequency of presentation (illustrative)
    likelihood: dict      # P(symptom present | area)


AREAS = [
    Area("viral_uri", "Cold / flu-like illness", "Family physician (or self-care at home)", "ROUTINE", 0.22,
         {"fever": .5, "cough": .7, "sore_throat": .6, "runny_nose": .8, "headache": .3, "fatigue": .5,
          "muscle_pain": .3, "loss_smell": .15, "ear_pain": .05}),
    Area("lower_resp", "Chest / lung infection", "Family physician or chest diseases (pulmonology)", "SOON", 0.07,
         {"fever": .6, "cough": .95, "shortness_of_breath": .5, "chest_pain": .2, "wheezing": .35,
          "fatigue": .5}),
    Area("gastro", "Stomach / bowel problem", "Family physician or gastroenterology", "ROUTINE", 0.13,
         {"nausea": .8, "vomiting": .6, "diarrhea": .6, "abdominal_pain": .8, "fever": .25, "fatigue": .3,
          "blood_stool": .04, "rlq_pain": .05, "dizziness": .15}),
    Area("urinary", "Urinary tract problem", "Family physician or urology", "SOON", 0.05,
         {"painful_urination": .9, "frequent_urination": .8, "abdominal_pain": .3, "back_pain": .25,
          "fever": .25, "blood_urine": .2}),
    Area("msk", "Muscle / bone / joint problem", "Orthopedics or physical therapy (start with a family physician)",
         "ROUTINE", 0.14,
         {"back_pain": .5, "joint_pain": .6, "muscle_pain": .5, "joint_swelling": .35, "injury": .4}),
    Area("headache", "Headache disorder", "Family physician or neurology", "ROUTINE", 0.07,
         {"headache": .98, "nausea": .4, "light_sensitivity": .5, "dizziness": .2, "vision_change": .15,
          "fatigue": .2}),
    Area("cardiac", "Heart-related problem", "Cardiology (via a doctor or emergency department)", "URGENT", 0.04,
         {"chest_pain": .8, "shortness_of_breath": .5, "palpitations": .5, "sweating": .3, "dizziness": .3,
          "fatigue": .3, "leg_swelling": .2, "chest_pain_radiating": .35, "fainting": .15, "nausea": .2}),
    Area("skin", "Skin problem", "Dermatology (start with a family physician)", "ROUTINE", 0.07,
         {"rash": .95, "itching": .6, "fever": .1}),
    Area("ent", "Ear / nose / throat problem", "ENT (otolaryngology)", "ROUTINE", 0.05,
         {"ear_pain": .8, "sore_throat": .4, "runny_nose": .3, "hearing_loss": .3, "dizziness": .15,
          "fever": .15}),
    Area("eye", "Eye problem", "Ophthalmology", "SOON", 0.03,
         {"red_eye": .95, "vision_change": .3, "itching": .3, "headache": .1}),
    Area("mental", "Stress, anxiety or mood problem", "Psychology / psychiatry (start with a family physician)",
         "SOON", 0.06,
         {"low_mood": .95, "insomnia": .6, "fatigue": .5, "palpitations": .3, "headache": .2,
          "dizziness": .1}),
    Area("allergy", "Allergy-type reaction", "Allergy & immunology (start with a family physician)", "ROUTINE", 0.04,
         {"itching": .6, "rash": .4, "runny_nose": .6, "wheezing": .2, "red_eye": .3, "cough": .2}),
    Area("other", "Other / not clearly matching", "Family physician", "ROUTINE", 0.03, {}),
]
AREA_BY_ID = {a.id: a for a in AREAS}
EPS = 0.03  # P(symptom | area) when the symptom is not listed for that area

# --------------------------------------------------------------------------- #
# Production rules (IF facts THEN urgency level / derived fact)
# --------------------------------------------------------------------------- #
@dataclass(frozen=True)
class Rule:
    id: str
    reason: str
    all: tuple = ()
    any: tuple = ()
    level: str | None = None
    derives: str | None = None

    def matches(self, facts: set) -> bool:
        return all(f in facts for f in self.all) and (not self.any or any(f in facts for f in self.any))


def R(id, reason, all=(), any=(), level=None, derives=None):
    return Rule(id, reason, tuple(all), tuple(any), level, derives)


RULES = [
    # ---- emergency red flags -------------------------------------------------
    R("E1", "Possible stroke signs (face, arm, speech)", all=["stroke_signs"], level="EMERGENCY"),
    R("E2", "Severe difficulty breathing", all=["severe_breathing"], level="EMERGENCY"),
    R("E3", "Chest pain together with a warning feature (spreading pain, sweats, breathlessness or fainting)",
      all=["chest_pain"], any=["chest_pain_radiating", "sweating", "shortness_of_breath", "fainting"],
      level="EMERGENCY"),
    R("E4", "Heavy bleeding that will not stop", all=["severe_bleeding"], level="EMERGENCY"),
    R("E5", "Seizure", all=["seizure"], level="EMERGENCY"),
    R("E6", "Swelling of lips, tongue or throat (possible severe allergic reaction)", all=["throat_swelling"],
      level="EMERGENCY"),
    R("E7", "Sudden, severe 'worst-ever' headache", all=["severe_sudden_headache"], level="EMERGENCY"),
    R("E8", "Fever with a stiff neck (possible meningitis)", all=["fever", "stiff_neck"], level="EMERGENCY"),
    R("E9", "New confusion", all=["confusion"], level="EMERGENCY"),
    R("E10", "Fainting together with chest pain or palpitations", all=["fainting"],
      any=["chest_pain", "palpitations"], level="EMERGENCY"),
    R("E11", "Thoughts of self-harm", all=["self_harm"], level="EMERGENCY"),
    R("E12", "Blood in stool with dizziness or fainting", all=["blood_stool"], any=["dizziness", "fainting"],
      level="EMERGENCY"),
    R("E13", "Rash with breathing difficulty (possible severe allergic reaction)", all=["rash", "shortness_of_breath"],
      level="EMERGENCY"),
    # ---- derived facts (forward chaining chain) ------------------------------
    R("D1", "Fever lasting 3 days or more", all=["fever", "duration_ge_3d"], derives="prolonged_fever"),
    # ---- urgent (same-day) ---------------------------------------------------
    R("U1", "Prolonged fever in a very young or older person", all=["prolonged_fever", "age_high_risk"], level="URGENT"),
    R("U2", "Fever in a very young or older person", all=["fever", "age_high_risk"], level="URGENT"),
    R("U3", "Breathlessness with a risk factor", all=["shortness_of_breath"],
      any=["age_high_risk", "leg_swelling", "fever"], level="URGENT"),
    R("U4", "Severe pain (8/10 or more)", all=["severe_pain"], level="URGENT"),
    R("U5", "Lower right abdominal pain (possible appendicitis)", all=["rlq_pain"], level="URGENT"),
    R("U6", "Vomiting and diarrhea with dizziness or high-risk age (dehydration)", all=["vomiting", "diarrhea"],
      any=["dizziness", "age_high_risk"], level="URGENT"),
    R("U7", "Urinary symptoms with fever and back pain (possible kidney infection)",
      all=["painful_urination", "fever", "back_pain"], level="URGENT"),
    R("U8", "Injury with swelling or severe pain (possible fracture)", all=["injury"],
      any=["joint_swelling", "severe_pain"], level="URGENT"),
    R("U9", "Change in vision", all=["vision_change"], level="URGENT"),
    R("U10", "Fainting", all=["fainting"], level="URGENT"),
    R("U11", "Blood in stool", all=["blood_stool"], level="URGENT"),
    R("U12", "Chest pain should be checked promptly", all=["chest_pain"], level="URGENT"),
    R("U13", "Fever, headache and light sensitivity", all=["fever", "headache", "light_sensitivity"], level="URGENT"),
    # ---- see a doctor soon ---------------------------------------------------
    R("S1", "Symptoms lasting a week or more", all=["duration_ge_7d"], level="SOON"),
    R("S2", "Fever lasting 3 days or more", all=["prolonged_fever"], level="SOON"),
    R("S3", "Blood in urine", all=["blood_urine"], level="SOON"),
    R("S4", "Burning urination usually needs treatment", all=["painful_urination"], level="SOON"),
    R("S5", "Shortness of breath", all=["shortness_of_breath"], level="SOON"),
    R("S6", "Palpitations", all=["palpitations"], level="SOON"),
    R("S7", "Persistent low mood with poor sleep", all=["low_mood", "insomnia", "duration_ge_14d"], level="SOON"),
]


# --------------------------------------------------------------------------- #
# Context-triggered red-flag screens: when the patient reports X, always check the
# dangerous companion finding(s) Y that a single-symptom rule cannot discover by itself.
# (Added after simulated-dialogue evaluation exposed missed emergencies; see report, section 6.)
# --------------------------------------------------------------------------- #
CONTEXT_SCREENS = {
    "headache": ["severe_sudden_headache"],
    "fever": ["stiff_neck"],
    "rash": ["throat_swelling"],
    "itching": ["throat_swelling"],
    "low_mood": ["self_harm"],
    "insomnia": ["self_harm"],
    "abdominal_pain": ["rlq_pain", "blood_stool"],
    "diarrhea": ["blood_stool"],
    "dizziness": ["blood_stool"],
    "nausea": ["abdominal_pain"],
    "vomiting": ["abdominal_pain"],
}
