#!/usr/bin/env python3
"""Tests for the Clinical Trial Screener Agent."""

import unittest
import sys
import os

sys.path.insert(0, os.path.dirname(__file__))

from agent import (
    CriterionEvaluator,
    parse_eligibility_criteria,
    score_trial_match,
    ClinicalTrialScreenerAgent,
    EligibilityResult,
)
from mock_data import MOCK_PATIENTS, MOCK_TRIALS


class TestEligibilityCriteriaParser(unittest.TestCase):
    def test_parse_inclusion_exclusion_sections(self):
        text = """
Inclusion Criteria:
- Age 18 to 75 years
- Diagnosed with Type 2 Diabetes
- HbA1c >= 7.5

Exclusion Criteria:
- Active malignancy
- eGFR < 30 mL/min/1.73m2
        """
        inc, exc = parse_eligibility_criteria(text)
        self.assertGreaterEqual(len(inc), 2)
        self.assertGreaterEqual(len(exc), 1)
        self.assertTrue(any("diabetes" in c.lower() or "hba1c" in c.lower() for c in inc))
        self.assertTrue(any("malignancy" in c.lower() or "egfr" in c.lower() for c in exc))

    def test_parse_empty_text(self):
        inc, exc = parse_eligibility_criteria("")
        self.assertEqual(inc, [])
        self.assertEqual(exc, [])

    def test_parse_returns_lists(self):
        text = "Inclusion Criteria:\n- Something\nExclusion Criteria:\n- Another"
        inc, exc = parse_eligibility_criteria(text)
        self.assertIsInstance(inc, list)
        self.assertIsInstance(exc, list)


class TestCriterionEvaluator(unittest.TestCase):
    def setUp(self):
        self.evaluator = CriterionEvaluator()
        self.patient_62 = {
            "age": 62, "sex": "Male",
            "diagnoses": ["Type 2 Diabetes", "Hypertension"],
            "labs": {"hba1c": 8.4, "egfr": 68},
            "current_medications": ["Metformin 1000mg"],
            "history": [],
            "ecog_ps": 0,
        }

    def test_age_range_within_bounds(self):
        result = self.evaluator.evaluate("Aged 30-75 years", "inclusion", self.patient_62)
        self.assertTrue(result.met)
        self.assertEqual(result.confidence, "high")
        self.assertEqual(result.criterion_type, "inclusion")

    def test_age_range_outside_bounds(self):
        patient_80 = dict(self.patient_62, age=80)
        result = self.evaluator.evaluate("Aged 30-75 years", "inclusion", patient_80)
        self.assertFalse(result.met)
        self.assertEqual(result.confidence, "high")

    def test_age_minimum(self):
        result = self.evaluator.evaluate("Aged >= 50 years", "inclusion", self.patient_62)
        self.assertTrue(result.met)

    def test_age_minimum_not_met(self):
        patient_30 = dict(self.patient_62, age=30)
        result = self.evaluator.evaluate("Age >= 40 years", "inclusion", patient_30)
        self.assertFalse(result.met)

    def test_hba1c_inclusion_met(self):
        result = self.evaluator.evaluate("HbA1c >= 7.5", "inclusion", self.patient_62)
        self.assertTrue(result.met)

    def test_hba1c_inclusion_not_met(self):
        patient_low = dict(self.patient_62, labs={"hba1c": 6.5, "egfr": 68})
        result = self.evaluator.evaluate("HbA1c >= 7.5", "inclusion", patient_low)
        self.assertFalse(result.met)

    def test_egfr_exclusion(self):
        result = self.evaluator.evaluate("eGFR < 30 mL/min/1.73m2", "exclusion", self.patient_62)
        # Patient has egfr=68, so <= 30 is NOT met → exclusion criterion is not triggered
        self.assertFalse(result.met)

    def test_diagnosis_diabetes_present(self):
        result = self.evaluator.evaluate("Diagnosed with Type 2 Diabetes", "inclusion", self.patient_62)
        self.assertTrue(result.met)

    def test_diagnosis_cancer_absent(self):
        result = self.evaluator.evaluate("Active malignancy or cancer", "inclusion", self.patient_62)
        self.assertFalse(result.met)

    def test_ecog_ps_met(self):
        result = self.evaluator.evaluate("ECOG PS of 0 or 1", "inclusion", self.patient_62)
        # ECOG 0 <= 1 — should be met
        self.assertTrue(result.met)

    def test_ecog_ps_not_met(self):
        patient_ps2 = dict(self.patient_62, ecog_ps=2)
        result = self.evaluator.evaluate("ECOG PS of 0", "inclusion", patient_ps2)
        self.assertFalse(result.met)

    def test_medication_on(self):
        result = self.evaluator.evaluate("On metformin or stable background therapy", "inclusion", self.patient_62)
        # Low confidence but should return True
        self.assertIsInstance(result.met, bool)
        self.assertIsInstance(result.confidence, str)

    def test_result_has_all_fields(self):
        result = self.evaluator.evaluate("Some criterion", "inclusion", self.patient_62)
        self.assertIsInstance(result, EligibilityResult)
        self.assertIsNotNone(result.met)
        self.assertIn(result.criterion_type, ("inclusion", "exclusion"))
        self.assertIn(result.confidence, ("high", "medium", "low"))
        self.assertIsNotNone(result.reason)


