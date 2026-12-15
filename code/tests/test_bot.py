import unittest

from symptom_bot import nlu
from symptom_bot.dialogue import Session
from symptom_bot.engine import Patient, assess, forward_chain, information_gain, posterior, safety_followups
from symptom_bot.kb import AREAS, SYMPTOMS


class NLUTests(unittest.TestCase):
    def test_extracts_symptoms(self):
        r = nlu.extract_symptoms("I have a sore throat and a cough")
        self.assertTrue(r["sore_throat"] and r["cough"])

    def test_negation(self):
        r = nlu.extract_symptoms("I have a cough but no fever")
        self.assertTrue(r["cough"])
        self.assertFalse(r["fever"])
        self.assertFalse(nlu.extract_symptoms("I don't have a headache")["headache"])

    def test_apostrophes(self):
        self.assertTrue(nlu.extract_symptoms("I can’t breathe")["severe_breathing"])

    def test_yes_no(self):
        self.assertTrue(nlu.parse_yes_no("Yes, a little"))
        self.assertFalse(nlu.parse_yes_no("nope"))
        self.assertIsNone(nlu.parse_yes_no("maybe"))

    def test_yes_no_negations(self):
        self.assertFalse(nlu.parse_yes_no("I do not"))
        self.assertFalse(nlu.parse_yes_no("I do not have a fever"))
        self.assertTrue(nlu.parse_yes_no("I have a fever"))

    def test_invalid_numbers_are_rejected(self):
        for bad in ("-1", "asdf 5", "150"):
            self.assertIsNone(nlu.parse_age_years(bad))
        for bad in ("-1", "1.5", "asdf 5", "0", "11"):
            self.assertIsNone(nlu.parse_severity(bad))
        self.assertEqual(nlu.parse_age_years("I am 34 years old"), 34)
        self.assertEqual(nlu.parse_severity("7 out of 10"), 7)

    def test_numbers(self):
        self.assertEqual(nlu.parse_duration_days("3 weeks"), 21)
        self.assertAlmostEqual(nlu.parse_duration_days("a couple of days"), 2)
        self.assertEqual(nlu.parse_duration_days("since yesterday"), 1)
        self.assertAlmostEqual(nlu.parse_age_years("8 months"), 8 / 12)
        self.assertEqual(nlu.parse_severity("about 7"), 7)
        self.assertEqual(nlu.parse_number_list("2 and 3", 1, 6), {2, 3})
        self.assertIsNone(nlu.parse_number_list("a headache", 1, 6))


class EngineTests(unittest.TestCase):
    def test_posterior_sums_to_one(self):
        p = Patient(present={"cough", "fever"})
        self.assertAlmostEqual(sum(posterior(p).values()), 1.0)

    def test_bayes_prefers_matching_area(self):
        top = max(posterior(Patient(present={"painful_urination", "frequent_urination"})).items(), key=lambda x: x[1])
        self.assertEqual(top[0], "urinary")

    def test_prior_without_evidence_matches_priors(self):
        post = posterior(Patient())
        total = sum(a.prior for a in AREAS)
        for a in AREAS:
            self.assertAlmostEqual(post[a.id], a.prior / total)

    def test_forward_chaining_derives_fact_then_fires_rule(self):
        p = Patient(present={"fever"}, age=80, duration_days=4)
        facts, fired = forward_chain(p)
        self.assertIn("prolonged_fever", facts)
        self.assertIn("U1", [r.id for r in fired])  # needs the derived fact: chain of length 2

    def test_information_gain_nonnegative(self):
        p = Patient(present={"cough"})
        for s in SYMPTOMS:
            if s.id in p.present:
                continue  # only meaningful for a not-yet-asked question
            self.assertGreaterEqual(information_gain(p, s.id), -1e-9)

    def test_backward_chaining_asks_missing_antecedent(self):
        p = Patient(present={"chest_pain"})
        self.assertIn("sweating", safety_followups(p))

    def test_emergency_rules(self):
        self.assertEqual(assess(Patient(present={"stroke_signs"})).level, "EMERGENCY")
        self.assertEqual(assess(Patient(present={"fever", "stiff_neck"})).level, "EMERGENCY")

    def test_common_cold_is_routine(self):
        a = assess(Patient(present={"runny_nose", "sore_throat", "cough"}, age=25, duration_days=2, severity=3))
        self.assertEqual(a.level, "ROUTINE")

    def test_age_risk_escalates_fever(self):
        self.assertEqual(assess(Patient(present={"fever"}, age=0.5, duration_days=1, severity=4)).level, "URGENT")

    def test_no_symptoms_never_routine(self):
        self.assertNotEqual(assess(Patient()).level, "ROUTINE")


