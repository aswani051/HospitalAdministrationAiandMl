import os
import shutil
import tempfile
from io import BytesIO

import pymupdf
from django.contrib.auth import get_user_model
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import TestCase, override_settings
from django.urls import reverse
from PIL import Image, ImageDraw, ImageFont

from .analysis import analyze_medical_report
from .forms import MedicalReportForm
from .models import MedicalReport, MedicalTestResult, ReportAnalysisHistory
from .utils import extract_text_from_report


User = get_user_model()


def _create_text_pdf_bytes(lines: list[str]) -> bytes:
    doc = pymupdf.open()
    page = doc.new_page()
    y = 50
    for line in lines:
        page.insert_text((40, y), line, fontsize=11)
        y += 18
    pdf_bytes = doc.tobytes()
    doc.close()
    return pdf_bytes


def _create_report_image_bytes(lines: list[str], fmt: str = "PNG") -> bytes:
    width = 1200
    height = max(300, 80 + len(lines) * 42)
    img = Image.new("RGB", (width, height), color=(255, 255, 255))
    draw = ImageDraw.Draw(img)
    try:
        font = ImageFont.truetype("arial.ttf", 24)
    except Exception:
        font = ImageFont.load_default()

    y = 40
    for line in lines:
        draw.text((40, y), line, fill=(0, 0, 0), font=font)
        y += 40

    buf = BytesIO()
    img.save(buf, format=fmt)
    return buf.getvalue()


def _create_scanned_pdf_bytes(lines: list[str]) -> bytes:
    img_bytes = _create_report_image_bytes(lines, fmt="PNG")
    img = Image.open(BytesIO(img_bytes))
    doc = pymupdf.open()
    page = doc.new_page(width=img.width, height=img.height)
    page.insert_image(page.rect, stream=img_bytes)
    pdf_bytes = doc.tobytes()
    doc.close()
    return pdf_bytes


