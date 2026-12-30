import os
import re
from difflib import SequenceMatcher
import joblib

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
MODEL_PATH = os.path.join(BASE_DIR, "medical_test_model.pkl")

_MODEL = None


def get_model():
    global _MODEL
    if _MODEL is None:
        _MODEL = joblib.load(MODEL_PATH)
    return _MODEL


# Canonical medical test catalog across supported categories.
# 'plausible_range' is ONLY used to detect glaring OCR decimal/digit corruption,
# NEVER to invent missing laboratory reference ranges.
TEST_CATALOG = {
    # 1. Complete Blood Count (CBC)
    "HEMOGLOBIN": {
        "display_name": "Hemoglobin",
        "category": "Complete Blood Count (CBC)",
        "default_unit": "g/dL",
        "plausible_range": (2.0, 25.0),
        "aliases": ["haemoglobin", "hemoglobin", "hb", "hgb", "haemoglohin", "hemoglohin"],
    },
    "TOTAL_WBC": {
        "display_name": "Total Leucocyte Count (WBC)",
        "category": "Complete Blood Count (CBC)",
        "default_unit": "cells/cumm",
        "plausible_range": (500.0, 150000.0),
        "aliases": ["total leucocyte count", "total leukocyte count", "tlc", "wbc", "wbc count", "total wbc count", "white blood cell count"],
    },
    "RBC_COUNT": {
        "display_name": "RBC Count",
        "category": "Complete Blood Count (CBC)",
        "default_unit": "million/cumm",
        "plausible_range": (1.0, 10.0),
        "aliases": ["rbc count", "red blood cell count", "total rbc count", "rbc", "erythrocyte count"],
    },
    "NEUTROPHILS": {
        "display_name": "Neutrophils",
        "category": "Complete Blood Count (CBC)",
        "default_unit": "%",
        "plausible_range": (0.0, 100.0),
        "aliases": ["neutrophils", "neutrophil", "polymorphs"],
    },
    "LYMPHOCYTES": {
        "display_name": "Lymphocytes",
        "category": "Complete Blood Count (CBC)",
        "default_unit": "%",
        "plausible_range": (0.0, 100.0),
        "aliases": ["lymphocytes", "lymphocyte"],
    },
    "EOSINOPHILS": {
        "display_name": "Eosinophils",
        "category": "Complete Blood Count (CBC)",
        "default_unit": "%",
        "plausible_range": (0.0, 100.0),
        "aliases": ["eosinophils", "eosinophil"],
    },
    "MONOCYTES": {
        "display_name": "Monocytes",
        "category": "Complete Blood Count (CBC)",
        "default_unit": "%",
        "plausible_range": (0.0, 100.0),
        "aliases": ["monocytes", "monocyte"],
    },
    "BASOPHILS": {
        "display_name": "Basophils",
        "category": "Complete Blood Count (CBC)",
        "default_unit": "%",
        "plausible_range": (0.0, 100.0),
        "aliases": ["basophils", "basophil"],
    },
    "ABS_NEUTROPHILS": {
        "display_name": "Absolute Neutrophils",
        "category": "Complete Blood Count (CBC)",
        "default_unit": "cells/cumm",
        "plausible_range": (0.0, 100000.0),
        "aliases": ["absolute neutrophils", "absolute neutrophil count", "anc"],
    },
    "ABS_LYMPHOCYTES": {
        "display_name": "Absolute Lymphocytes",
        "category": "Complete Blood Count (CBC)",
        "default_unit": "cells/cumm",
        "plausible_range": (0.0, 100000.0),
        "aliases": ["absolute lymphocytes", "absolute lymphocyte count", "alc"],
    },
    "ABS_EOSINOPHILS": {
        "display_name": "Absolute Eosinophils",
        "category": "Complete Blood Count (CBC)",
        "default_unit": "cells/cumm",
        "plausible_range": (0.0, 50000.0),
        "aliases": ["absolute eosinophils", "absolute eosinophil count", "aec"],
    },
    "ABS_MONOCYTES": {
        "display_name": "Absolute Monocytes",
        "category": "Complete Blood Count (CBC)",
        "default_unit": "cells/cumm",
        "plausible_range": (0.0, 50000.0),
        "aliases": ["absolute monocytes", "absolute monocyte count", "amc"],
    },
    "HCT": {
        "display_name": "Hematocrit (Hct/PCV)",
        "category": "Complete Blood Count (CBC)",
        "default_unit": "%",
        "plausible_range": (10.0, 75.0),
        "aliases": ["hct", "hematocrit", "haematocrit", "pcv", "packed cell volume"],
    },
    "MCV": {
        "display_name": "MCV",
        "category": "Complete Blood Count (CBC)",
        "default_unit": "fL",
        "plausible_range": (40.0, 150.0),
        "aliases": ["mcv", "mean corpuscular volume", "mean cell volume"],
    },
    "MCH": {
        "display_name": "MCH",
        "category": "Complete Blood Count (CBC)",
        "default_unit": "pg",
        "plausible_range": (10.0, 55.0),
        "aliases": ["mch", "mean corpuscular hemoglobin", "mean cell hemoglobin"],
    },
    "MCHC": {
        "display_name": "MCHC",
        "category": "Complete Blood Count (CBC)",
        "default_unit": "g/dL",
        "plausible_range": (20.0, 45.0),
        "aliases": ["mchc", "mean corpuscular hemoglobin concentration", "mche", "mchc"],
    },
    "RDW_CV": {
        "display_name": "RDW-CV",
        "category": "Complete Blood Count (CBC)",
        "default_unit": "%",
        "plausible_range": (5.0, 40.0),
        "aliases": ["rdw-cv", "rdw cv", "row-cv", "red cell distribution width cv"],
    },
    "RDW_SD": {
        "display_name": "RDW-SD",
        "category": "Complete Blood Count (CBC)",
        "default_unit": "fL",
        "plausible_range": (20.0, 100.0),
        "aliases": ["rdw-sd", "rdw sd", "row-sd", "red cell distribution width sd"],
    },
    "PLATELET_COUNT": {
        "display_name": "Platelet Count",
        "category": "Complete Blood Count (CBC)",
        "default_unit": "cells/cumm",
        "plausible_range": (5000.0, 1500000.0),
        "aliases": ["platelet count", "platelets", "plt", "plateiet count", "thrombocyte count"],
    },
    "PCT": {
        "display_name": "PCT (Plateletcrit)",
        "category": "Complete Blood Count (CBC)",
        "default_unit": "%",
        "plausible_range": (0.01, 5.0),
        "aliases": ["pct", "plateletcrit"],
    },
    "MPV": {
        "display_name": "MPV",
        "category": "Complete Blood Count (CBC)",
        "default_unit": "fL",
        "plausible_range": (3.0, 20.0),
        "aliases": ["mpv", "mean platelet volume"],
    },
    "PDW": {
        "display_name": "PDW",
        "category": "Complete Blood Count (CBC)",
        "default_unit": "fL",
        "plausible_range": (5.0, 35.0),
        "aliases": ["pdw", "platelet distribution width"],
    },
    "ESR": {
        "display_name": "ESR",
        "category": "Complete Blood Count (CBC)",
        "default_unit": "mm/hr",
        "plausible_range": (0.0, 160.0),
        "aliases": ["esr", "erythrocyte sedimentation rate"],
    },

    # 2. Lipid Profile
    "TOTAL_CHOLESTEROL": {
        "display_name": "Total Cholesterol",
        "category": "Lipid Profile",
        "default_unit": "mg/dL",
        "plausible_range": (50.0, 800.0),
        "aliases": ["total cholesterol", "cholesterol total", "serum cholesterol", "cholesterol", "cholestrol"],
    },
    "HDL_CHOLESTEROL": {
        "display_name": "HDL Cholesterol",
        "category": "Lipid Profile",
        "default_unit": "mg/dL",
        "plausible_range": (10.0, 160.0),
        "aliases": ["hdl cholesterol", "hdl", "high density lipoprotein", "hdl-c"],
    },
    "LDL_CHOLESTEROL": {
        "display_name": "LDL Cholesterol",
        "category": "Lipid Profile",
        "default_unit": "mg/dL",
        "plausible_range": (15.0, 600.0),
        "aliases": ["ldl cholesterol", "ldl", "low density lipoprotein", "ldl-c"],
    },
    "VLDL_CHOLESTEROL": {
        "display_name": "VLDL Cholesterol",
        "category": "Lipid Profile",
        "default_unit": "mg/dL",
        "plausible_range": (2.0, 200.0),
        "aliases": ["vldl cholesterol", "vldl", "very low density lipoprotein"],
    },
    "TRIGLYCERIDES": {
        "display_name": "Triglycerides",
        "category": "Lipid Profile",
        "default_unit": "mg/dL",
        "plausible_range": (20.0, 3000.0),
        "aliases": ["triglycerides", "serum triglycerides", "triglyceride", "tgl", "tg"],
    },
    "NON_HDL_CHOLESTEROL": {
        "display_name": "Non-HDL Cholesterol",
        "category": "Lipid Profile",
        "default_unit": "mg/dL",
        "plausible_range": (20.0, 700.0),
        "aliases": ["non-hdl cholesterol", "non hdl cholesterol"],
    },
    "TC_HDL_RATIO": {
        "display_name": "TC / HDL Ratio",
        "category": "Lipid Profile",
        "default_unit": "ratio",
        "plausible_range": (1.0, 20.0),
        "aliases": ["tc hdl ratio", "cholesterol hdl ratio", "total cholesterol / hdl ratio"],
    },
    "LDL_HDL_RATIO": {
        "display_name": "LDL / HDL Ratio",
        "category": "Lipid Profile",
        "default_unit": "ratio",
        "plausible_range": (0.2, 15.0),
        "aliases": ["ldl hdl ratio", "ldl / hdl ratio"],
    },

    # 3. Thyroid Function Test
    "TSH": {
        "display_name": "TSH (Thyroid Stimulating Hormone)",
        "category": "Thyroid Function Test (T3, T4, TSH)",
        "default_unit": "mIU/L",
        "plausible_range": (0.001, 200.0),
        "aliases": ["tsh", "thyroid stimulating hormone", "serum tsh", "thyrotropin", "tsh ultrasensitive"],
    },
    "T3": {
        "display_name": "Total T3",
        "category": "Thyroid Function Test (T3, T4, TSH)",
        "default_unit": "ng/dL",
        "plausible_range": (10.0, 800.0),
        "aliases": ["t3", "total t3", "triiodothyronine", "serum t3"],
    },
    "T4": {
        "display_name": "Total T4",
        "category": "Thyroid Function Test (T3, T4, TSH)",
        "default_unit": "ug/dL",
        "plausible_range": (0.5, 40.0),
        "aliases": ["t4", "total t4", "thyroxine", "serum t4"],
    },
    "FREE_T3": {
        "display_name": "Free T3 (FT3)",
        "category": "Thyroid Function Test (T3, T4, TSH)",
        "default_unit": "pg/mL",
        "plausible_range": (0.5, 30.0),
        "aliases": ["free t3", "ft3", "free triiodothyronine"],
    },
    "FREE_T4": {
        "display_name": "Free T4 (FT4)",
        "category": "Thyroid Function Test (T3, T4, TSH)",
        "default_unit": "ng/dL",
        "plausible_range": (0.1, 15.0),
        "aliases": ["free t4", "ft4", "free thyroxine"],
    },

    # 4. Liver Function Test (LFT)
    "TOTAL_BILIRUBIN": {
        "display_name": "Total Bilirubin",
        "category": "Liver Function Test (LFT)",
        "default_unit": "mg/dL",
        "plausible_range": (0.05, 40.0),
        "aliases": ["total bilirubin", "bilirubin total", "serum bilirubin total", "serum bilirubin"],
    },
    "DIRECT_BILIRUBIN": {
        "display_name": "Direct Bilirubin",
        "category": "Liver Function Test (LFT)",
        "default_unit": "mg/dL",
        "plausible_range": (0.0, 30.0),
        "aliases": ["direct bilirubin", "bilirubin direct", "conjugated bilirubin"],
    },
    "INDIRECT_BILIRUBIN": {
        "display_name": "Indirect Bilirubin",
        "category": "Liver Function Test (LFT)",
        "default_unit": "mg/dL",
        "plausible_range": (0.0, 30.0),
        "aliases": ["indirect bilirubin", "bilirubin indirect", "unconjugated bilirubin"],
    },
    "AST": {
        "display_name": "SGOT (AST)",
        "category": "Liver Function Test (LFT)",
        "default_unit": "U/L",
        "plausible_range": (1.0, 5000.0),
        "aliases": ["sgot", "ast", "sgot (ast)", "aspartate aminotransferase", "aspartate transaminase"],
    },
    "ALT": {
        "display_name": "SGPT (ALT)",
        "category": "Liver Function Test (LFT)",
        "default_unit": "U/L",
        "plausible_range": (1.0, 5000.0),
        "aliases": ["sgpt", "alt", "sgpt (alt)", "alanine aminotransferase", "alanine transaminase"],
    },
    "ALP": {
        "display_name": "Alkaline Phosphatase (ALP)",
        "category": "Liver Function Test (LFT)",
        "default_unit": "U/L",
        "plausible_range": (5.0, 3000.0),
        "aliases": ["alkaline phosphatase", "alp", "serum alkaline phosphatase", "alk phosphatase"],
    },
    "GGT": {
        "display_name": "GGT",
        "category": "Liver Function Test (LFT)",
        "default_unit": "U/L",
        "plausible_range": (1.0, 2000.0),
        "aliases": ["ggt", "gamma glutamyl transferase", "ggtp"],
    },
    "TOTAL_PROTEIN": {
        "display_name": "Total Protein",
        "category": "Liver Function Test (LFT)",
        "default_unit": "g/dL",
        "plausible_range": (2.0, 15.0),
        "aliases": ["total protein", "serum total protein", "total proteins"],
    },
    "ALBUMIN": {
        "display_name": "Serum Albumin",
        "category": "Liver Function Test (LFT)",
        "default_unit": "g/dL",
        "plausible_range": (1.0, 8.0),
        "aliases": ["albumin", "serum albumin"],
    },
    "GLOBULIN": {
        "display_name": "Serum Globulin",
        "category": "Liver Function Test (LFT)",
        "default_unit": "g/dL",
        "plausible_range": (0.5, 10.0),
        "aliases": ["globulin", "serum globulin"],
    },
    "AG_RATIO": {
        "display_name": "A/G Ratio",
        "category": "Liver Function Test (LFT)",
        "default_unit": "ratio",
        "plausible_range": (0.2, 5.0),
        "aliases": ["a/g ratio", "albumin globulin ratio", "a g ratio"],
    },

    # 5. Kidney Function Test (KFT/RFT)
    "CREATININE": {
        "display_name": "Serum Creatinine",
        "category": "Kidney Function Test (KFT/RFT)",
        "default_unit": "mg/dL",
        "plausible_range": (0.1, 30.0),
        "aliases": ["creatinine", "serum creatinine", "creatinine serum", "blood creatinine", "creatininee"],
    },
    "UREA": {
        "display_name": "Blood Urea",
        "category": "Kidney Function Test (KFT/RFT)",
        "default_unit": "mg/dL",
        "plausible_range": (2.0, 400.0),
        "aliases": ["urea", "blood urea", "serum urea"],
    },
    "BUN": {
        "display_name": "Blood Urea Nitrogen (BUN)",
        "category": "Kidney Function Test (KFT/RFT)",
        "default_unit": "mg/dL",
        "plausible_range": (1.0, 200.0),
        "aliases": ["bun", "blood urea nitrogen", "urea nitrogen"],
    },
    "URIC_ACID": {
        "display_name": "Serum Uric Acid",
        "category": "Kidney Function Test (KFT/RFT)",
        "default_unit": "mg/dL",
        "plausible_range": (0.5, 25.0),
        "aliases": ["uric acid", "serum uric acid"],
    },
    "EGFR": {
        "display_name": "eGFR",
        "category": "Kidney Function Test (KFT/RFT)",
        "default_unit": "mL/min/1.73m2",
        "plausible_range": (2.0, 200.0),
        "aliases": ["egfr", "estimated gfr", "estimated glomerular filtration rate"],
    },

    # 6. Urine Routine Examination
    "URINE_COLOR": {
        "display_name": "Urine Color",
        "category": "Urine Routine Examination",
        "default_unit": "",
        "qualitative": True,
        "aliases": ["urine color", "urine colour", "colour", "color"],
    },
    "URINE_APPEARANCE": {
        "display_name": "Urine Appearance",
        "category": "Urine Routine Examination",
        "default_unit": "",
        "qualitative": True,
        "aliases": ["urine appearance", "appearance", "transparency", "turbidity"],
    },
    "URINE_PH": {
        "display_name": "Urine pH",
        "category": "Urine Routine Examination",
        "default_unit": "",
        "plausible_range": (3.5, 10.0),
        "aliases": ["urine ph", "ph", "reaction"],
    },
    "URINE_SPECIFIC_GRAVITY": {
        "display_name": "Urine Specific Gravity",
        "category": "Urine Routine Examination",
        "default_unit": "",
        "plausible_range": (1.000, 1.050),
        "aliases": ["specific gravity", "urine specific gravity", "sp gravity"],
    },
    "URINE_PROTEIN": {
        "display_name": "Urine Protein (Albumin)",
        "category": "Urine Routine Examination",
        "default_unit": "",
        "qualitative": True,
        "aliases": ["urine protein", "urine albumin", "protein"],
    },
    "URINE_GLUCOSE": {
        "display_name": "Urine Sugar (Glucose)",
        "category": "Urine Routine Examination",
        "default_unit": "",
        "qualitative": True,
        "aliases": ["urine sugar", "urine glucose", "glucose urine", "sugar"],
    },
    "URINE_KETONES": {
        "display_name": "Urine Ketones",
        "category": "Urine Routine Examination",
        "default_unit": "",
        "qualitative": True,
        "aliases": ["urine ketones", "ketone bodies", "ketones"],
    },
    "URINE_BILIRUBIN": {
        "display_name": "Urine Bilirubin",
        "category": "Urine Routine Examination",
        "default_unit": "",
        "qualitative": True,
        "aliases": ["urine bilirubin", "bile pigments"],
    },
    "URINE_UROBILINOGEN": {
        "display_name": "Urine Urobilinogen",
        "category": "Urine Routine Examination",
        "default_unit": "",
        "qualitative": True,
        "aliases": ["urobilinogen", "urine urobilinogen"],
    },
    "URINE_BLOOD": {
        "display_name": "Urine Blood",
        "category": "Urine Routine Examination",
        "default_unit": "",
        "qualitative": True,
        "aliases": ["urine blood", "occult blood", "blood urine"],
    },
    "URINE_NITRITE": {
        "display_name": "Urine Nitrite",
        "category": "Urine Routine Examination",
        "default_unit": "",
        "qualitative": True,
        "aliases": ["nitrite", "urine nitrite", "nitrites"],
    },
    "URINE_LEUKOCYTES": {
        "display_name": "Leukocyte Esterase",
        "category": "Urine Routine Examination",
        "default_unit": "",
        "qualitative": True,
        "aliases": ["leukocyte esterase", "leucocyte esterase", "urine leukocytes"],
    },
    "URINE_PUS_CELLS": {
        "display_name": "Urine Pus Cells",
        "category": "Urine Routine Examination",
        "default_unit": "/hpf",
        "plausible_range": (0.0, 200.0),
        "aliases": ["pus cells", "urine pus cells", "wbc / hpf"],
    },
    "URINE_EPITHELIAL_CELLS": {
        "display_name": "Urine Epithelial Cells",
        "category": "Urine Routine Examination",
        "default_unit": "/hpf",
        "plausible_range": (0.0, 200.0),
        "aliases": ["epithelial cells", "urine epithelial cells"],
    },
    "URINE_RBC": {
        "display_name": "Urine RBC",
        "category": "Urine Routine Examination",
        "default_unit": "/hpf",
        "plausible_range": (0.0, 200.0),
        "aliases": ["urine rbc", "red blood cells urine", "rbc / hpf"],
    },

    # 7. Blood Sugar Tests
    "FASTING_GLUCOSE": {
        "display_name": "Fasting Blood Sugar (FBS)",
        "category": "Blood Sugar Tests (FBS, RBS, HbA1c)",
        "default_unit": "mg/dL",
        "plausible_range": (20.0, 800.0),
        "aliases": ["fasting blood sugar", "fbs", "fasting glucose", "fasting plasma glucose", "blood glucose fasting"],
    },
    "PP_GLUCOSE": {
        "display_name": "Post Prandial Blood Sugar (PPBS)",
        "category": "Blood Sugar Tests (FBS, RBS, HbA1c)",
        "default_unit": "mg/dL",
        "plausible_range": (20.0, 900.0),
        "aliases": ["post prandial blood sugar", "ppbs", "postprandial glucose", "pp blood sugar"],
    },
    "RANDOM_GLUCOSE": {
        "display_name": "Random Blood Sugar (RBS)",
        "category": "Blood Sugar Tests (FBS, RBS, HbA1c)",
        "default_unit": "mg/dL",
        "plausible_range": (20.0, 900.0),
        "aliases": ["random blood sugar", "rbs", "random glucose", "random plasma glucose", "blood sugar random"],
    },
    "HBA1C": {
        "display_name": "HbA1c (Glycated Hemoglobin)",
        "category": "Blood Sugar Tests (FBS, RBS, HbA1c)",
        "default_unit": "%",
        "plausible_range": (2.5, 22.0),
        "aliases": ["hba1c", "glycated hemoglobin", "glycosylated hemoglobin", "hemoglobin a1c", "a1c"],
    },
    "ESTIMATED_AVG_GLUCOSE": {
        "display_name": "Estimated Average Glucose (eAG)",
        "category": "Blood Sugar Tests (FBS, RBS, HbA1c)",
        "default_unit": "mg/dL",
        "plausible_range": (40.0, 600.0),
        "aliases": ["estimated average glucose", "eag", "mean blood glucose"],
    },

    # 8. Vitamin D Test
    "VITAMIN_D": {
        "display_name": "Vitamin D (25-OH)",
        "category": "Vitamin D Test",
        "default_unit": "ng/mL",
        "plausible_range": (1.0, 300.0),
        "aliases": ["vitamin d", "25 oh vitamin d", "25-oh vitamin d", "25 hydroxy vitamin d", "vitamin d total", "vit d"],
    },

    # 9. Vitamin B12 Test
    "VITAMIN_B12": {
        "display_name": "Vitamin B12",
        "category": "Vitamin B12 Test",
        "default_unit": "pg/mL",
        "plausible_range": (30.0, 5000.0),
        "aliases": ["vitamin b12", "vit b12", "cyanocobalamin", "cobalamin", "serum vitamin b12"],
    },

    # 10. Electrolyte Tests
    "SODIUM": {
        "display_name": "Serum Sodium (Na+)",
        "category": "Electrolyte Tests",
        "default_unit": "mEq/L",
        "plausible_range": (80.0, 200.0),
        "aliases": ["sodium", "serum sodium", "na"],
    },
    "POTASSIUM": {
        "display_name": "Serum Potassium (K+)",
        "category": "Electrolyte Tests",
        "default_unit": "mEq/L",
        "plausible_range": (1.0, 12.0),
        "aliases": ["potassium", "serum potassium", "k"],
    },
    "CHLORIDE": {
        "display_name": "Serum Chloride (Cl-)",
        "category": "Electrolyte Tests",
        "default_unit": "mEq/L",
        "plausible_range": (50.0, 160.0),
        "aliases": ["chloride", "serum chloride", "cl"],
    },
    "CALCIUM": {
        "display_name": "Serum Calcium",
        "category": "Electrolyte Tests",
        "default_unit": "mg/dL",
        "plausible_range": (2.0, 20.0),
        "aliases": ["calcium", "serum calcium", "total calcium"],
    },
    "BICARBONATE": {
        "display_name": "Serum Bicarbonate (HCO3-)",
        "category": "Electrolyte Tests",
        "default_unit": "mEq/L",
        "plausible_range": (5.0, 60.0),
        "aliases": ["bicarbonate", "serum bicarbonate", "hco3"],
    },
    "MAGNESIUM": {
        "display_name": "Serum Magnesium",
        "category": "Electrolyte Tests",
        "default_unit": "mg/dL",
        "plausible_range": (0.3, 10.0),
        "aliases": ["magnesium", "serum magnesium"],
    },
}


