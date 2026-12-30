import re
from collections import Counter

from .ml.predict import TEST_CATALOG, predict_test_name


MEDICAL_DISCLAIMER = (
    "Informational Notice: This automated analysis is provided for patient education only. "
    "It does not constitute a medical diagnosis. Reference ranges vary by laboratory, age, and sex. "
    "All results must be verified by a qualified healthcare professional."
)

# Metadata / section header prefixes that are never lab test rows
NON_TEST_LINE_PATTERNS = [
    r"^(patient\s*name|name|patient\s*id|uhid|mrn|lab\s*no|reg\.?\s*no)\b",
    r"^(age\s*/?\s*gender|age|sex|gender|dob|referred\s*by|ref\.?\s*by|doctor)\b",
    r"^(collection\s*date|sample\s*date|report\s*date|received\s*date|printed\s*on|date)\b",
    r"^(phone|mobile|tel|email|website|address|https?://|www\.)\b",
    r"^(test\s*description|test\s*name|parameter|investigation)\b",
    r"^(specimen|sample\s*type|method|instrument|department|end\s*of\s*report)\b",
    r"^(interpretation|clinical\s*significance|note|comments?|remarks?|disclaimer)\b",
    r"^(haematology|hematology|biochemistry|clinical\s*pathology|endocrinology|serology)\b",
    r"^(complete\s*blood\s*count|differential\s*leucocyte|absolute\s*leucocyte|rbc\s*indices|platelets?\s*indices)\b",
    r"^(lipid\s*profile|thyroid\s*function|liver\s*function|kidney\s*function|renal\s*function)\b",
    r"^(urine\s*routine|physical\s*examination|chemical\s*examination|microscopic\s*examination)\b",
    r"^(page\s+\d+|dr\.|md\b|mbbs\b|pathologist|technician)",
]

QUALITATIVE_NORMAL_TERMS = {
    "negative", "absent", "nil", "none", "non-reactive", "non reactive",
    "normal", "clear", "transparent", "pale yellow", "straw", "yellow", "amber",
}

QUALITATIVE_ABNORMAL_TERMS = {
    "positive", "present", "reactive", "trace", "traces", "turbid", "cloudy", "hazy",
    "1+", "2+", "3+", "4+", "+", "++", "+++", "++++",
}

UNIT_CANONICAL_MAP = [
    (r"\b(?:million\s*/\s*(?:cumm|cu\.?\s*mm|ul|µl|mm3)|10\^6\s*/\s*ul|x\s*10\^6\s*/\s*ul)\b", "million/cumm"),
    (r"\b(?:cells\s*/\s*(?:cumm|cu\.?\s*mm)|/\s*(?:cumm|cu\.?\s*mm)|[jy]eumm|eumm)\b", "cells/cumm"),
    (r"\b(?:g\s*/\s*dl\.?|o\s*/\s*dt\.?|gm\s*/\s*dl\.?|g\s*%\b)", "g/dL"),
    (r"\b(?:mg\s*/\s*dl\.?|mg\s*%\b)", "mg/dL"),
    (r"\b(?:ng\s*/\s*dl\.?)\b", "ng/dL"),
    (r"\b(?:ng\s*/\s*ml\.?)\b", "ng/mL"),
    (r"\b(?:pg\s*/\s*ml\.?)\b", "pg/mL"),
    (r"\b(?:[uµ]g\s*/\s*dl\.?|mcg\s*/\s*dl\.?)\b", "ug/dL"),
    (r"\b(?:m?iu\s*/\s*l\.?|[uµ]iu\s*/\s*ml\.?|miu\s*/\s*ml\.?)\b", "mIU/L"),
    (r"\b(?:meq\s*/\s*l\.?|mmol\s*/\s*l\.?)\b", "mEq/L"),
    (r"\b(?:u\s*/\s*l\.?|iu\s*/\s*l\.?)\b", "U/L"),
    (r"\b(?:ml\s*/\s*min(?:\s*/\s*1\.?73\s*m2)?)\b", "mL/min/1.73m2"),
    (r"\b(?:mm\s*/\s*hr\.?|mm\s*/\s*1st\s*hr)\b", "mm/hr"),
    (r"\b(?:/\s*hpf|cells\s*/\s*hpf)\b", "/hpf"),
    (r"\b(?:fl\.?|f\.)\b", "fL"),
    (r"\b(?:pg\.?|po)\b", "pg"),
    (r"%", "%"),
]


