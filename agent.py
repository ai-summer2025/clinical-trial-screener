#!/usr/bin/env python3
"""
Clinical Trial Screener Agent
Agentic AI that autonomously screens patient profiles against clinical trial
eligibility criteria, ranks trial matches, and generates coordinator reports
with outreach plans.

Problem: 85% of clinical trials fail to recruit enough patients. Manual
eligibility screening takes 30-60 minutes per patient per trial, and
coordinators juggle hundreds of open protocols. This agent automates the
full screening pipeline.
"""

import json
import sys
import argparse
import re
import urllib.request
import urllib.parse
import urllib.error
from dataclasses import dataclass, asdict
from typing import Optional
from mock_data import MOCK_PATIENTS, MOCK_TRIALS


# ─── Data Models ─────────────────────────────────────────────────────────────

@dataclass
class EligibilityResult:
    criterion: str
    criterion_type: str        # "inclusion" | "exclusion"
    met: bool
    confidence: str            # "high" | "medium" | "low"
    reason: str
    patient_value: str


@dataclass
class TrialMatch:
    trial_id: str
    trial_title: str
    phase: str
    sponsor: str
    conditions: list
    eligibility_score: float   # 0.0 – 1.0
    inclusion_met: int
    inclusion_total: int
    exclusion_violations: int
    exclusion_total: int
    status: str                # "eligible" | "possibly_eligible" | "ineligible"
    blocking_criteria: list
    pending_criteria: list     # need clarification
    patient_summary: str
    coordinator_action: str


@dataclass
class ScreeningReport:
    patient_id: str
    patient_name: str
    screened_trials: int
    eligible_trials: list
    possibly_eligible_trials: list
    ineligible_trials: list
    recommended_trial: Optional[dict]
    coordinator_report: str
    patient_summary: str


# ─── ClinicalTrials.gov API Client ───────────────────────────────────────────

class ClinicalTrialsClient:
    """Queries the free ClinicalTrials.gov v2 API (no API key required)."""

    BASE = "https://clinicaltrials.gov/api/v2/studies"

    def search(self, condition: str, max_results: int = 5) -> list:
        try:
            params = urllib.parse.urlencode({
                "query.cond": condition,
                "filter.overallStatus": "RECRUITING",
                "pageSize": max_results,
                "fields": "NCTId,BriefTitle,Phase,OverallStatus,EligibilityCriteria,Condition,LeadSponsorName",
            })
            url = f"{self.BASE}?{params}"
            req = urllib.request.Request(url, headers={"Accept": "application/json"})
            with urllib.request.urlopen(req, timeout=8) as resp:
                data = json.loads(resp.read())
                return data.get("studies", [])
        except Exception:
            return []

    def parse_trial(self, raw: dict) -> dict:
        """Flatten ClinicalTrials.gov API response to a simple dict."""
        proto = raw.get("protocolSection", {})
        ident = proto.get("identificationModule", {})
        status = proto.get("statusModule", {})
        design = proto.get("designModule", {})
        eligibility = proto.get("eligibilityModule", {})
        conditions_mod = proto.get("conditionsModule", {})
        sponsor_mod = proto.get("sponsorCollaboratorsModule", {})

        return {
            "trial_id": ident.get("nctId", "UNKNOWN"),
            "title": ident.get("briefTitle", "Untitled"),
            "phase": ", ".join(design.get("phases", ["N/A"])),
            "status": status.get("overallStatus", "UNKNOWN"),
            "sponsor": sponsor_mod.get("leadSponsor", {}).get("name", "Unknown"),
            "conditions": conditions_mod.get("conditions", []),
            "eligibility_text": eligibility.get("eligibilityCriteria", ""),
            "min_age": eligibility.get("minimumAge", ""),
            "max_age": eligibility.get("maximumAge", ""),
            "sex": eligibility.get("sex", "ALL"),
        }


# ─── Eligibility Criterion Parser ────────────────────────────────────────────

