from django.contrib import admin
from .models import MedicalReport, MedicalTestResult, ReportAnalysisHistory


class MedicalTestResultInline(admin.TabularInline):
    model = MedicalTestResult
    extra = 0
    readonly_fields = (
        'test_name',
        'result_text',
        'unit',
        'reference_range_text',
        'status',
        'ml_confidence',
        'warning_note',
    )


@admin.register(MedicalReport)
class MedicalReportAdmin(admin.ModelAdmin):
    list_display = (
        'id',
        'patient',
        'report_type',
        'detected_category',
        'analysis_status',
        'extraction_method',
        'uploaded_at',
    )
    list_filter = ('analysis_status', 'report_type', 'detected_category', 'uploaded_at')
    search_fields = ('patient__username', 'patient__email', 'original_filename', 'report_type')
    readonly_fields = ('uploaded_at', 'updated_at')
    inlines = [MedicalTestResultInline]


@admin.register(MedicalTestResult)
class MedicalTestResultAdmin(admin.ModelAdmin):
    list_display = (
        'id',
        'report',
        'test_name',
        'result_text',
        'unit',
        'reference_range_text',
        'status',
        'ml_confidence',
    )
    list_filter = ('status', 'category')
    search_fields = ('test_name', 'raw_test_name', 'canonical_code')


@admin.register(ReportAnalysisHistory)
class ReportAnalysisHistoryAdmin(admin.ModelAdmin):
    list_display = ('id', 'patient', 'action', 'report_name', 'report_type', 'status', 'created_at')
    list_filter = ('action', 'created_at')
    search_fields = ('patient__username', 'report_name', 'report_type')
    readonly_fields = ('created_at',)