def preprocess_report_text(raw_text: str) -> list[str]:
    """Normalize OCR/PDF text into clean candidate lines while preserving row structure."""
    if not raw_text:
        return []

    text = str(raw_text)
    text = text.replace("\r\n", "\n").replace("\r", "\n")
    text = text.replace("–", "-").replace("—", "-").replace("−", "-")
    text = text.replace("\u00a0", " ")

    lines = []
    for raw_line in text.split("\n"):
        # Replace stray OCR bullet/replacement characters with spaces
        cleaned = re.sub(r"[\ufffd•·|®©™✓✔✕✖]+", " ", raw_line)
        cleaned = re.sub(r"^[\s\W_]+(?=[A-Za-z0-9])", "", cleaned)
        cleaned = re.sub(r"\s+", " ", cleaned).strip()
        if cleaned:
            lines.append(cleaned)
    return lines


def _is_metadata_line(line: str) -> bool:
    low = line.lower().strip()
    if len(low) < 3:
        return True
    for pat in NON_TEST_LINE_PATTERNS:
        if re.search(pat, low, re.IGNORECASE):
            return True
    return False


def _normalize_unit(tail_text: str, catalog_unit: str = "") -> str:
    if not tail_text:
        return ""
    low = tail_text.lower()
    for pattern, canonical in UNIT_CANONICAL_MAP:
        if re.search(pattern, low, re.IGNORECASE):
            return canonical
    # In OCR blood reports '%' is sometimes read as '*'
    if catalog_unit == "%" and "*" in tail_text:
        return "%"
    return ""


def _parse_number(num_str: str) -> float | None:
    if not num_str:
        return None
    cleaned = num_str.replace(",", "").strip()
    try:
        return float(cleaned)
    except ValueError:
        return None


def _extract_reference_range(after_value: str) -> tuple[float | None, float | None, str, str]:
    """
    Extract printed reference range from the portion of the line after the test value.
    Returns (ref_low, ref_high, ref_text, remaining_tail_for_unit).
    Never invents missing ranges.
    """
    text = after_value.strip()
    if not text:
        return None, None, "", ""

    # 1. Two-sided numeric range: e.g. "13 - 17", "13.0-17.0", "150,000 - 410,000", "(3.5 - 5.5)"
    two_sided = re.search(
        r"[\(\[]?\s*(\d[\d,]*(?:\.\d+)?)\s*(?:-|to)\s*(\d[\d,]*(?:\.\d+)?)\s*[\)\]]?",
        text,
        re.IGNORECASE,
    )
    if two_sided:
        low = _parse_number(two_sided.group(1))
        high = _parse_number(two_sided.group(2))
        if low is not None and high is not None:
            ref_text = f"{two_sided.group(1).replace(',', '')} - {two_sided.group(2).replace(',', '')}"
            tail = (text[:two_sided.start()] + " " + text[two_sided.end():]).strip()
            return low, high, ref_text, tail

    # 2. Upper-bound numeric range: "< 200", "<= 5.7", "Up to 40", "Below 100"
    upper_only = re.search(
        r"[\(\[]?\s*(?:<=|<|up\s*to|below|less\s*than)\s*(\d[\d,]*(?:\.\d+)?)\s*[\)\]]?",
        text,
        re.IGNORECASE,
    )
    if upper_only:
        high = _parse_number(upper_only.group(1))
        if high is not None:
            ref_text = f"< {upper_only.group(1).replace(',', '')}"
            tail = (text[:upper_only.start()] + " " + text[upper_only.end():]).strip()
            return None, high, ref_text, tail

    # 3. Lower-bound numeric range: "> 40", ">= 30", "Above 60"
    lower_only = re.search(
        r"[\(\[]?\s*(?:>=|>|above|more\s*than|greater\s*than)\s*(\d[\d,]*(?:\.\d+)?)\s*[\)\]]?",
        text,
        re.IGNORECASE,
    )
    if lower_only:
        low = _parse_number(lower_only.group(1))
        if low is not None:
            ref_text = f"> {lower_only.group(1).replace(',', '')}"
            tail = (text[:lower_only.start()] + " " + text[lower_only.end():]).strip()
            return low, None, ref_text, tail

    # 4. Qualitative reference range: e.g. "Negative", "Absent", "Nil", "Pale Yellow", "Clear"
    qual_ref = re.search(
        r"\b(negative|absent|nil|non[- ]?reactive|normal|clear|transparent|pale\s+yellow|straw|yellow)\b",
        text,
        re.IGNORECASE,
    )
    if qual_ref:
        ref_text = qual_ref.group(1).strip().title()
        tail = (text[:qual_ref.start()] + " " + text[qual_ref.end():]).strip()
        return None, None, ref_text, tail

    return None, None, "", text


