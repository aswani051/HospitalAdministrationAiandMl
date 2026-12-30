import os
from io import BytesIO
from PIL import Image
from django import forms
from django.core.exceptions import ValidationError

from .models import MedicalReport, REPORT_TYPE_CHOICES


ALLOWED_EXTENSIONS = {'.pdf', '.png', '.jpg', '.jpeg'}
MAX_UPLOAD_SIZE_BYTES = 10 * 1024 * 1024  # 10 MB


class MedicalReportForm(forms.ModelForm):
    report_type = forms.ChoiceField(
        choices=REPORT_TYPE_CHOICES,
        widget=forms.Select(
            attrs={
                'class': 'form-select form-select-lg',
                'id': 'id_report_type',
            }
        ),
        label='Select Report Type',
    )

    class Meta:
        model = MedicalReport
        fields = [
            'report_type',
            'report_file',
        ]
        widgets = {
            'report_file': forms.ClearableFileInput(
                attrs={
                    'class': 'form-control form-control-lg',
                    'id': 'id_report_file',
                    'accept': '.pdf,.png,.jpg,.jpeg,application/pdf,image/png,image/jpeg',
                }
            ),
        }
        labels = {
            'report_file': 'Upload Medical Report File',
        }

    def clean_report_file(self):
        uploaded_file = self.cleaned_data.get('report_file')
        if not uploaded_file:
            raise ValidationError('Please select a medical report file to upload.')

        ext = os.path.splitext(uploaded_file.name)[1].lower()
        if ext not in ALLOWED_EXTENSIONS:
            raise ValidationError(
                f'Unsupported file format "{ext or "unknown"}". Please upload a PDF, JPG, JPEG, or PNG file.'
            )

        if uploaded_file.size == 0:
            raise ValidationError('The uploaded file is empty. Please upload a valid non-empty medical report.')

        if uploaded_file.size > MAX_UPLOAD_SIZE_BYTES:
            raise ValidationError('File size exceeds the 10 MB limit. Please upload a smaller file.')

        # Validate file header / structure without altering stream position
        pos = uploaded_file.tell() if hasattr(uploaded_file, 'tell') else 0
        try:
            content = uploaded_file.read()
            if not content or len(content.strip()) == 0:
                raise ValidationError('The uploaded file contains no readable data.')

            if ext == '.pdf':
                if b'%PDF' not in content[:1024]:
                    raise ValidationError('The uploaded PDF file appears invalid or corrupted.')
            else:
                try:
                    img = Image.open(BytesIO(content))
                    img.verify()
                except Exception as exc:
                    raise ValidationError(
                        'The uploaded image file is corrupted or cannot be read.'
                    ) from exc
        finally:
            if hasattr(uploaded_file, 'seek'):
                uploaded_file.seek(pos)

        return uploaded_file