class MedicalAnalysisEngineTests(TestCase):
    def test_cbc_ocr_corruption_and_safety_flagging(self):
        sample_ocr = """
        Name : MrDummy Patient ID PN2
        HAEMATOLOGY
        COMPLETE BLOOD COUNT (CBC)
        Haemoglobin 15 13-17 o/dt.
        Total Leucocyte Count 5000 4000 - 10000 Jeumm
        Neutrophils 50 40-80 *
        Lymphocytes 40 20-40 %
        RBC Count 5 45-55 sae eum
        cv 80.00 81-101 f.
        McHe 37.50 315-345 g/dl.
        Platelet Count 300000 1150000 - 410000 yeumm
        """
        res = analyze_medical_report(sample_ocr, "Complete Blood Count (CBC)")
        self.assertEqual(res["detected_category"], "Complete Blood Count (CBC)")
        by_code = {r["canonical_code"]: r for r in res["results"]}

        self.assertEqual(by_code["HEMOGLOBIN"]["status"], "Normal")
        self.assertEqual(by_code["TOTAL_WBC"]["status"], "Normal")
        self.assertEqual(by_code["NEUTROPHILS"]["status"], "Normal")
        self.assertEqual(by_code["LYMPHOCYTES"]["status"], "Normal")
        # OCR decimal omissions & inverted/corrupted ranges must be flagged Review Required
        self.assertEqual(by_code["RBC_COUNT"]["status"], "Review Required")
        self.assertEqual(by_code["MCHC"]["status"], "Review Required")
        self.assertEqual(by_code["PLATELET_COUNT"]["status"], "Review Required")
        self.assertEqual(by_code["MCV"]["status"], "Review Required")

    def test_lipid_thyroid_lft_kft_categories(self):
        lipid_text = """
        Total Cholesterol 240 mg/dL < 200
        HDL Cholesterol 35 mg/dL > 40
        LDL Cholesterol 155 mg/dL < 100
        Triglycerides 130 mg/dL < 150
        """
        lipid = analyze_medical_report(lipid_text, "Lipid Profile")
        self.assertEqual(lipid["detected_category"], "Lipid Profile")
        by_code = {r["canonical_code"]: r for r in lipid["results"]}
        self.assertEqual(by_code["TOTAL_CHOLESTEROL"]["status"], "High")
        self.assertEqual(by_code["HDL_CHOLESTEROL"]["status"], "Low")
        self.assertEqual(by_code["LDL_CHOLESTEROL"]["status"], "High")
        self.assertEqual(by_code["TRIGLYCERIDES"]["status"], "Normal")

        thyroid_text = """
        TSH 7.8 mIU/L 0.4 - 4.2
        Total T3 110 ng/dL 80 - 200
        Free T4 1.1 ng/dL 0.8 - 1.8
        """
        thyroid = analyze_medical_report(thyroid_text, "Lipid Profile")  # mismatched selection
        self.assertEqual(thyroid["detected_category"], "Thyroid Function Test (T3, T4, TSH)")
        self.assertTrue(any("Selected category was" in w for w in thyroid["warnings"]))
        t_map = {r["canonical_code"]: r for r in thyroid["results"]}
        self.assertEqual(t_map["TSH"]["status"], "High")
        self.assertEqual(t_map["T3"]["status"], "Normal")
        self.assertEqual(t_map["FREE_T4"]["status"], "Normal")

        lft_kft_text = """
        Total Bilirubin 1.8 mg/dL 0.2 - 1.2
        SGOT (AST) 32 U/L 5 - 40
        SGPT (ALT) 62 U/L 7 - 56
        Serum Creatinine 1.6 mg/dL 0.7 - 1.3
        Blood Urea 30 mg/dL 15 - 40
        eGFR 55 mL/min/1.73m2 > 60
        """
        lft_kft = analyze_medical_report(lft_kft_text, "Liver Function Test (LFT)")
        lk_map = {r["canonical_code"]: r for r in lft_kft["results"]}
        self.assertEqual(lk_map["TOTAL_BILIRUBIN"]["status"], "High")
        self.assertEqual(lk_map["AST"]["status"], "Normal")
        self.assertEqual(lk_map["ALT"]["status"], "High")
        self.assertEqual(lk_map["CREATININE"]["status"], "High")
        self.assertEqual(lk_map["UREA"]["status"], "Normal")
        self.assertEqual(lk_map["EGFR"]["status"], "Low")

    def test_urine_sugar_vitamins_electrolytes_and_unknown(self):
        urine_text = """
        Urine Color Pale Yellow Pale Yellow
        Urine Appearance Clear Clear
        Urine pH 6.0 4.5 - 8.0
        Specific Gravity 1.015 1.005 - 1.030
        Urine Protein Negative Negative
        Urine Glucose Positive Negative
        Pus Cells 12 /hpf 0 - 5
        """
        urine = analyze_medical_report(urine_text, "Urine Routine Examination")
        self.assertEqual(urine["detected_category"], "Urine Routine Examination")
        u_map = {r["canonical_code"]: r for r in urine["results"]}
        self.assertEqual(u_map["URINE_COLOR"]["status"], "Normal")
        self.assertEqual(u_map["URINE_PROTEIN"]["status"], "Normal")
        self.assertEqual(u_map["URINE_GLUCOSE"]["status"], "High")
        self.assertEqual(u_map["URINE_PUS_CELLS"]["status"], "High")

        sugar_vit_elec_text = """
        Fasting Blood Sugar 132 mg/dL 70 - 100
        HbA1c 6.9 % 4.0 - 5.6
        25-OH Vitamin D 18.5 ng/mL 30 - 100
        Vitamin B12 180 pg/mL 200 - 900
        Serum Sodium 140 mEq/L 135 - 145
        Serum Potassium 3.1 mEq/L 3.5 - 5.1
        D-Dimer 620 ng/mL 0 - 500
        """
        mixed = analyze_medical_report(sugar_vit_elec_text, "Other Supported Lab Report")
        m_map = {r["canonical_code"]: r for r in mixed["results"]}
        self.assertEqual(m_map["FASTING_GLUCOSE"]["status"], "High")
        self.assertEqual(m_map["HBA1C"]["status"], "High")
        self.assertEqual(m_map["VITAMIN_D"]["status"], "Low")
        self.assertEqual(m_map["VITAMIN_B12"]["status"], "Low")
        self.assertEqual(m_map["SODIUM"]["status"], "Normal")
        self.assertEqual(m_map["POTASSIUM"]["status"], "Low")
        # Unknown test must be preserved and flagged Review Required
        self.assertIn("UNKNOWN", m_map)
        self.assertEqual(m_map["UNKNOWN"]["status"], "Review Required")