def _split_line_components(line: str) -> dict | None:
    """
    Segment a single report line into:
    raw_test_name, numeric value OR qualitative result_text, unit, reference range.
    """
    # Strip optional leading numbering like "1. " or "2) "
    working = re.sub(r"^\d{1,2}[\.\)]\s+", "", line).strip()

    # Match: <name> (<separator>) <optional < or >> <number> <rest>
    # Require explicit separator (whitespace or ':' / '=') before the numeric value so tokens
    # like T3, T4, Free T4, Vitamin B12, or HCO3 are never split mid-token.
    num_match = re.match(
        r"^((?:25[\-\s]*OH[\s\-]*)?[A-Za-z][A-Za-z0-9\(\)/,\.\-\+\*]*(?:\s+[A-Za-z0-9\(\)/,\.\-\+\*]+)*?)\s*(?:[:=]\s*|\s+)([<>]=?\s*)?(\d[\d,]*(?:\.\d+)?)(?:\s+(.*)|$)",
        working,
    )
    if num_match:
        raw_name = num_match.group(1).strip(" :-•|.")
        ineq_prefix = (num_match.group(2) or "").strip()
        num_token = num_match.group(3)
        rest = (num_match.group(4) or "").strip()

        # Avoid lines where the "test name" is just a date or address fragment
        if raw_name and not re.search(r"\b\d{2}/\d{2}/\d{2,4}\b", line):
            val = _parse_number(num_token)
            if val is not None:
                # Sometimes unit precedes reference range (e.g., "14.2 g/dL 12.0 - 16.0")
                ref_low, ref_high, ref_text, tail = _extract_reference_range(rest)
                unit = _normalize_unit(tail or rest)
                result_text = f"{ineq_prefix}{num_token.replace(',', '')}".strip()
                return {
                    "raw_test_name": raw_name,
                    "is_qualitative": False,
                    "result_value": val,
                    "result_text": result_text,
                    "has_inequality_value": bool(ineq_prefix),
                    "unit": unit,
                    "reference_low": ref_low,
                    "reference_high": ref_high,
                    "reference_range_text": ref_text,
                    "tail_text": rest,
                }

    # Check for qualitative result (e.g., Urine Protein Negative Negative)
    qual_match = re.match(
        r"^([A-Za-z][A-Za-z0-9\s\(\)/,\.\-]{1,55}?)\s*[:\-]?\s+"
        r"(pale\s+yellow|non[- ]?reactive|negative|positive|absent|present|reactive|nil|none|"
        r"trace|traces|clear|transparent|turbid|cloudy|hazy|normal|yellow|amber|[1-4]\+|\+{1,4})"
        r"(?:\s+(.*)|$)",
        working,
        re.IGNORECASE,
    )
    if qual_match:
        raw_name = qual_match.group(1).strip(" :-•|.")
        qual_val = re.sub(r"\s+", " ", qual_match.group(2).strip())
        rest = (qual_match.group(3) or "").strip()
        ref_low, ref_high, ref_text, tail = _extract_reference_range(rest)
        return {
            "raw_test_name": raw_name,
            "is_qualitative": True,
            "result_value": None,
            "result_text": qual_val.title() if not qual_val.endswith("+") else qual_val,
            "has_inequality_value": False,
            "unit": "",
            "reference_low": ref_low,
            "reference_high": ref_high,
            "reference_range_text": ref_text,
            "tail_text": rest,
        }

    return None


