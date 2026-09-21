#!/usr/bin/env python3
"""
Mock patient profiles and clinical trial database for development and testing.
All patient data is fictional. Trial data is inspired by real trial patterns
but not copied from any real trial.
"""

MOCK_PATIENTS = [
    {
        "id": "PT-001",
        "name": "James Rivera",
        "age": 62,
        "sex": "Male",
        "diagnoses": ["Type 2 Diabetes", "Hypertension", "Dyslipidemia"],
        "labs": {
            "hba1c": 8.4,
            "egfr": 68,
            "ldl": 112,
            "hemoglobin": 13.2,
            "bmi": 29.8,
        },
        "current_medications": [
            "Metformin 1000mg",
            "Lisinopril 10mg",
            "Atorvastatin 40mg",
        ],
        "history": [
            "No prior insulin use",
            "No history of DKA",
            "Former smoker, quit 5 years ago",
        ],
        "ecog_ps": 0,
        "allergies": ["Sulfa"],
    },
    {
        "id": "PT-002",
        "name": "Margaret Chen",
        "age": 71,
        "sex": "Female",
        "diagnoses": ["Heart Failure", "Atrial Fibrillation", "Hypertension"],
        "labs": {
            "lvef": 32,
            "egfr": 45,
            "bnp": 850,
            "hemoglobin": 11.1,
        },
        "current_medications": [
            "Furosemide 40mg",
            "Carvedilol 6.25mg",
            "Lisinopril 5mg",
            "Warfarin",
            "Digoxin 0.125mg",
        ],
        "history": [
            "HFrEF diagnosed 3 years ago",
            "Hospitalized for decompensated HF 6 months ago",
            "No prior cardiac device",
        ],
        "ecog_ps": 1,
        "allergies": [],
    },
    {
        "id": "PT-003",
        "name": "David Thompson",
        "age": 55,
        "sex": "Male",
        "diagnoses": ["COPD", "Type 2 Diabetes", "Depression"],
        "labs": {
            "fev1_percent": 48,
            "hba1c": 7.1,
            "egfr": 82,
        },
        "current_medications": [
            "Tiotropium inhaler",
            "Albuterol PRN",
            "Fluticasone/Salmeterol",
            "Metformin 500mg",
            "Sertraline 50mg",
        ],
        "history": [
            "2 COPD exacerbations in past year",
            "Never smoker",
            "No prior biologic therapy",
            "MDD in remission",
        ],
        "ecog_ps": 1,
        "allergies": ["Aspirin"],
    },
]

MOCK_TRIALS = [
    {
        "trial_id": "NCT-T001",
        "title": "Novel GLP-1 Receptor Agonist for Glycemic Control in Type 2 Diabetes",
        "phase": "3",
        "sponsor": "Healthcare Org",
        "conditions": ["Type 2 Diabetes"],
        "eligibility_text": """
Inclusion Criteria:
- Aged 30-75 years
- Diagnosed with Type 2 Diabetes for at least 1 year
- HbA1c >= 7.5 and <= 11.0 at screening
- eGFR >= 45 mL/min/1.73m2
- On metformin or stable background therapy
- ECOG PS of 0 or 1

Exclusion Criteria:
- Type 1 diabetes or history of DKA requiring hospitalization in the past 6 months
- eGFR < 30 mL/min/1.73m2
- Prior GLP-1 receptor agonist use in the past 3 months
- Active malignancy
        """,
    },
    {
        "trial_id": "NCT-T002",
        "title": "Sacubitril/Valsartan vs ACE Inhibitor in HFrEF with Renal Impairment",
        "phase": "3",
        "sponsor": "Healthcare Org",
        "conditions": ["Heart Failure", "HFrEF"],
        "eligibility_text": """
Inclusion Criteria:
- Age >= 18 years
- Chronic HFrEF with LVEF <= 40%
- eGFR 25 to 60 mL/min/1.73m2
- NYHA Class II or III symptoms
- On stable heart failure therapy for at least 4 weeks
- ECOG PS of 0 or 1 or 2

Exclusion Criteria:
- Systolic blood pressure < 95 mmHg
- Serum potassium > 5.4 mEq/L at screening
- Prior angioedema with ACE inhibitor or ARB
- Hospitalization for decompensated HF within 4 weeks of screening
        """,
    },
    {
        "trial_id": "NCT-T003",
        "title": "Dupilumab Add-on Therapy in Moderate-to-Severe COPD",
        "phase": "3",
        "sponsor": "Healthcare Org",
        "conditions": ["COPD", "Chronic Obstructive Pulmonary Disease"],
        "eligibility_text": """
Inclusion Criteria:
- Age 40 to 80 years
- Confirmed COPD diagnosis with post-bronchodilator FEV1/FVC < 0.7
- FEV1 percent predicted < 60
- At least 2 moderate or 1 severe exacerbation in the prior 12 months
- On inhaled corticosteroid plus LABA therapy
- ECOG PS of 0 or 1

Exclusion Criteria:
- Current asthma or diagnosis of asthma within past 5 years
- Active smoking within 6 months
- Prior biologic therapy for respiratory disease
- Active malignancy within 5 years
        """,
    },
    {
        "trial_id": "NCT-T004",
        "title": "SGLT2 Inhibitor for Cardiovascular Risk Reduction in CKD Patients with Diabetes",
        "phase": "3",
        "sponsor": "Healthcare Org",
        "conditions": ["Type 2 Diabetes", "Chronic Kidney Disease"],
        "eligibility_text": """
Inclusion Criteria:
- Age >= 50 years
- Type 2 Diabetes
- eGFR 20 to 75 mL/min/1.73m2
- HbA1c >= 7.0
- Established cardiovascular disease or high cardiovascular risk
- ECOG PS of 0 or 1

Exclusion Criteria:
- Type 1 diabetes
- Recurrent urinary tract infections
- eGFR < 20 mL/min/1.73m2
- Active bladder cancer
        """,
    },
    {
        "trial_id": "NCT-T005",
        "title": "Remote Cardiac Monitoring and Telestroke Program for Atrial Fibrillation",
        "phase": "2",
        "sponsor": "Healthcare Org",
        "conditions": ["Atrial Fibrillation", "Stroke Prevention"],
        "eligibility_text": """
Inclusion Criteria:
- Age >= 18 years
- Confirmed diagnosis of atrial fibrillation
- CHA2DS2-VASc score >= 2
- On anticoagulation therapy
- ECOG PS of 0 or 1 or 2

Exclusion Criteria:
- Recent stroke or TIA within 3 months
- Active bleeding or contraindication to anticoagulation
- Severe valvular disease requiring surgical intervention
        """,
    },
]