class FileValidationAndOCRTests(TestCase):
    def setUp(self):
        self.temp_dir = tempfile.mkdtemp()

    def tearDown(self):
        shutil.rmtree(self.temp_dir, ignore_errors=True)

    def test_form_validation_rejects_bad_files(self):
        empty_pdf = SimpleUploadedFile("empty.pdf", b"", content_type="application/pdf")
        form = MedicalReportForm(
            data={"report_type": "Complete Blood Count (CBC)"},
            files={"report_file": empty_pdf},
        )
        self.assertFalse(form.is_valid())

        bad_ext = SimpleUploadedFile("report.txt", b"Hemoglobin 14", content_type="text/plain")
        form = MedicalReportForm(
            data={"report_type": "Complete Blood Count (CBC)"},
            files={"report_file": bad_ext},
        )
        self.assertFalse(form.is_valid())

        corrupt_pdf = SimpleUploadedFile("fake.pdf", b"not a pdf", content_type="application/pdf")
        form = MedicalReportForm(
            data={"report_type": "Complete Blood Count (CBC)"},
            files={"report_file": corrupt_pdf},
        )
        self.assertFalse(form.is_valid())

        corrupt_png = SimpleUploadedFile("bad.png", b"not an image", content_type="image/png")
        form = MedicalReportForm(
            data={"report_type": "Complete Blood Count (CBC)"},
            files={"report_file": corrupt_png},
        )
        self.assertFalse(form.is_valid())

    def test_digital_pdf_scanned_pdf_and_png_ocr_extraction(self):
        lines = [
            "Aswani Hospital Diagnostic Lab",
            "Fasting Blood Sugar   118   mg/dL   70 - 100",
            "HbA1c   6.2   %   4.0 - 5.6",
            "Serum Creatinine   1.0   mg/dL   0.7 - 1.3",
        ]

        digital_pdf_path = os.path.join(self.temp_dir, "digital.pdf")
        with open(digital_pdf_path, "wb") as f:
            f.write(_create_text_pdf_bytes(lines))
        ext_pdf = extract_text_from_report(digital_pdf_path)
        self.assertEqual(ext_pdf["method"], "PDF Text")
        res_pdf = analyze_medical_report(ext_pdf["text"], "Blood Sugar Tests (FBS, RBS, HbA1c)")
        self.assertGreaterEqual(res_pdf["summary"]["total_tests"], 3)

        scanned_pdf_path = os.path.join(self.temp_dir, "scanned.pdf")
        with open(scanned_pdf_path, "wb") as f:
            f.write(_create_scanned_pdf_bytes(lines))
        ext_scanned = extract_text_from_report(scanned_pdf_path)
        self.assertEqual(ext_scanned["method"], "PDF OCR")
        res_scanned = analyze_medical_report(ext_scanned["text"], "Blood Sugar Tests (FBS, RBS, HbA1c)")
        self.assertGreaterEqual(res_scanned["summary"]["total_tests"], 2)

        png_path = os.path.join(self.temp_dir, "report.png")
        with open(png_path, "wb") as f:
            f.write(_create_report_image_bytes(lines, fmt="PNG"))
        ext_png = extract_text_from_report(png_path)
        self.assertEqual(ext_png["method"], "Image OCR")
        res_png = analyze_medical_report(ext_png["text"], "Blood Sugar Tests (FBS, RBS, HbA1c)")
        self.assertGreaterEqual(res_png["summary"]["total_tests"], 2)