def _validate_and_classify_result(parsed: dict, prediction: dict) -> dict:
    """
    Validate extracted numeric/qualitative values and reference ranges against OCR corruption
    and ML confidence before classifying as Normal, Low, High, or Review Required.
    """
    code = prediction["test_name"]
    catalog_info = TEST_CATALOG.get(code, {})
    plausible = catalog_info.get("plausible_range")
    default_unit = catalog_info.get("default_unit", "")

    unit = parsed["unit"] or _normalize_unit(parsed.get("tail_text", ""), default_unit)
    if not unit and not parsed["is_qualitative"] and default_unit and not prediction["is_unknown"]:
        # Only display default unit softly? Keep extracted unit if found; otherwise fallback to catalog unit for known tests
        unit = default_unit

    ref_low = parsed["reference_low"]
    ref_high = parsed["reference_high"]
    ref_text = parsed["reference_range_text"]
    val = parsed["result_value"]
    result_text = parsed["result_text"]

    notes = []
    review_required = False

    if prediction["is_unknown"]:
        review_required = True
        notes.append("Unrecognized test name; manual review recommended.")
    elif prediction["needs_review"]:
        review_required = True
        notes.append(f"Low ML match confidence ({prediction['confidence']}%); verify test name.")

    # Qualitative classification
    if parsed["is_qualitative"]:
        val_low = result_text.lower().strip()
        ref_low_str = ref_text.lower().strip()

        if not ref_text:
            status = "Review Required"
            notes.append("Reference range not printed in report.")
        elif review_required:
            status = "Review Required"
        elif val_low == ref_low_str:
            status = "Normal"
        elif val_low in QUALITATIVE_NORMAL_TERMS and ref_low_str in QUALITATIVE_NORMAL_TERMS:
            status = "Normal"
        elif val_low in QUALITATIVE_ABNORMAL_TERMS and ref_low_str in {"negative", "absent", "nil", "non-reactive", "normal"}:
            status = "High"
            notes.append(f"Result '{result_text}' differs from expected '{ref_text}'.")
        else:
            status = "Review Required"
            notes.append("Qualitative result requires clinician review.")

        return {
            "status": status,
            "unit": unit,
            "reference_low": None,
            "reference_high": None,
            "reference_range_text": ref_text or "Not specified",
            "warning_note": " ".join(notes).strip(),
        }

    # Numeric validation
    if parsed.get("has_inequality_value"):
        review_required = True
        notes.append("Value includes inequality symbol (< or >); verify exact interpretation.")

    if ref_low is not None and ref_high is not None and ref_low > ref_high:
        review_required = True
        notes.append(
            f"Printed reference range ({ref_text}) appears OCR-corrupted (min > max). Verify original report."
        )

    if plausible and val is not None:
        p_min, p_max = plausible
        if val < p_min * 0.25 or val > p_max * 2.0:
            review_required = True
            notes.append(
                f"Extracted value ({result_text}) is outside expected physiological scale; possible OCR digit/decimal error."
            )
        low_out = ref_low is not None and (ref_low < p_min * 0.25 or ref_low > p_max * 2.0)
        high_out = ref_high is not None and (ref_high < p_min * 0.25 or ref_high > p_max * 2.0)
        if low_out or high_out:
            review_required = True
            notes.append(
                f"Reference range ({ref_text}) may have an OCR decimal omission; verify original report."
            )

    if ref_low is None and ref_high is None:
        review_required = True
        if not any("Reference range" in n for n in notes):
            notes.append("Reference range not found in report.")

    if review_required:
        status = "Review Required"
    else:
        if ref_low is not None and ref_high is not None:
            if val < ref_low:
                status = "Low"
            elif val > ref_high:
                status = "High"
            else:
                status = "Normal"
        elif ref_high is not None:
            status = "High" if val > ref_high else "Normal"
        elif ref_low is not None:
            status = "Low" if val < ref_low else "Normal"
        else:
            status = "Review Required"

    return {
        "status": status,
        "unit": unit,
        "reference_low": ref_low,
        "reference_high": ref_high,
        "reference_range_text": ref_text or "Not specified",
        "warning_note": " ".join(notes).strip(),
    }


