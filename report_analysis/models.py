from pathlib import Path
from django.conf import settings
from django.db import models


REPORT_TYPE_CHOICES = [
    ('Complete Blood Count (CBC)', 'Complete Blood Count (CBC)'),
    ('Lipid Profile', 'Lipid Profile'),
    ('Thyroid Function Test (T3, T4, TSH)', 'Thyroid Function Test (T3, T4, TSH)'),
    ('Liver Function Test (LFT)', 'Liver Function Test (LFT)'),
    ('Kidney Function Test (KFT/RFT)', 'Kidney Function Test (KFT/RFT)'),
    ('Urine Routine Examination', 'Urine Routine Examination'),
    ('Blood Sugar Tests (FBS, RBS, HbA1c)', 'Blood Sugar Tests (FBS, RBS, HbA1c)'),
    ('Vitamin D Test', 'Vitamin D Test'),
    ('Vitamin B12 Test', 'Vitamin B12 Test'),
    ('Electrolyte Tests', 'Electrolyte Tests'),
    ('Other Supported Lab Report', 'Other Supported Lab Report'),
]


class MedicalReport(models.Model):
    STATUS_PENDING = 'Pending'
    STATUS_COMPLETED = 'Completed'
    STATUS_NEEDS_REVIEW = 'Needs Review'
    STATUS_FAILED = 'Failed'

    ANALYSIS_STATUS_CHOICES = [
        (STATUS_PENDING, 'Pending'),
        (STATUS_COMPLETED, 'Completed'),
        (STATUS_NEEDS_REVIEW, 'Needs Review'),
        (STATUS_FAILED, 'Failed'),
    ]

    patient = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name='medical_reports',
    )
    report_type = models.CharField(max_length=100)
    detected_category = models.CharField(max_length=100, blank=True, default='')
    report_file = models.FileField(upload_to='medical_reports/')
    original_filename = models.CharField(max_length=255, blank=True, default='')
    extracted_text = models.TextField(blank=True, null=True)
    extraction_method = models.CharField(max_length=50, blank=True, default='')
    analysis_status = models.CharField(
        max_length=30,
        choices=ANALYSIS_STATUS_CHOICES,
        default=STATUS_COMPLETED,
    )
    analysis_result = models.JSONField(blank=True, null=True)
    warnings = models.JSONField(blank=True, default=list)
    summary = models.JSONField(blank=True, default=dict)
    uploaded_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ['-uploaded_at']

    def __str__(self):
        return f"{self.patient} - {self.report_type} ({self.uploaded_at:%Y-%m-%d})"

    @property
    def display_filename(self):
        if self.original_filename:
            return self.original_filename
        if self.report_file and self.report_file.name:
            return Path(self.report_file.name).name
        return f"Report #{self.pk}"

    @property
    def file_extension(self):
        name = self.display_filename
        return Path(name).suffix.lower().lstrip('.')


class MedicalTestResult(models.Model):
    STATUS_NORMAL = 'Normal'
    STATUS_LOW = 'Low'
    STATUS_HIGH = 'High'
    STATUS_REVIEW = 'Review Required'

    RESULT_STATUS_CHOICES = [
        (STATUS_NORMAL, 'Normal'),
        (STATUS_LOW, 'Low'),
        (STATUS_HIGH, 'High'),
        (STATUS_REVIEW, 'Review Required'),
    ]

    report = models.ForeignKey(
        MedicalReport,
        on_delete=models.CASCADE,
        related_name='test_results',
    )
    raw_line = models.TextField(blank=True, default='')
    raw_test_name = models.CharField(max_length=150, blank=True, default='')
    test_name = models.CharField(max_length=150)
    canonical_code = models.CharField(max_length=80, blank=True, default='')
    category = models.CharField(max_length=100, blank=True, default='')
    result_value = models.FloatField(null=True, blank=True)
    result_text = models.CharField(max_length=100, blank=True, default='')
    unit = models.CharField(max_length=50, blank=True, default='')
    reference_low = models.FloatField(null=True, blank=True)
    reference_high = models.FloatField(null=True, blank=True)
    reference_range_text = models.CharField(max_length=100, blank=True, default='')
    status = models.CharField(
        max_length=30,
        choices=RESULT_STATUS_CHOICES,
        default=STATUS_REVIEW,
    )
    ml_confidence = models.FloatField(null=True, blank=True)
    match_source = models.CharField(max_length=40, blank=True, default='')
    warning_note = models.CharField(max_length=255, blank=True, default='')
    order_index = models.PositiveIntegerField(default=0)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['order_index', 'id']

    def __str__(self):
        val = self.result_text or (str(self.result_value) if self.result_value is not None else 'N/A')
        return f"{self.test_name}: {val} ({self.status})"


class ReportAnalysisHistory(models.Model):
    ACTION_UPLOADED = 'UPLOADED'
    ACTION_ANALYZED = 'ANALYZED'
    ACTION_VIEWED = 'VIEWED'
    ACTION_DELETED = 'DELETED'
    ACTION_FAILED = 'FAILED'

    ACTION_CHOICES = [
        (ACTION_UPLOADED, 'Uploaded'),
        (ACTION_ANALYZED, 'Analyzed'),
        (ACTION_VIEWED, 'Viewed'),
        (ACTION_DELETED, 'Deleted'),
        (ACTION_FAILED, 'Failed'),
    ]

    patient = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name='report_analysis_history',
    )
    report = models.ForeignKey(
        MedicalReport,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name='history_logs',
    )
    report_name = models.CharField(max_length=255)
    report_type = models.CharField(max_length=100)
    action = models.CharField(max_length=30, choices=ACTION_CHOICES)
    status = models.CharField(max_length=50, blank=True, default='')
    details = models.TextField(blank=True, default='')
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['-created_at']
        verbose_name_plural = 'Report analysis histories'

    def __str__(self):
        return f"{self.patient} - {self.action} - {self.report_name}"
