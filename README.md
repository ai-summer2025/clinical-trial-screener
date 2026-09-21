# Clinical Trial Screener Agent

[![Python](https://img.shields.io/badge/python-3.8%2B-blue.svg)](https://www.python.org/)
[![License: MIT](https://img.shields.io/badge/License-MIT-green.svg)](LICENSE)
[![Tests](https://img.shields.io/badge/tests-passing-brightgreen.svg)]()
[![No External APIs Required](https://img.shields.io/badge/API%20keys-none%20required-success.svg)]()

An autonomous multi-step AI agent that screens patient profiles against clinical trial eligibility criteria, ranks trial matches by fit score, and generates structured reports for recruitment coordinators and patients.

---

## Problem

**85% of clinical trials fail to recruit enough patients.** Despite an estimated 3–4 million eligible patients, most never find out about trials they qualify for. Meanwhile, research coordinators spend 30–60 minutes manually screening each patient per protocol — an unsustainable bottleneck when a busy site might manage 30+ open protocols simultaneously.

This agent automates the full screening pipeline from patient profile to recruitment recommendation in seconds.

---

## Features

- **Agentic multi-step loop**: Profile → Find Trials → Parse Criteria → Evaluate → Score → Report
- **Structured eligibility evaluation** across age, lab values, diagnoses, medications, ECOG PS, and prior treatment history
- **Risk-tiered scoring**: `eligible`, `possibly_eligible`, `ineligible` with confidence levels
- **Dual-mode reports**: Coordinator report (clinical detail + actions) and patient-friendly summary
- **ClinicalTrials.gov integration**: Optional live API call to `clinicaltrials.gov/api/v2` (free, no key required)
- **Mock data included**: 3 patient profiles + 5 trial protocols for immediate development and testing
- **Zero paid dependencies**: Pure Python standard library for the core agent

---

## Architecture

```
┌─────────────────────────────────────────────────────────────┐
│                   AGENT LOOP (agent.py)                     │
│                                                             │
│  STEP 1: Profile Patient                                    │
│    └─ Extract structured data: age, diagnoses, labs, meds  │
│                                                             │
│  STEP 2: Find Candidate Trials                              │
│    ├─ Mock database (mock_data.py)                          │
│    └─ ClinicalTrials.gov API v2 (optional, --use-api)       │
│                                                             │
│  STEP 3: Parse Eligibility Criteria (per trial)             │
│    └─ Free-text → structured inclusion/exclusion lists      │
│                                                             │
│  STEP 4: Evaluate Each Criterion                            │
│    └─ CriterionEvaluator: age, labs, dx, meds, ECOG, etc.  │
│                                                             │
│  STEP 5: Score & Rank Matches                               │
│    └─ Score 0–1.0, classify: eligible / possibly / inelig.  │
│                                                             │
│  STEP 6: Generate Reports                                   │
│    ├─ Coordinator report (actions + clinical detail)        │
│    └─ Patient-friendly summary                              │
└─────────────────────────────────────────────────────────────┘
```

---

## Quickstart

```bash
# Clone
git clone https://github.com/ai-summer2025/clinical-trial-screener
cd clinical-trial-screener

# Run with mock data (no setup required)
python agent.py --patient PT-001

# List available patients
python agent.py --list-patients

# List available mock trials
python agent.py --list-trials

# Use live ClinicalTrials.gov API (requires internet)
python agent.py --patient PT-002 --use-api

# Output only the coordinator report
python agent.py --patient PT-001 --output report

# JSON output (for downstream integration)
python agent.py --patient PT-001 --output json

# Run tests
pip install pytest
pytest test_agent.py -v
```

---

## Patient Profiles

| ID | Name | Age | Conditions |
|----|------|-----|-----------|
| PT-001 | James Rivera | 62M | Type 2 Diabetes, Hypertension |
| PT-002 | Margaret Chen | 71F | Heart Failure (HFrEF), AFib |
| PT-003 | David Thompson | 55M | COPD, Type 2 Diabetes, Depression |

---

## Sample Output

```
============================================================
  CLINICAL TRIAL SCREENER AGENT
  Patient: James Rivera | ID: PT-001
============================================================

[AGENT] STEP 1: Profiling patient PT-001
[AGENT] STEP 2: Identifying candidate trials
[AGENT] STEP 2: Matched 2 trials from mock database
[AGENT] STEP 3: Screening NCT-T001: Novel GLP-1 Receptor Agonist...
[AGENT] STEP 4: Evaluating 6 inclusion + 4 exclusion criteria
...

============================================================
CLINICAL TRIAL SCREENING REPORT
Patient: James Rivera | ID: PT-001
Age: 62 | Sex: Male
Diagnoses: Type 2 Diabetes, Hypertension, Dyslipidemia
Screened: 2 trials
============================================================

ELIGIBLE (1):
  [NCT-T001] Novel GLP-1 Receptor Agonist for Glycemic Control...
    Score: 100% | Phase: 3
    Inclusion met: 5/5
    Action: ENROLL: Patient meets criteria. Contact patient for consent discussion.

...
```

---

## Extending the Agent

### Add a new criterion evaluator

Open `agent.py` and add a new `_check_*` method to `CriterionEvaluator`:

```python
def _check_bmi(self, cl, patient):
    bmi = patient.get("labs", {}).get("bmi", None)
    m = re.search(r"bmi\s*(?:>=?|≥)\s*([\d\.]+)", cl)
    if m and bmi is not None:
        threshold = float(m.group(1))
        return EligibilityResult("", "inclusion", bmi >= threshold, "high",
            f"BMI {bmi} vs threshold {threshold}", str(bmi))
    return None
```

Then wire it into `evaluate()`:

```python
result = self._check_age(cl, patient) or \
         self._check_bmi(cl, patient) or \
         ...
```

### Connect a real EHR

Replace the `patient_data` dict with a FHIR-compatible adapter:

```python
from fhir_adapter import FHIRPatientAdapter

patient = FHIRPatientAdapter(fhir_client.get_patient("12345")).to_agent_dict()
report = agent.screen(patient)
```

### Integrate with a trial registry

Replace `MOCK_TRIALS` or use `--use-api` to pull from ClinicalTrials.gov. The
`ClinicalTrialsClient` class uses the free public v2 API.

---

## Known Limitations

- Free-text eligibility criteria parsing is heuristic — complex nested logic may be misclassified
- Lab values use a point-in-time snapshot; temporal criteria ("within the last 6 months") require manual review
- Protocol-specific scoring weights are uniform — a real deployment should calibrate per protocol type
- The agent marks ambiguous criteria as `low` confidence and routes them to `pending_criteria` for coordinator review

---

## License

MIT