def analyze_medical_report(extracted_text: str, selected_report_type: str = "", extraction_warnings: list[str] | None = None) -> dict:
    """
    Full medical report analysis pipeline:
    1. Preprocess OCR/PDF text into candidate lines
    2. Segment test names, values, units, and printed reference ranges
    3. Classify test names with the local TF-IDF + LogisticRegression ML model
    4. Validate against OCR corruption and confidence thresholds
    5. Compare reliable values against printed reference ranges
    """
    warnings = list(extraction_warnings or [])
    lines = preprocess_report_text(extracted_text)

    if not lines:
        warnings.append("No readable text was available for medical test analysis.")
        return {
            "detected_category": selected_report_type or "Other Supported Lab Report",
            "results": [],
            "warnings": warnings,
            "summary": {
                "total_tests": 0,
                "normal_count": 0,
                "low_count": 0,
                "high_count": 0,
                "review_count": 0,
                "abnormal_count": 0,
                "detected_category": selected_report_type or "Other Supported Lab Report",
                "disclaimer": MEDICAL_DISCLAIMER,
            },
            "analysis_status": "Failed",
        }

    results = []
    seen_keys = set()
    category_votes = Counter()

    for line in lines:
        if _is_metadata_line(line):
            continue

        parsed = _split_line_components(line)
        if not parsed:
            continue

        prediction = predict_test_name(parsed["raw_test_name"], full_line=line)
        if prediction["is_non_test"]:
            continue

        canonical_code = prediction["test_name"]
        dedup_key = (
            canonical_code if canonical_code != "UNKNOWN" else parsed["raw_test_name"].lower()
        )
        if dedup_key in seen_keys:
            continue
        seen_keys.add(dedup_key)

        evaluated = _validate_and_classify_result(parsed, prediction)

        if not prediction["is_unknown"] and prediction["category"] != "Other Supported Lab Report":
            weight = 2 if prediction["is_confident"] else 1
            category_votes[prediction["category"]] += weight

        results.append({
            "raw_line": line,
            "raw_test_name": parsed["raw_test_name"],
            "test": prediction["display_name"],
            "test_name": prediction["display_name"],
            "canonical_code": canonical_code,
            "category": prediction["category"],
            "value": parsed["result_value"] if parsed["result_value"] is not None else parsed["result_text"],
            "result_value": parsed["result_value"],
            "result_text": parsed["result_text"],
            "unit": evaluated["unit"],
            "reference_low": evaluated["reference_low"],
            "reference_high": evaluated["reference_high"],
            "reference_range_text": evaluated["reference_range_text"],
            "status": evaluated["status"],
            "ml_confidence": prediction["confidence"],
            "match_source": prediction["match_source"],
            "warning_note": evaluated["warning_note"],
        })

    if category_votes:
        detected_category = category_votes.most_common(1)[0][0]
    else:
        detected_category = selected_report_type or "Other Supported Lab Report"

    if (
        selected_report_type
        and selected_report_type != "Other Supported Lab Report"
        and category_votes
        and detected_category != selected_report_type
    ):
        warnings.append(
            f"Selected category was '{selected_report_type}', while extracted tests primarily match '{detected_category}'."
        )

    total_tests = len(results)
    normal_count = sum(1 for r in results if r["status"] == "Normal")
    low_count = sum(1 for r in results if r["status"] == "Low")
    high_count = sum(1 for r in results if r["status"] == "High")
    review_count = sum(1 for r in results if r["status"] == "Review Required")
    abnormal_count = low_count + high_count

    if total_tests == 0:
        analysis_status = "Needs Review"
        warnings.append(
            "No structured laboratory test rows could be automatically extracted from this document."
        )
    elif review_count > 0 or warnings:
        analysis_status = "Needs Review"
    else:
        analysis_status = "Completed"

    if review_count > 0:
        warnings.append(
            f"{review_count} test item(s) could not be verified automatically and are marked 'Review Required'."
        )

    summary = {
        "total_tests": total_tests,
        "normal_count": normal_count,
        "low_count": low_count,
        "high_count": high_count,
        "review_count": review_count,
        "abnormal_count": abnormal_count,
        "detected_category": detected_category,
        "disclaimer": MEDICAL_DISCLAIMER,
    }

    return {
        "detected_category": detected_category,
        "results": results,
        "warnings": warnings,
        "summary": summary,
        "analysis_status": analysis_status,
    }


def parse_cbc_report(text: str) -> list[dict]:
    """Backward-compatible wrapper returning extracted test results list."""
    return analyze_medical_report(text, selected_report_type="Complete Blood Count (CBC)")["results"]