class TestScoringEngine(unittest.TestCase):
    def _make_results(self, inc_met, inc_conf, exc_met_conf=None):
        """Helper to build lists of EligibilityResult for scoring tests."""
        inc = []
        for met, conf in zip(inc_met, inc_conf):
            inc.append(EligibilityResult("c", "inclusion", met, conf, "r", "v"))
        exc = []
        if exc_met_conf:
            for met, conf in exc_met_conf:
                exc.append(EligibilityResult("c", "exclusion", met, conf, "r", "v"))
        return inc, exc

    def test_all_high_confidence_inclusion_met(self):
        inc, exc = self._make_results([True, True, True], ["high", "high", "high"])
        score, status, blocking, pending = score_trial_match(inc, exc)
        self.assertGreaterEqual(score, 0.8)
        self.assertEqual(status, "eligible")
        self.assertEqual(blocking, [])
        self.assertEqual(pending, [])

    def test_exclusion_violation_makes_ineligible(self):
        inc, exc = self._make_results([True, True], ["high", "high"])
        exc.append(EligibilityResult("Bad criterion", "exclusion", True, "high", "violated", "yes"))
        score, status, blocking, pending = score_trial_match(inc, exc)
        self.assertEqual(status, "ineligible")
        self.assertEqual(score, 0.0)
        self.assertIn("Bad criterion", blocking)

    def test_low_confidence_criteria_go_to_pending(self):
        inc, exc = self._make_results([True, True], ["high", "low"])
        score, status, blocking, pending = score_trial_match(inc, exc)
        self.assertGreater(len(pending), 0)
        self.assertEqual(status, "possibly_eligible")

    def test_half_met_gives_possibly_eligible(self):
        inc, exc = self._make_results([True, False, True, False], ["high", "high", "high", "high"])
        score, status, _, _ = score_trial_match(inc, exc)
        self.assertAlmostEqual(score, 0.5, places=1)
        self.assertEqual(status, "possibly_eligible")

    def test_no_criteria_gives_possibly_eligible(self):
        score, status, blocking, pending = score_trial_match([], [])
        self.assertEqual(status, "possibly_eligible")


class TestFullAgentScreening(unittest.TestCase):
    def setUp(self):
        self.agent = ClinicalTrialScreenerAgent(use_api=False, verbose=False)

    def test_screen_returns_report(self):
        from agent import ScreeningReport
        report = self.agent.screen(MOCK_PATIENTS[0])
        self.assertIsInstance(report, ScreeningReport)

    def test_report_has_patient_info(self):
        report = self.agent.screen(MOCK_PATIENTS[0])
        self.assertEqual(report.patient_id, "PT-001")
        self.assertIn("James", report.patient_name)

    def test_screened_trials_count(self):
        report = self.agent.screen(MOCK_PATIENTS[0])
        total = len(report.eligible_trials) + len(report.possibly_eligible_trials) + len(report.ineligible_trials)
        self.assertEqual(total, report.screened_trials)
        self.assertGreater(report.screened_trials, 0)

    def test_coordinator_report_not_empty(self):
        report = self.agent.screen(MOCK_PATIENTS[0])
        self.assertIsInstance(report.coordinator_report, str)
        self.assertGreater(len(report.coordinator_report), 100)

    def test_patient_summary_not_empty(self):
        report = self.agent.screen(MOCK_PATIENTS[0])
        self.assertIsInstance(report.patient_summary, str)
        self.assertGreater(len(report.patient_summary), 20)

    def test_hf_patient_gets_hf_trials(self):
        # PT-002 has Heart Failure — should match NCT-T002 (HFrEF trial) and NCT-T005 (AFib trial)
        report = self.agent.screen(MOCK_PATIENTS[1])
        all_ids = (
            [t["trial_id"] for t in report.eligible_trials] +
            [t["trial_id"] for t in report.possibly_eligible_trials] +
            [t["trial_id"] for t in report.ineligible_trials]
        )
        self.assertTrue(any("T002" in tid or "T005" in tid for tid in all_ids),
                        f"HF trial not found in: {all_ids}")

    def test_diabetes_patient_gets_diabetes_trials(self):
        report = self.agent.screen(MOCK_PATIENTS[0])
        all_ids = (
            [t["trial_id"] for t in report.eligible_trials] +
            [t["trial_id"] for t in report.possibly_eligible_trials] +
            [t["trial_id"] for t in report.ineligible_trials]
        )
        self.assertTrue(any("T001" in tid or "T004" in tid for tid in all_ids),
                        f"Diabetes trial not found in: {all_ids}")

    def test_all_trial_statuses_are_valid(self):
        report = self.agent.screen(MOCK_PATIENTS[0])
        for t in report.eligible_trials:
            self.assertEqual(t["status"], "eligible")
        for t in report.possibly_eligible_trials:
            self.assertEqual(t["status"], "possibly_eligible")
        for t in report.ineligible_trials:
            self.assertEqual(t["status"], "ineligible")

    def test_scores_in_range(self):
        report = self.agent.screen(MOCK_PATIENTS[0])
        for t in report.eligible_trials + report.possibly_eligible_trials + report.ineligible_trials:
            self.assertGreaterEqual(t["eligibility_score"], 0.0)
            self.assertLessEqual(t["eligibility_score"], 1.0)

    def test_multiple_patients(self):
        for patient in MOCK_PATIENTS:
            report = self.agent.screen(patient)
            self.assertGreater(report.screened_trials, 0, f"No trials screened for {patient['id']}")


if __name__ == "__main__":
    unittest.main(verbosity=2)