class DialogueTests(unittest.TestCase):
    def run_script(self, replies):
        s = Session()
        out = []
        for r in replies:
            out += s.handle(r)
        return s, "\n".join(out)

    def test_immediate_emergency_from_free_text(self):
        s, out = self.run_script(["crushing chest pain and cold sweats"])
        self.assertIn("RESULT: EMERGENCY", out)

    def test_self_harm_gives_crisis_message(self):
        s, out = self.run_script(["I feel hopeless and want to die"])
        self.assertIn("EMERGENCY", out)
        self.assertIn("112", out)

    def test_normal_flow_reaches_result_and_summary(self):
        s, out = self.run_script(["sore throat and runny nose", "22", "none", "2 days", "3"] + ["no"] * 12)
        self.assertEqual(s.state, "done_offer")
        self.assertEqual(s.last_level, "ROUTINE")
        _, out2 = self.run_script(["sore throat", "22", "none", "2 days", "3"] + ["no"] * 12 + ["yes"])
        self.assertIn("SUMMARY FOR YOUR DOCTOR", out2)
        self.assertIn("Objective", out2)

    def test_unclear_input_reprompts(self):
        s, out = self.run_script(["hmm"])
        self.assertIn("could not pick out", out)

    def test_restart(self):
        s, _ = self.run_script(["cough", "30"])
        s.handle("restart")
        self.assertEqual(s.state, "complaint")

    def test_gibberish_and_numbers_are_never_taken_as_answers(self):
        s, _ = self.run_script(["sore throat", "22", "none", "2 days", "3"])
        self.assertEqual(s.state, "followup")
        q = s.pending
        for junk in ["12", "54", "=^'?", "%%", "12", "54"]:
            out = "\n".join(s.handle(junk))
            self.assertEqual(s.pending, q, junk)          # still on the same question
            self.assertIn("yes or no", out)
        self.assertNotIn(q, s.p.present | s.p.absent)

    def test_not_sure_skips_explicitly(self):
        s, _ = self.run_script(["sore throat", "22", "none", "2 days", "3"])
        q = s.pending
        out = "\n".join(s.handle("no idea"))
        self.assertIn("leave that one out", out)
        self.assertNotIn(q, s.p.present | s.p.absent)

    def test_stray_number_in_complaint_is_asked_about(self):
        s, out = self.run_script(["10 temperature"])
        self.assertEqual(s.state, "clarify_number")
        self.assertIn('"10"', out)
        s.handle("yes")
        self.assertEqual(s.p.duration_days, 10)
        self.assertEqual(s.state, "age")
        s2, _ = self.run_script(["10 temperature", "no"])
        self.assertIsNone(s2.p.duration_days)
        self.assertEqual(s2.state, "age")

    def test_bare_number_for_duration_is_asked_about(self):
        s, _ = self.run_script(["cough", "30", "none", "5"])
        self.assertEqual(s.state, "clarify_number")
        s.handle("hours")  # unclear -> asks again
        self.assertEqual(s.state, "clarify_number")
        s.handle("5 hours")
        self.assertAlmostEqual(s.p.duration_days, 5 / 24)
        self.assertEqual(s.state, "severity")

    def test_out_of_range_safety_number_is_not_none(self):
        s, out = self.run_script(["cough", "30", "12"])
        self.assertEqual(s.state, "safety")
        self.assertIn('no option "12"', out)

    def test_age_in_complaint_is_not_a_duration(self):
        s, out = self.run_script(["I am 34 years old and have a headache"])
        self.assertEqual(s.p.age, 34)
        self.assertIsNone(s.p.duration_days)
        self.assertEqual(s.state, "safety")

    def test_headache_triggers_worst_ever_screen(self):
        s, out = self.run_script(["headache", "30", "none", "1 day", "4"])
        self.assertIn("worst you have ever had", out)

class DialogueFixTests(unittest.TestCase):
    def test_red_flag_while_asked_for_age(self):
        d = Session()
        d.greeting()
        d.handle("I have a headache")
        out = d.handle("I have chest pain and cold sweat")
        self.assertIn("EMERGENCY", out[0])

    def test_every_emergency_result_says_not_a_diagnosis(self):
        d = Session()
        d.greeting()
        out = d.handle("I cannot breathe")
        self.assertIn("EMERGENCY", " ".join(out))
        self.assertIn("not a diagnosis", " ".join(out).lower())


if __name__ == "__main__":
    unittest.main()