# Targeted OCR label corrections when OCR mangles short medical abbreviations
OCR_TOKEN_CORRECTIONS = {
    "row-cv": "rdw-cv",
    "row cv": "rdw-cv",
    "row-sd": "rdw-sd",
    "row sd": "rdw-sd",
    "mche": "mchc",
    "mchc": "mchc",
    "haemoglohin": "haemoglobin",
    "hemoglohin": "hemoglobin",
    "cholestrol": "cholesterol",
    "plateiet": "platelet",
    "creatininee": "creatinine",
    "totai": "total",
}


def preprocess_test_label(text: str) -> str:
    """Clean and normalize a candidate medical test label extracted from OCR."""
    cleaned = str(text or "").lower().strip()
    cleaned = re.sub(r"[|:;•·]+", " ", cleaned)
    cleaned = re.sub(r"[^a-z0-9/\-\s]", " ", cleaned)
    cleaned = re.sub(r"\s+", " ", cleaned).strip()

    for wrong, fixed in OCR_TOKEN_CORRECTIONS.items():
        if cleaned == wrong or wrong in cleaned:
            cleaned = cleaned.replace(wrong, fixed)

    return cleaned


def _best_alias_similarity(cleaned_text: str, canonical_code: str) -> float:
    info = TEST_CATALOG.get(canonical_code)
    if not info or not cleaned_text:
        return 0.0
    best = 0.0
    for alias in info.get("aliases", []):
        if cleaned_text == alias:
            return 1.0
        ratio = SequenceMatcher(None, cleaned_text, alias).ratio()
        if ratio > best:
            best = ratio
    return best