def parse_eligibility_criteria(text: str) -> tuple:
    """
    Parse free-text eligibility criteria into structured inclusion/exclusion lists.
    Returns (inclusion_criteria, exclusion_criteria).
    """
    if not text:
        return [], []

    inclusion, exclusion = [], []
    current_section = None

    for line in text.split("\n"):
        line = line.strip()
        if not line:
            continue
        lo = line.lower()
        if "inclusion" in lo and ("criteria" in lo or lo.startswith("inclusion")):
            current_section = "inclusion"
            continue
        elif "exclusion" in lo and ("criteria" in lo or lo.startswith("exclusion")):
            current_section = "exclusion"
            continue

        if line.startswith(("-", "*", "•")) or re.match(r"^\d+[\.\)]\s", line):
            clean = re.sub(r"^[\-\*\•\d\.\)\s]+", "", line).strip()
            if clean:
                if current_section == "inclusion":
                    inclusion.append(clean)
                elif current_section == "exclusion":
                    exclusion.append(clean)

    return inclusion, exclusion


# ─── Criterion Evaluator ─────────────────────────────────────────────────────

class CriterionEvaluator:
    """Rule-based + heuristic evaluator for individual eligibility criteria."""

    def evaluate(self, criterion: str, crit_type: str, patient: dict) -> EligibilityResult:
        cl = criterion.lower()
        result = self._check_age(cl, patient) or \
                 self._check_diagnosis(cl, patient) or \
                 self._check_labs(cl, patient) or \
                 self._check_medications(cl, patient) or \
                 self._check_prior_treatment(cl, patient) or \
                 self._check_performance_status(cl, patient) or \
                 self._default(criterion, crit_type)

        result.criterion = criterion
        result.criterion_type = crit_type
        return result

    def _check_age(self, cl, patient):
        age = patient.get("age", 0)
        m = re.search(r"age[d\s]*(?:>=?|>=|at least|≥)\s*(\d+)", cl)
        if m:
            min_age = int(m.group(1))
            met = age >= min_age
            return EligibilityResult("", "inclusion", met, "high",
                f"Patient age {age}, minimum {min_age}", str(age))
        m = re.search(r"age[d\s]*(?:<=?|<=|no more than|≤|at most)\s*(\d+)", cl)
        if m:
            max_age = int(m.group(1))
            met = age <= max_age
            return EligibilityResult("", "inclusion", met, "high",
                f"Patient age {age}, maximum {max_age}", str(age))
        m = re.search(r"(\d+)\s*(?:to|-)\s*(\d+)\s*years", cl)
        if m:
            lo, hi = int(m.group(1)), int(m.group(2))
            met = lo <= age <= hi
            return EligibilityResult("", "inclusion", met, "high",
                f"Patient age {age}, range {lo}-{hi}", str(age))
        return None

    def _check_diagnosis(self, cl, patient):
        diagnoses_str = " ".join(patient.get("diagnoses", [])).lower()
        dx_keywords = {
            "diabetes": ["diabetes", "type 2 diabetes", "t2dm", "type 1 diabetes"],
            "hypertension": ["hypertension", "high blood pressure", "htn"],
            "heart failure": ["heart failure", "chf", "congestive heart failure", "hfref", "hfpef"],
            "copd": ["copd", "chronic obstructive"],
            "cancer": ["cancer", "carcinoma", "malignancy", "tumor", "oncology", "neoplasm"],
            "afib": ["atrial fibrillation", "afib", "af"],
            "ckd": ["chronic kidney disease", "ckd", "renal failure"],
            "depression": ["depression", "major depressive", "mdd"],
            "asthma": ["asthma"],
        }
        for condition, keywords in dx_keywords.items():
            for kw in keywords:
                if kw in cl:
                    patient_has = any(kw2 in diagnoses_str for kw2 in keywords)
                    met = patient_has
                    return EligibilityResult("", "inclusion", met, "high",
                        f"Patient {'has' if patient_has else 'does not have'} {condition}",
                        "confirmed" if patient_has else "not documented")
        return None

    def _check_labs(self, cl, patient):
        labs = patient.get("labs", {})
        checks = [
            (r"hba1c\s*(?:>=?|≥)\s*([\d\.]+)", "hba1c", "ge"),
            (r"hba1c\s*(?:<=?|≤)\s*([\d\.]+)", "hba1c", "le"),
            (r"egfr\s*(?:>=?|≥)\s*([\d\.]+)", "egfr", "ge"),
            (r"egfr\s*(?:<=?|≤|<)\s*([\d\.]+)", "egfr", "le"),
            (r"lvef\s*(?:<=?|≤|<)\s*([\d\.]+)", "lvef", "le"),
            (r"lvef\s*(?:>=?|≥|>)\s*([\d\.]+)", "lvef", "ge"),
            (r"hemoglobin\s*(?:>=?|≥)\s*([\d\.]+)", "hemoglobin", "ge"),
        ]
        for pattern, lab_key, op in checks:
            m = re.search(pattern, cl)
            if m and lab_key in labs:
                threshold = float(m.group(1))
                val = float(labs[lab_key])
                met = (val >= threshold) if op == "ge" else (val <= threshold)
                return EligibilityResult("", "inclusion", met, "high",
                    f"{lab_key.upper()} {val} vs threshold {threshold}", str(val))
        return None

    def _check_medications(self, cl, patient):
        meds_str = " ".join(patient.get("current_medications", [])).lower()
        med_keywords = ["insulin", "metformin", "warfarin", "statin", "ace inhibitor",
                        "beta blocker", "arb", "diuretic", "aspirin", "clopidogrel"]
        for kw in med_keywords:
            if kw in cl:
                on_med = kw in meds_str
                if "on" in cl or "receiving" in cl or "taking" in cl:
                    return EligibilityResult("", "inclusion", on_med, "medium",
                        f"Patient {'is' if on_med else 'is not'} on {kw}", "yes" if on_med else "no")
                elif "not on" in cl or "no " + kw in cl or "without" in cl:
                    return EligibilityResult("", "exclusion", not on_med, "medium",
                        f"Patient {'is NOT' if not on_med else 'IS'} on {kw}", "yes" if on_med else "no")
        return None

    def _check_prior_treatment(self, cl, patient):
        history_str = " ".join(patient.get("history", [])).lower()
        prior_keywords = ["prior", "previous", "history of", "no prior", "naive"]
        for kw in prior_keywords:
            if kw in cl:
                return EligibilityResult("", "inclusion", True, "low",
                    "Prior treatment history requires manual review", "unknown")
        return None

    def _check_performance_status(self, cl, patient):
        if "ecog" in cl or "performance status" in cl:
            ps = patient.get("ecog_ps", None)
            if ps is not None:
                m = re.search(r"ecog\s*(?:ps\s*)?(?:of\s*)?(?:<=?|≤|0-)?(\d)", cl)
                if m:
                    max_ps = int(m.group(1))
                    met = ps <= max_ps
                    return EligibilityResult("", "inclusion", met, "high",
                        f"ECOG PS {ps}, required <= {max_ps}", str(ps))
        return None

    def _default(self, criterion, crit_type):
        return EligibilityResult("", crit_type, True, "low",
            "Unable to auto-evaluate — manual review required", "unknown")


