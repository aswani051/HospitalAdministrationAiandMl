from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.db import transaction
from django.shortcuts import get_object_or_404, redirect, render
from django.views.decorators.http import require_POST

from .analysis import MEDICAL_DISCLAIMER, analyze_medical_report
from .forms import MedicalReportForm
from .models import MedicalReport, MedicalTestResult, ReportAnalysisHistory
from .utils import extract_text_from_report


def _build_legacy_results(report: MedicalReport) -> list[dict]:
    """Normalize legacy JSON analysis_result entries when structured MedicalTestResult rows are absent."""
    raw_items = report.analysis_result if isinstance(report.analysis_result, list) else []
    normalized = []
    for item in raw_items:
        if not isinstance(item, dict):
            continue
        ref_low = item.get("reference_low")
        ref_high = item.get("reference_high")
        if item.get("reference_range_text"):
            ref_text = item["reference_range_text"]
        elif ref_low is not None and ref_high is not None:
            ref_text = f"{ref_low} - {ref_high}"
        else:
            ref_text = "Not specified"

        status = item.get("status") or MedicalTestResult.STATUS_REVIEW
        if status in {"Check OCR", "Range unavailable"}:
            status = MedicalTestResult.STATUS_REVIEW

        val = item.get("value")
        normalized.append({
            "test_name": item.get("test_name") or item.get("test") or "Unknown Test",
            "category": item.get("category") or report.report_type,
            "result_text": item.get("result_text") or (str(val) if val is not None else "N/A"),
            "unit": item.get("unit") or "",
            "reference_range_text": ref_text,
            "status": status,
            "ml_confidence": item.get("ml_confidence"),
            "match_source": item.get("match_source") or "Legacy Parser",
            "warning_note": item.get("warning_note") or "",
        })
    return normalized


def _build_summary(report: MedicalReport, test_rows: list) -> dict:
    """Return report summary counts, computing them from rows for legacy records."""
    if isinstance(report.summary, dict) and report.summary.get("total_tests") is not None:
        summary = dict(report.summary)
        summary.setdefault("disclaimer", MEDICAL_DISCLAIMER)
        summary.setdefault("detected_category", report.detected_category or report.report_type)
        return summary

    total = len(test_rows)
    normal = sum(1 for r in test_rows if (r.status if hasattr(r, "status") else r.get("status")) == "Normal")
    low = sum(1 for r in test_rows if (r.status if hasattr(r, "status") else r.get("status")) == "Low")
    high = sum(1 for r in test_rows if (r.status if hasattr(r, "status") else r.get("status")) == "High")
    review = sum(
        1 for r in test_rows
        if (r.status if hasattr(r, "status") else r.get("status")) == "Review Required"
    )
    return {
        "total_tests": total,
        "normal_count": normal,
        "low_count": low,
        "high_count": high,
        "review_count": review,
        "abnormal_count": low + high,
        "detected_category": report.detected_category or report.report_type,
        "disclaimer": MEDICAL_DISCLAIMER,
    }