def predict_test_name(text: str, full_line: str = "") -> dict:
    """
    Predict canonical medical test name using the locally trained TF-IDF + LogisticRegression model,
    then validate prediction confidence and similarity before accepting it.
    """
    model = get_model()
    cleaned = preprocess_test_label(text)

    if not cleaned or len(cleaned) < 2:
        return {
            "test_name": "UNKNOWN",
            "display_name": text.strip() or "Unknown Test",
            "category": "Other Supported Lab Report",
            "confidence": 0.0,
            "second_best_confidence": 0.0,
            "is_non_test": True,
            "is_unknown": True,
            "is_confident": False,
            "needs_review": True,
            "match_source": "Empty/Invalid",
        }

    # Handle well-known short CBC OCR corruptions with full-line context clues
    # e.g., "cv 80.00 81-101 f." -> MCV, "pv 8 75-115 fl" -> MPV, "pow 9" -> PDW, "het 40 40-50 %" -> HCT
    line_lower = (full_line or "").lower()
    forced_ocr_alias = None
    if cleaned == "het" and ("%" in line_lower or re.search(r"\b[34]\d\s*[-–]\s*[45]\d\b", line_lower)):
        forced_ocr_alias = ("HCT", "OCR Alias (Het -> Hct)")
    elif cleaned == "cv" and ("f." in line_lower or "fl" in line_lower or re.search(r"\b[789]\d\s*[-–]\s*10\d\b", line_lower)):
        forced_ocr_alias = ("MCV", "OCR Alias (cv -> MCV)")
    elif cleaned == "pv" and ("fl" in line_lower or "f." in line_lower):
        forced_ocr_alias = ("MPV", "OCR Alias (pv -> MPV)")
    elif cleaned == "pow" and re.search(r"\b\d+(?:\.\d+)?\b", line_lower):
        forced_ocr_alias = ("PDW", "OCR Alias (POW -> PDW)")

    if forced_ocr_alias:
        code, reason = forced_ocr_alias
        info = TEST_CATALOG[code]
        return {
            "test_name": code,
            "display_name": info["display_name"],
            "category": info["category"],
            "confidence": 45.0,  # Intentionally capped so OCR-corrupted short labels trigger Review Required
            "second_best_confidence": 0.0,
            "is_non_test": False,
            "is_unknown": False,
            "is_confident": False,
            "needs_review": True,
            "match_source": reason,
        }

    probabilities = model.predict_proba([cleaned])[0]
    sorted_indices = probabilities.argsort()[::-1]
    best_idx = sorted_indices[0]
    second_idx = sorted_indices[1] if len(sorted_indices) > 1 else best_idx

    prediction = str(model.classes_[best_idx])
    prob1 = float(probabilities[best_idx])
    prob2 = float(probabilities[second_idx]) if len(sorted_indices) > 1 else 0.0
    confidence_pct = round(prob1 * 100.0, 2)
    second_pct = round(prob2 * 100.0, 2)

    if prediction == "NON_TEST" and prob1 >= 0.18:
        return {
            "test_name": "NON_TEST",
            "display_name": text.strip(),
            "category": "Header/Metadata",
            "confidence": confidence_pct,
            "second_best_confidence": second_pct,
            "is_non_test": True,
            "is_unknown": False,
            "is_confident": False,
            "needs_review": False,
            "match_source": "ML Non-Test Filter",
        }

    if prediction == "NON_TEST":
        return {
            "test_name": "UNKNOWN",
            "display_name": text.strip() or "Unknown Test",
            "category": "Other Supported Lab Report",
            "confidence": confidence_pct,
            "second_best_confidence": second_pct,
            "is_non_test": False,
            "is_unknown": True,
            "is_confident": False,
            "needs_review": True,
            "match_source": "Unknown (Low ML Confidence)",
        }

    catalog_info = TEST_CATALOG.get(prediction, {})
    display_name = catalog_info.get("display_name", prediction.replace("_", " ").title())
    category = catalog_info.get("category", "Other Supported Lab Report")

    alias_sim = _best_alias_similarity(cleaned, prediction)
    margin = prob1 - prob2

    # Confidence & validation strategy:
    # - Very low probability (< 25%) or very low similarity with low probability => Unknown
    # - Medium probability (25%-55%) or tight margin (< 8%) without exact alias match => Review Required
    # - High probability (>= 55%) or exact/near-exact alias (>= 0.88) with >= 38% => Confident
    is_unknown = False
    if prob1 < 0.22 and alias_sim < 0.65:
        is_unknown = True
        is_confident = False
        needs_review = True
        match_source = "Unknown (Low ML Confidence)"
    elif alias_sim == 1.0 and prob1 >= 0.30:
        is_confident = True
        needs_review = False
        match_source = "ML + Exact Alias"
    elif prob1 >= 0.55 and (margin >= 0.08 or alias_sim >= 0.72):
        is_confident = True
        needs_review = False
        match_source = "ML Confident"
    elif alias_sim >= 0.86 and prob1 >= 0.35:
        is_confident = True
        needs_review = False
        match_source = "ML + Fuzzy Match"
    else:
        is_confident = False
        needs_review = True
        match_source = "ML Low Confidence (Review Required)"

    return {
        "test_name": "UNKNOWN" if is_unknown else prediction,
        "display_name": text.strip() if is_unknown else display_name,
        "category": "Other Supported Lab Report" if is_unknown else category,
        "confidence": confidence_pct,
        "second_best_confidence": second_pct,
        "is_non_test": False,
        "is_unknown": is_unknown,
        "is_confident": is_confident,
        "needs_review": needs_review,
        "match_source": match_source,
    }