# ─── Scoring Engine ───────────────────────────────────────────────────────────

def score_trial_match(inclusion_results, exclusion_results) -> tuple:
    """Return (score 0-1, status, blocking, pending)."""
    blocking = []
    pending = []

    # Any definitive exclusion violation = ineligible
    for r in exclusion_results:
        if r.met and r.confidence == "high":
            blocking.append(r.criterion)

    if blocking:
        return 0.0, "ineligible", blocking, pending

    # Score inclusion criteria
    inc_high = [r for r in inclusion_results if r.confidence == "high"]
    inc_low = [r for r in inclusion_results if r.confidence == "low"]

    for r in inc_low:
        pending.append(r.criterion)

    if not inc_high:
        return 0.5, "possibly_eligible", blocking, pending

    met_count = sum(1 for r in inc_high if r.met)
    total = len(inc_high)
    score = met_count / total if total > 0 else 0.5

    if score >= 0.8 and not pending:
        status = "eligible"
    elif score >= 0.5:
        status = "possibly_eligible"
    else:
        status = "ineligible"

    return round(score, 2), status, blocking, pending


# ─── Main Agent ───────────────────────────────────────────────────────────────

class ClinicalTrialScreenerAgent:
    """
    Autonomous multi-step agent for clinical trial screening.

    Agent loop:
      Step 1 - Profile patient (extract structured clinical data)
      Step 2 - Identify candidate trials (from mock data or ClinicalTrials.gov)
      Step 3 - Parse eligibility criteria for each trial
      Step 4 - Evaluate each criterion against patient profile
      Step 5 - Score and rank trial matches
      Step 6 - Generate coordinator report + patient-friendly summaries
    """

    def __init__(self, use_api=False, verbose=True):
        self.api = ClinicalTrialsClient() if use_api else None
        self.evaluator = CriterionEvaluator()
        self.verbose = verbose

    def log(self, step, detail=""):
        if self.verbose:
            suffix = f": {detail}" if detail else ""
            print(f"[AGENT] {step}{suffix}")

    def step_profile_patient(self, patient):
        self.log("STEP 1", f"Profiling patient {patient['id']}")
        profile = {
            "id": patient["id"],
            "name": patient["name"],
            "age": patient.get("age", 0),
            "sex": patient.get("sex", "unknown"),
            "diagnoses": patient.get("diagnoses", []),
            "labs": patient.get("labs", {}),
            "current_medications": patient.get("current_medications", []),
            "history": patient.get("history", []),
            "ecog_ps": patient.get("ecog_ps"),
        }
        self.log("STEP 1", f"Diagnoses: {', '.join(profile['diagnoses'][:3])}")
        return profile

    def step_find_trials(self, profile):
        self.log("STEP 2", "Identifying candidate trials")
        trials = []

        if self.api:
            for condition in profile["diagnoses"][:2]:
                raw_list = self.api.search(condition, max_results=3)
                for raw in raw_list:
                    t = self.api.parse_trial(raw)
                    trials.append(t)
            self.log("STEP 2", f"Found {len(trials)} trials via ClinicalTrials.gov")
        else:
            # Filter mock trials by patient conditions
            diag_lower = [d.lower() for d in profile["diagnoses"]]
            for t in MOCK_TRIALS:
                trial_conditions = [c.lower() for c in t.get("conditions", [])]
                if any(any(d in c or c in d for c in trial_conditions) for d in diag_lower):
                    trials.append(t)
            if not trials:
                trials = MOCK_TRIALS[:3]  # fallback: show all if no match
            self.log("STEP 2", f"Matched {len(trials)} trials from mock database")

        return trials

    def step_screen_trial(self, trial, profile):
        self.log("STEP 3", f"Screening {trial['trial_id']}: {trial['title'][:60]}...")

        inc_criteria, exc_criteria = parse_eligibility_criteria(trial.get("eligibility_text", ""))

        self.log("STEP 4", f"Evaluating {len(inc_criteria)} inclusion + {len(exc_criteria)} exclusion criteria")

        inc_results = [self.evaluator.evaluate(c, "inclusion", profile) for c in inc_criteria]
        exc_results = [self.evaluator.evaluate(c, "exclusion", profile) for c in exc_criteria]

        score, status, blocking, pending = score_trial_match(inc_results, exc_results)

        inc_met = sum(1 for r in inc_results if r.met and r.confidence == "high")
        inc_total = sum(1 for r in inc_results if r.confidence == "high")
        exc_violations = sum(1 for r in exc_results if r.met and r.confidence == "high")

        action_map = {
            "eligible": "ENROLL: Patient meets criteria. Contact patient for consent discussion.",
            "possibly_eligible": "REVIEW: Pending criteria need coordinator verification before enrollment.",
            "ineligible": "SKIP: Patient does not meet eligibility criteria for this trial.",
        }

        pt_summary = (
            f"This study is researching {', '.join(trial.get('conditions', ['your condition']))}. "
            f"It is in Phase {trial.get('phase', 'N/A')}. "
        )
        if status == "eligible":
            pt_summary += "Based on your health profile, you appear to qualify. Your care team will discuss this with you."
        elif status == "possibly_eligible":
            pt_summary += "You may qualify, but your care team needs to review a few more details."
        else:
            pt_summary += "Based on your current health profile, this study is not a match at this time."

        return TrialMatch(
            trial_id=trial["trial_id"],
            trial_title=trial["title"],
            phase=trial.get("phase", "N/A"),
            sponsor=trial.get("sponsor", "Unknown"),
            conditions=trial.get("conditions", []),
            eligibility_score=score,
            inclusion_met=inc_met,
            inclusion_total=inc_total,
            exclusion_violations=exc_violations,
            exclusion_total=len(exc_criteria),
            status=status,
            blocking_criteria=blocking[:3],
            pending_criteria=pending[:3],
            patient_summary=pt_summary,
            coordinator_action=action_map[status],
        )

    def step_rank_and_report(self, patient, matches):
        self.log("STEP 5", "Ranking and generating report")

        eligible = sorted([m for m in matches if m.status == "eligible"],
                          key=lambda m: m.eligibility_score, reverse=True)
        possibly = sorted([m for m in matches if m.status == "possibly_eligible"],
                          key=lambda m: m.eligibility_score, reverse=True)
        ineligible = [m for m in matches if m.status == "ineligible"]

        recommended = eligible[0] if eligible else (possibly[0] if possibly else None)

        # Coordinator report
        report_lines = [
            "=" * 60,
            "CLINICAL TRIAL SCREENING REPORT",
            f"Patient: {patient['name']} | ID: {patient['id']}",
            f"Age: {patient['age']} | Sex: {patient.get('sex', 'N/A')}",
            f"Diagnoses: {', '.join(patient.get('diagnoses', []))}",
            f"Screened: {len(matches)} trials",
            "=" * 60,
            "",
            f"ELIGIBLE ({len(eligible)}):",
        ]
        for m in eligible:
            report_lines += [
                f"  [{m.trial_id}] {m.trial_title}",
                f"    Score: {m.eligibility_score:.0%} | Phase: {m.phase}",
                f"    Inclusion met: {m.inclusion_met}/{m.inclusion_total}",
                f"    Action: {m.coordinator_action}",
            ]

        report_lines += ["", f"POSSIBLY ELIGIBLE ({len(possibly)}) -- needs review:"]
        for m in possibly:
            report_lines += [
                f"  [{m.trial_id}] {m.trial_title}",
                f"    Score: {m.eligibility_score:.0%} | Phase: {m.phase}",
            ]
            if m.pending_criteria:
                report_lines.append(f"    Pending criteria: {'; '.join(m.pending_criteria[:2])}")
            report_lines.append(f"    Action: {m.coordinator_action}")

        report_lines += ["", f"INELIGIBLE ({len(ineligible)}):"]
        for m in ineligible:
            reason = m.blocking_criteria[0] if m.blocking_criteria else "criteria not met"
            report_lines.append(f"  [{m.trial_id}] {m.trial_title} -- blocked: {reason[:80]}")

        if recommended:
            report_lines += [
                "", "=" * 60,
                "RECOMMENDED NEXT STEP:",
                f"  Trial: [{recommended.trial_id}] {recommended.trial_title}",
                f"  Sponsor: {recommended.sponsor}",
                f"  Action: {recommended.coordinator_action}",
                "=" * 60,
            ]

        # Patient summary
        patient_lines = [
            "=" * 55,
            f"  CLINICAL TRIAL OPPORTUNITIES -- {patient['name'].upper()}",
            "=" * 55,
        ]
        if eligible:
            patient_lines += ["", "  YOU MAY QUALIFY FOR THESE STUDIES:"]
            for m in eligible[:3]:
                patient_lines += [
                    f"  * {m.trial_title}",
                    f"    {m.patient_summary}",
                    "",
                ]
        elif possibly:
            patient_lines += ["", "  STUDIES THAT MAY BE WORTH DISCUSSING:"]
            for m in possibly[:2]:
                patient_lines += [
                    f"  * {m.trial_title}",
                    f"    {m.patient_summary}",
                    "",
                ]
        else:
            patient_lines.append("  No studies matched your current health profile.")

        patient_lines += [
            "  Ask your care team for more information about any of these studies.",
            "=" * 55,
        ]

        return "\n".join(report_lines), "\n".join(patient_lines)

    def screen(self, patient_data: dict) -> ScreeningReport:
        print(f"\n{'='*60}")
        print(f"  CLINICAL TRIAL SCREENER AGENT")
        print(f"  Patient: {patient_data.get('name')} | ID: {patient_data.get('id')}")
        print(f"{'='*60}\n")

        profile = self.step_profile_patient(patient_data)
        trials = self.step_find_trials(profile)

        if not trials:
            print("[AGENT] No trials found for this patient profile.")
            return ScreeningReport(
                patient_id=profile["id"], patient_name=profile["name"],
                screened_trials=0, eligible_trials=[], possibly_eligible_trials=[],
                ineligible_trials=[], recommended_trial=None,
                coordinator_report="No trials found.", patient_summary="No trials found."
            )

        matches = [self.step_screen_trial(t, profile) for t in trials]
        coordinator_report, patient_summary = self.step_rank_and_report(profile, matches)

        eligible = [asdict(m) for m in matches if m.status == "eligible"]
        possibly = [asdict(m) for m in matches if m.status == "possibly_eligible"]
        ineligible = [asdict(m) for m in matches if m.status == "ineligible"]

        recommended = eligible[0] if eligible else (possibly[0] if possibly else None)

        self.log("STEP 6", f"Complete: {len(eligible)} eligible, {len(possibly)} possibly, {len(ineligible)} ineligible")

        return ScreeningReport(
            patient_id=profile["id"],
            patient_name=profile["name"],
            screened_trials=len(matches),
            eligible_trials=eligible,
            possibly_eligible_trials=possibly,
            ineligible_trials=ineligible,
            recommended_trial=recommended,
            coordinator_report=coordinator_report,
            patient_summary=patient_summary,
        )