class ReportAnalysisWorkflowViewTests(TestCase):
    def setUp(self):
        self.media_dir = tempfile.mkdtemp()
        self.patient_a = User.objects.create_user(
            username="patient_a@example.com",
            email="patient_a@example.com",
            password="StrongPassword123!",
        )
        self.patient_b = User.objects.create_user(
            username="patient_b@example.com",
            email="patient_b@example.com",
            password="StrongPassword123!",
        )
        self.staff_user = User.objects.create_user(
            username="staff@example.com",
            email="staff@example.com",
            password="StrongPassword123!",
            is_staff=True,
        )

    def tearDown(self):
        shutil.rmtree(self.media_dir, ignore_errors=True)

    def test_auth_protection_and_existing_routes(self):
        resp_dash = self.client.get(reverse("report_analysis:dashboard"))
        self.assertEqual(resp_dash.status_code, 302)
        self.assertIn("/login/", resp_dash.url)

        self.assertEqual(self.client.get(reverse("home")).status_code, 200)
        self.assertEqual(self.client.get(reverse("login")).status_code, 200)

        self.client.force_login(self.patient_a)
        pd_resp = self.client.get(reverse("patient_dashboard"))
        self.assertEqual(pd_resp.status_code, 200)
        self.assertContains(pd_resp, "Analyze Your Report")

    def test_upload_view_isolation_and_delete_workflow(self):
        with override_settings(MEDIA_ROOT=self.media_dir):
            self.client.force_login(self.patient_a)
            pdf_bytes = _create_text_pdf_bytes([
                "Total Cholesterol 185 mg/dL 0 - 200",
                "HDL Cholesterol 52 mg/dL 40 - 60",
                "Triglycerides 120 mg/dL 0 - 150",
            ])
            uploaded = SimpleUploadedFile("lipid_report.pdf", pdf_bytes, content_type="application/pdf")
            resp = self.client.post(
                reverse("report_analysis:dashboard"),
                {"report_type": "Lipid Profile", "report_file": uploaded},
                follow=True,
            )
            self.assertEqual(resp.status_code, 200)
            self.assertEqual(MedicalReport.objects.filter(patient=self.patient_a).count(), 1)
            report = MedicalReport.objects.get(patient=self.patient_a)
            self.assertEqual(report.detected_category, "Lipid Profile")
            self.assertEqual(MedicalTestResult.objects.filter(report=report).count(), 3)
            self.assertEqual(
                ReportAnalysisHistory.objects.filter(patient=self.patient_a, report=report).count(),
                2,
            )

            # Detail page accessible to owner; raw OCR text hidden for regular patient
            detail_resp = self.client.get(reverse("report_analysis:detail", args=[report.id]) + "?show_ocr=1")
            self.assertEqual(detail_resp.status_code, 200)
            self.assertContains(detail_resp, "Total Cholesterol")
            self.assertNotContains(detail_resp, "Authorized Staff Review")

            # Patient B cannot view or delete Patient A's report
            self.client.force_login(self.patient_b)
            self.assertEqual(
                self.client.get(reverse("report_analysis:detail", args=[report.id])).status_code,
                404,
            )
            self.assertEqual(
                self.client.post(reverse("report_analysis:delete", args=[report.id])).status_code,
                404,
            )
            self.assertTrue(MedicalReport.objects.filter(id=report.id).exists())

            # GET delete is disallowed; POST by owner deletes report & file
            self.client.force_login(self.patient_a)
            self.assertEqual(
                self.client.get(reverse("report_analysis:delete", args=[report.id])).status_code,
                405,
            )
            file_path = report.report_file.path
            self.assertTrue(os.path.exists(file_path))

            del_resp = self.client.post(
                reverse("report_analysis:delete", args=[report.id]),
                follow=True,
            )
            self.assertEqual(del_resp.status_code, 200)
            self.assertFalse(MedicalReport.objects.filter(id=report.id).exists())
            self.assertFalse(os.path.exists(file_path))
            self.assertTrue(
                ReportAnalysisHistory.objects.filter(
                    patient=self.patient_a,
                    action=ReportAnalysisHistory.ACTION_DELETED,
                ).exists()
            )

    def test_jpg_upload_and_staff_raw_ocr_visibility(self):
        with override_settings(MEDIA_ROOT=self.media_dir):
            self.client.force_login(self.staff_user)
            jpg_bytes = _create_report_image_bytes(
                [
                    "TSH 3.2 mIU/L 0.4 - 4.2",
                    "Serum Sodium 141 mEq/L 135 - 145",
                ],
                fmt="JPEG",
            )
            uploaded = SimpleUploadedFile("thyroid_scan.jpg", jpg_bytes, content_type="image/jpeg")
            resp = self.client.post(
                reverse("report_analysis:dashboard"),
                {"report_type": "Thyroid Function Test (T3, T4, TSH)", "report_file": uploaded},
                follow=True,
            )
            self.assertEqual(resp.status_code, 200)
            report = MedicalReport.objects.get(patient=self.staff_user)
            self.assertEqual(report.extraction_method, "Image OCR")
            self.assertGreaterEqual(report.test_results.count(), 1)

            detail_default = self.client.get(reverse("report_analysis:detail", args=[report.id]))
            self.assertEqual(detail_default.status_code, 200)
            self.assertContains(detail_default, "Show Raw OCR Text")
            self.assertNotContains(detail_default, '<pre class="ocr-debug-pre')

            detail_raw = self.client.get(reverse("report_analysis:detail", args=[report.id]) + "?show_ocr=1")
            self.assertEqual(detail_raw.status_code, 200)
            self.assertContains(detail_raw, '<pre class="ocr-debug-pre')