@login_required
def report_dashboard(request):
    if request.method == "POST":
        form = MedicalReportForm(request.POST, request.FILES)
        if form.is_valid():
            uploaded_file = form.cleaned_data["report_file"]
            report = form.save(commit=False)
            report.patient = request.user
            report.original_filename = uploaded_file.name
            report.analysis_status = MedicalReport.STATUS_PENDING
            report.save()

            ReportAnalysisHistory.objects.create(
                patient=request.user,
                report=report,
                report_name=report.display_filename,
                report_type=report.report_type,
                action=ReportAnalysisHistory.ACTION_UPLOADED,
                status=MedicalReport.STATUS_PENDING,
                details="Report uploaded and queued for OCR and ML analysis.",
            )

            extraction = extract_text_from_report(report.report_file.path)
            analysis = analyze_medical_report(
                extracted_text=extraction.get("text", ""),
                selected_report_type=report.report_type,
                extraction_warnings=extraction.get("warnings", []),
            )

            with transaction.atomic():
                report.extracted_text = extraction.get("text", "")
                report.extraction_method = extraction.get("method", "")
                report.detected_category = analysis["detected_category"]
                report.analysis_status = analysis["analysis_status"]
                report.analysis_result = analysis["results"]
                report.warnings = analysis["warnings"]
                report.summary = analysis["summary"]
                report.save(
                    update_fields=[
                        "extracted_text",
                        "extraction_method",
                        "detected_category",
                        "analysis_status",
                        "analysis_result",
                        "warnings",
                        "summary",
                        "updated_at",
                    ]
                )

                test_objects = [
                    MedicalTestResult(
                        report=report,
                        raw_line=item["raw_line"],
                        raw_test_name=item["raw_test_name"],
                        test_name=item["test_name"],
                        canonical_code=item["canonical_code"],
                        category=item["category"],
                        result_value=item["result_value"],
                        result_text=item["result_text"],
                        unit=item["unit"],
                        reference_low=item["reference_low"],
                        reference_high=item["reference_high"],
                        reference_range_text=item["reference_range_text"],
                        status=item["status"],
                        ml_confidence=item["ml_confidence"],
                        match_source=item["match_source"],
                        warning_note=item["warning_note"],
                        order_index=idx,
                    )
                    for idx, item in enumerate(analysis["results"])
                ]
                if test_objects:
                    MedicalTestResult.objects.bulk_create(test_objects)

                history_action = (
                    ReportAnalysisHistory.ACTION_FAILED
                    if report.analysis_status == MedicalReport.STATUS_FAILED
                    else ReportAnalysisHistory.ACTION_ANALYZED
                )
                ReportAnalysisHistory.objects.create(
                    patient=request.user,
                    report=report,
                    report_name=report.display_filename,
                    report_type=report.detected_category or report.report_type,
                    action=history_action,
                    status=report.analysis_status,
                    details=(
                        f"Extracted {analysis['summary']['total_tests']} test(s) via "
                        f"{report.extraction_method or 'OCR/PDF'}."
                    ),
                )

            request.session["last_uploaded_report_id"] = report.id
            total_found = analysis["summary"]["total_tests"]
            if total_found > 0:
                messages.success(
                    request,
                    f"Report '{report.display_filename}' analyzed: {total_found} test parameter(s) extracted.",
                )
            else:
                messages.warning(
                    request,
                    f"Report '{report.display_filename}' was uploaded, but no structured test values could be automatically extracted.",
                )
            return redirect("report_analysis:dashboard")
        else:
            messages.error(
                request,
                "Could not upload report. Please check the file format (PDF, JPG, JPEG, PNG) and size (max 10 MB).",
            )
    else:
        form = MedicalReportForm()

    last_report_id = request.session.pop("last_uploaded_report_id", None)
    reports = list(
        MedicalReport.objects.filter(patient=request.user)
        .prefetch_related("test_results")
        .order_by("-uploaded_at")
    )

    for r in reports:
        structured = list(r.test_results.all())
        r.display_results = structured if structured else _build_legacy_results(r)
        r.display_summary = _build_summary(r, r.display_results)

    latest_report = next((r for r in reports if r.id == last_report_id), None)

    return render(
        request,
        "report_analysis/dashboard.html",
        {
            "form": form,
            "reports": reports,
            "latest_report": latest_report,
            "total_reports": len(reports),
            "completed_reports": sum(
                1 for r in reports if r.analysis_status == MedicalReport.STATUS_COMPLETED
            ),
            "review_reports": sum(
                1 for r in reports if r.analysis_status == MedicalReport.STATUS_NEEDS_REVIEW
            ),
        },
    )


@login_required
def report_detail(request, report_id):
    report = get_object_or_404(
        MedicalReport.objects.prefetch_related("test_results"),
        id=report_id,
        patient=request.user,
    )

    structured_results = list(report.test_results.all())
    display_results = structured_results if structured_results else _build_legacy_results(report)
    summary = _build_summary(report, display_results)

    # Raw OCR text is hidden from patients by default; only authorized staff/reviewers can toggle it
    can_view_raw_ocr = bool(request.user.is_staff or request.user.is_superuser)
    show_raw_ocr = can_view_raw_ocr and request.GET.get("show_ocr") == "1"

    return render(
        request,
        "report_analysis/report_detail.html",
        {
            "report": report,
            "results": display_results,
            "summary": summary,
            "disclaimer": MEDICAL_DISCLAIMER,
            "can_view_raw_ocr": can_view_raw_ocr,
            "show_raw_ocr": show_raw_ocr,
        },
    )


@login_required
@require_POST
def delete_report(request, report_id):
    report = get_object_or_404(MedicalReport, id=report_id, patient=request.user)
    report_name = report.display_filename
    report_type = report.detected_category or report.report_type

    ReportAnalysisHistory.objects.create(
        patient=request.user,
        report=None,
        report_name=report_name,
        report_type=report_type,
        action=ReportAnalysisHistory.ACTION_DELETED,
        status="Deleted",
        details="Report deleted by patient.",
    )

    if report.report_file:
        report.report_file.delete(save=False)
    report.delete()

    messages.success(request, f"Report '{report_name}' has been deleted.")
    return redirect("report_analysis:dashboard")