# ─── CLI ──────────────────────────────────────────────────────────────────────

def main():
    parser = argparse.ArgumentParser(description="Clinical Trial Screener Agent")
    parser.add_argument("--patient", type=str, help="Patient ID (PT-001, PT-002, PT-003)")
    parser.add_argument("--use-api", action="store_true",
                        help="Query live ClinicalTrials.gov (requires internet)")
    parser.add_argument("--list-patients", action="store_true")
    parser.add_argument("--list-trials", action="store_true")
    parser.add_argument("--output", choices=["report", "patient", "json", "all"], default="all")
    args = parser.parse_args()

    if args.list_patients:
        print("\nAvailable patients:")
        for p in MOCK_PATIENTS:
            print(f"  {p['id']}: {p['name']} ({p['age']}y) -- {', '.join(p['diagnoses'][:2])}")
        return

    if args.list_trials:
        print("\nAvailable mock trials:")
        for t in MOCK_TRIALS:
            print(f"  [{t['trial_id']}] {t['title']} (Phase {t.get('phase', 'N/A')})")
        return

    if args.patient:
        patient = next((p for p in MOCK_PATIENTS if p["id"] == args.patient), None)
        if not patient:
            print(f"Patient {args.patient} not found. Use --list-patients.")
            sys.exit(1)
    else:
        print("No patient specified. Using default PT-001.")
        patient = MOCK_PATIENTS[0]

    agent = ClinicalTrialScreenerAgent(use_api=args.use_api)
    report = agent.screen(patient)

    print("\n" + "=" * 60)
    if args.output in ("report", "all"):
        print(report.coordinator_report)
    if args.output in ("patient", "all"):
        print("\n" + report.patient_summary)
    if args.output == "json":
        print(json.dumps(asdict(report) if hasattr(report, "__dataclass_fields__")
                         else report.__dict__, indent=2, default=str))

    print(f"\nScreening complete: {report.screened_trials} trials screened")
    print(f"  Eligible: {len(report.eligible_trials)} | "
          f"Possibly: {len(report.possibly_eligible_trials)} | "
          f"Ineligible: {len(report.ineligible_trials)}")


if __name__ == "__main__":
    main()
